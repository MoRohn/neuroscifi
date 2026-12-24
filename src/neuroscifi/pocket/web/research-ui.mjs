// Research from Pocket (ADR-028): queue a question for the Spark, follow its stages, read and save the report.
// Pocket never researches itself. Server text is rendered with textContent only; links are http(s) only.
// Shared links prefill the question for review (never submitted for you); Read aloud uses an on-device voice only;
// notifications are opt-in: from this open page (no push service), or per device through an empty Web Push (ADR-040);
// see mobile/README.md.
import {vaultOpen,findings,keepFinding,forgetFinding,vaultOutbox,changeOutbox,keepFocus} from "./field-ui.mjs";
import {liveRows} from "./field-model.mjs";
import * as nodeKey from "./node-key.mjs";
import * as outbox from "./outbox.mjs";
import {mountPocketAsk,keeps,outcomeOfError} from "./ask-pocket.mjs";
import { TEXT } from "./presence/ask-state.mjs"; import { mountTalkCard } from "./presence/talk-card.mjs";
import { agentText } from "./presence/agent.mjs"; import { drawAnswer, drawCalculation, inspectCitation } from "./presence/answer-frame.mjs"; import { passageLink } from "./presence/answer-model.mjs";
const $=id=>document.getElementById(id);
const TERMINAL=["completed","partial","failed","cancelled"], STAGES=["discovering","reading","evaluating","synthesizing"];
// Labels shared with the console (U-21): stages and statuses as the console's TASK_LABELS.
const LABEL={queued:"Queued",discovering:"Discovering",reading:"Reading",evaluating:"Evaluating",synthesizing:"Synthesizing",
  acting:"Acting",completed:"Completed",partial:"Partial",failed:"Failed",cancelled:"Cancelled"};
const STATUS={corroborated:"Corroborated",single_source:"Single source",contested:"Contested",insufficient:"Insufficient evidence"};
const VERDICT={supported:"Supported",disputed:"Disputed",contested:"Contested",insufficient:"Not enough evidence"};
const MAX=300, MAX_BYTES=1024, MAX_SAVED_BYTES=64000, SUMMARIZE="Summarize: ";
let research=false, paired=false, tasks=[], current=null, timer=0, generation=0, busy=false, dictation=null, savedSignature="", listSignature=null;
let workerRunning=null;   // research_list worker_running: false says plainly that no research worker runs (R6 setup h)
const NO_WORKER="Your machine has no research worker running";
// R6 setup (f): the list itself is refreshed every LIST_MS while the page is visible, so a question asked on another
// linked device appears without pressing anything; a hidden page checks nothing.
const LIST_MS=10000;
let foreground=null;
let listTimer=0;
let sharing=false, notify=false, away=null, reading=null, session=null, shown=null, shownSaid=false, shownLive=false;
let resumeOffered=false;   // V1 P-b: the one continuation, offered once per pairing's first list and on return
let offered=false, push=null, pushOn=false, pushBusy=false, pushOld=false, pushTesting=false;  // push: the Spark's status
// This device as a research node (ADR-042 draft): the Spark's view (node_enrol status) and this browser's own key.
let nodeInfo=null, localKey=null, nodeBusy=false;
// The outbox (outbox.mjs): questions waiting for the Spark. In the vault while it is open, else here (this tab only).
let tabOutbox=[], draining=false, outboxTimer=0, outboxTries=0, moving=false;
// Why sending stopped: "network" (out of reach: any reply from the Spark is the moment to send again) or "spark"
// (the Spark said not now: wait for the backoff, or for Send now).
let heldBy=null;
// Requests to the Spark that failed so far, counted by mobile.js for all of Pocket. A reply to a request sent before
// the latest of them says nothing about reaching the Spark now: it neither marks it reachable nor sends what waits.
const lost=()=>window.pocketLost?.()??0;
const active=t=>!TERMINAL.includes(t.status);
// The ask box (ask-pocket.mjs, package ASK-B): the one field on Presence and Research, mounted once here. Its one state
// line (#researchmsg) says what this page says while the ask box can send (paired, research on) and is not on Your
// Spark; otherwise #researchnote says it, on Your Spark at the end of the page (presence/pocket-boot.mjs moves it), on
// Presence and Research where the ask box stands. An empty sentence clears both.
const pocketAsk=mountPocketAsk($("researchask"),{submit:submitQuestion,check:precheck,act:askAction,dictate,cancelDictation:()=>{if(starting)stopDictation();},
  // the focus task cleared (the pairing ended): no page part in the details
  cleared:()=>{pocketAsk.ask.setDetails(null);},
  openVoice:()=>document.dispatchEvent(new CustomEvent("pocketgo",{detail:"voice"})),
  // a conversation reply's "Forget this" (RELATIONAL): the exchange forgotten on your machine, after a confirmation
  forgetTalk:async turn=>{
    if(!confirm(TEXT.talk.forgetTitle+" "+TEXT.talk.forgetText))return false;
    try{await call("talk_change",{forget:turn});return true;}catch(e){fail(e);return false;}
  },
  // the bubble's "Full report", a disclosure's link and an earlier turn's Open: the card, on Research
  openReport:id=>window.pocketOpenReport(id),
  // a spoken reply's research task, read when its reply plays (ask-pocket.mjs spokenAbout)
  // asked only while paired, and its reply dropped once the pairing changed (unpaired, revoked) meanwhile
  get:id=>{const g=generation;if(!paired||!research)return Promise.reject(new Error("not paired"));
    return call("research_get",{id}).then(t=>{if(g!==generation)throw new Error("pairing changed");return t;});},
  // the card open on Research, if any (the bubble leaves the report room while it is read)
  reading:()=>current&&!$("researchview").hidden?current.id:null});
const talkCard=mountTalkCard($("talkbody"),$("talkmsg"),{read:()=>call("talk_state",{}),send:body=>call("talk_change",body),
  confirm:(title,text)=>confirm(title+" "+text),onForgotten:()=>pocketAsk.ask.forgetAll()});
$("talkcard").addEventListener("toggle",()=>{if($("talkcard").open)talkCard.load();});
window.pocketAsk=pocketAsk;   // presence/pocket-boot.mjs: the dock's place and the room on each change of page
window.pocketOpenReport=id=>{document.dispatchEvent(new CustomEvent("pocketgo",{detail:"research"}));openTask(id);};   // a voice answer's report (V1 P-d)
function say(t){
  const inBox=research&&paired&&document.documentElement?.dataset?.view!=="spark";
  if(inBox||!t)pocketAsk.say(t);
  if(!inBox||!t)$("researchnote").textContent=t;
  else $("researchnote").textContent="";
}
// The dictated question, cut by code point (never half of an emoji) to the field's 300 characters
export const dictated=(before,heard)=>[...(String(before).trim()+" "+String(heard).trim()).trim()].slice(0,MAX).join("");
// A saved finding's size in bytes (UTF-8), as the vault stores it; MAX_SAVED_BYTES is a number of bytes
export const savedBytes=entry=>new TextEncoder().encode(JSON.stringify(entry)).length;

// R2-05: a question with personal details is refused here, before anything is sent, as the Spark would refuse it.
// The rules are webcortex/safety.py _PRIVACY_PATTERNS whose rule is the pattern alone, copied verbatim
// (tests/test_pocket_research.py keeps them identical); kinds that need a check beyond the pattern (card, IBAN,
// phone, IP address, secret) and the owner's private terms stay with the Spark, which still screens every question.
const PRIVATE_RULES=[
  ["api_key",String.raw`(?<![\w-])(?:sk-(?:proj-|ant-)?[A-Za-z0-9_-]{16,}|sk_(?:live|test)_[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|gh[ousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|xox[bpars]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{30,})`,""],
  ["jwt",String.raw`(?<![\w-])eyJ[A-Za-z0-9_-]{4,}\.eyJ[A-Za-z0-9_-]{2,}\.[A-Za-z0-9_-]*`,""],
  ["email",String.raw`(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b`,""],
  ["email",String.raw`(?<![\w.+-])[A-Za-z0-9_%+-]+(?:(?:\.|\s*[(\[{<]\s*dot\s*[)\]}>]\s*|\s+dot\s+)[A-Za-z0-9_%+-]+)*(?:\s*[(\[{<]\s*at\s*[)\]}>]\s*|\s+at\s+)[A-Za-z0-9-]+(?:(?:\.|\s*[(\[{<]\s*dot\s*[)\]}>]\s*|\s+dot\s+)[A-Za-z0-9-]+)*(?:\.|\s*[(\[{<]\s*dot\s*[)\]}>]\s*|\s+dot\s+)[A-Za-z]{2,}\b`,"i"],
  ["mac_address",String.raw`(?<![\w:-])[0-9A-Fa-f]{2}(?:([:-])[0-9A-Fa-f]{2})(?:\1[0-9A-Fa-f]{2}){4}(?![\w:-])`,""],
  ["file_path",String.raw`(?<![\w:/.~-])(?:/(?:home|Users|root|etc|var|tmp|opt|srv|mnt|media|private|usr|run|proc|data)/[^\s'\"<>]*|~/[^\s'\"<>]+|[A-Za-z]:\\[^\s'\"<>]*|\\\\[\w.-]+\\[^\s'\"<>]+)`,""],
].map(([kind,source,flags])=>[kind,new RegExp(source,flags)]);
export function privateKinds(text){return [...new Set(PRIVATE_RULES.filter(([,rx])=>rx.test(text)).map(([kind])=>kind))];}
// Every research reply must carry the Spark's signature over its status, route, this request's nonce and body, under
// the key pinned at pairing; an unverified success is refused and an unverified error says nothing beyond its status.
// A node's state-changing requests are signed with its own key (ADR-042 draft; RESEARCH_POLICY.md section 6).
const SIGNED=new Set(["research_submit","research_continue","research_cancel","research_session","research_forget"]);
const NODE_REFUSALS=new Set(["signature_required","signature_invalid","stale_request","replayed_request","malformed","node_revoked","unknown_node","reenrol","wrong_family"]);
const signs=(route,data)=>SIGNED.has(route)&&!(route==="research_session"&&(data.action||"status")==="status")&&nodeInfo?.state==="enrolled"&&nodeInfo.mine;
async function call(route,data,retry=true){
  const token=window.pocketToken?.(), pin=window.pocketSpark?.();
  if(!token)throw Object.assign(Error("Not paired"),{status:0,code:"not_paired"});  // local state, not a Spark refusal
  if(!pin)throw Object.assign(Error("No machine key pinned"),{status:0,code:"no_pin"});
  const text=JSON.stringify(data), bytes=new TextEncoder().encode(text), nonce=nodeKey.nonce(), path="/api/"+route;
  const headers={"Content-Type":"application/json",Authorization:"Bearer "+token,"X-NSF-Nonce":nonce};
  if(signs(route,data))Object.assign(headers,await nodeKey.signedHeaders(nodeInfo,path,bytes,nonce));
  let response;const since=lost();
  try{response=await fetch(path,{method:"POST",headers,body:text,cache:"no-store",credentials:"omit"});}
  catch{if(window.pocketToken?.()===token)window.pocketReach?.(false);throw Object.assign(Error("Machine unreachable"),{status:0});}
  if(window.pocketToken?.()===token){if(response.status===403)window.pocketRefused?.();else if(since===lost())window.pocketReach?.(true);}
  const raw=new Uint8Array(await response.arrayBuffer().catch(()=>new ArrayBuffer(0)));
  const genuine=await nodeKey.verifySpark(pin,response.status,path,nonce,raw,response.headers.get("X-NSF-Spark-Signature")).catch(()=>false);
  let body={};
  if(genuine)try{body=JSON.parse(new TextDecoder().decode(raw)||"{}");}catch{body={};}
  if(response.ok&&!genuine)throw Object.assign(Error("Unverified reply"),{status:response.status,code:"unverified"});
  if(!response.ok){
    if(NODE_REFUSALS.has(body.error)&&route!=="node_enrol"){
      await loadNode();   // the Spark's view of this node changed (enrolled, revoked): follow it
      if(retry&&body.error==="signature_required"&&signs(route,data))return call(route,data,false);
    }
    throw Object.assign(Error("Machine returned "+response.status),{status:response.status,code:body.error,body});
  }
  return body;
}
function fail(e){
  if(e.code==="not_paired")return;  // the pairing was dropped here; mobile.js already says why (RT-B-08 race)
  if(e.code==="owned"&&e.body?.session&&current&&!current.saved)setSession(current.id,e.body);
  if(e.status===404){research=false;tasks=[];if(current&&!current.saved)close();layout();say("Research is not available from your machine.");return;}
  // a question the Spark refused (private_data) is the ask box's own outcome: it marks the field and keeps the focus
  say(e.code==="unverified"?"Pocket could not confirm that this reply came from your machine, so nothing from it is shown. Check that this device is on your own network, or pair again."
    :e.code==="no_pin"?"This pairing does not know your machine's signing key, so Pocket cannot check its answers. Forget this pairing and pair again with a new code."
    :NODE_TEXT[e.code]?NODE_TEXT[e.code]
    :e.code==="daily_budget"?"Your machine's daily research budget is used up. Nothing was queued. It renews tomorrow, or the owner can raise it."
    :e.code==="owned"?"Another of your devices is driving this research right now. Ask it to hand it over."
    :e.code==="not_continuable"?"Only a cancelled, partial or failed question can be continued."
    :e.status===429?"Limit reached: up to 10 questions per hour from your linked devices together. Try again later."
    :e.code==="private_data"?"Refused by your machine: the question contains personal details such as an e-mail address, a phone number or a name you marked private. Nothing was stored or searched. Remove personal details and send again."
    :e.status===507?"Your machine has paused new research because its storage needs attention. Nothing was queued. Try again after the owner frees space."
    :e.status===400?"Your machine rejected that request. Keep the question within 300 characters and 1024 bytes."
    :e.status===403?"Your machine no longer accepts this pairing. Pair again."
    :e.status===0?(pocketAsk.waiting()?"":"Your machine is unreachable. Saved findings stay readable on this device.")
    :"Your machine could not do that right now (error "+e.status+"). Try again in a moment.");
}
const NODE_TEXT={
  signature_required:"Your machine accepts this research node's changes only when signed, and this device could not sign. Check the research node section below.",
  signature_invalid:"Your machine refused this device's signature. Ask the owner to enrol this device again.",
  replayed_request:"Your machine refused a repeated request. Try again.",
  malformed:"Your machine refused this device's signature. Ask the owner to enrol this device again.",
  stale_request:"Your machine refused the request because this device's clock differs from the machine's by more than 2 minutes. Correct the clock and try again.",
  node_revoked:"The owner revoked this device as a research node, and your machine deleted its key. It can still ask and read research; ask the owner to enrol it again to drive research.",
  unknown_node:"Your machine does not know this device's key. Ask the owner to enrol this device again.",
  wrong_family:"Your machine refused the request: this device's key belongs to another pairing.",
  reenrol:"This device was enrolled as a research node before your machine required signed requests. Enrol it again under “This device as a research node”; the owner confirms the fingerprint on your machine's console."};
function node(tag,text,cls){const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e;}
function safeUrl(u){try{const x=new URL(u);return x.protocol==="http:"||x.protocol==="https:"?x.href:null;}catch{return null;}}
const pct=c=>typeof c==="number"&&isFinite(c)&&c>=0&&c<=1?Math.round(c*100)+"% confidence":null;
const day=ts=>typeof ts==="number"&&isFinite(ts)?new Date(ts*1000).toLocaleDateString([], {year:"numeric",month:"short",day:"numeric"}):null;
function stageText(t){
  if(t.cancel_requested&&active(t))return "Cancelling…";
  if(t.status==="queued")return workerRunning===false?"Queued · "+NO_WORKER:"Queued · waiting for your machine's research worker";
  const i=STAGES.indexOf(t.status), s=t.spent||{};
  // incremental progress: what the Spark has spent on it so far (0.7.0 research_get.spent)
  const spent=typeof s.searches==="number"&&(s.searches||s.pages)?" · "+s.searches+" searches, "+(s.pages||0)+" pages so far":"";
  return i>=0?LABEL[t.status]+" · step "+(i+1)+" of 4"+spent:(LABEL[t.status]||String(t.status));
}
function layout(){
  const saved=vaultOpen()&&findings().length>0;
  const allowed=!!(research||saved||sharing||allWaiting().length);
  // the menu's Research entry (shell.mjs, presence/pocket-boot.mjs) and the privacy sentence on Your Spark follow it
  $("research").hidden=$("researchhelp").hidden=!allowed;
  window.pocketCaps={...window.pocketCaps,research:allowed};document.dispatchEvent(new CustomEvent("pocketcaps"));
  pocketAsk.ask.root.hidden=!(research&&paired); $("researchtasks").hidden=!research;
  // the notices about finished questions, on Your Spark (its settings page), are offered with research as before
  $("researchnotify").hidden=$("researchnotifyhelp").hidden=!research||!notifiable();
  if(!research)$("pushbox").hidden=$("pushhint").hidden=true;   // the push box too, also after a refusal (fail())
  $("researchsavedbox").hidden=!saved;$("researchnode").hidden=!(research&&paired);
  $("talkcard").hidden=!(research&&paired);   // How we talk (RELATIONAL): read when the person opens it
  $("researchhelp").textContent=research?agentText("{Agent} researches the public web and reports with sources. Pocket only sends the question."):
    sharing?"Pair with your machine to summarize the shared link. Nothing is sent before you send it yourself.":
    "Saved findings on this device. Pair with your machine to ask new questions.";
  buttons();
}
// The request is limited in bytes, not characters (S-08): count what will actually be sent.
const bytes=data=>new TextEncoder().encode(JSON.stringify(data)).length;
// The ask box counts the field and says why it cannot send (ask-state.mjs fromDraft, the same words as before);
// this page says whether it can (paired with research on) and whether the device is online.
function buttons(){
  const can=paired&&research;
  pocketAsk.ask.setAvailability({send:can,online:navigator.onLine!==false});
}
// Drawn again only when what it shows changed (it is polled every 3 s and listed every 10 s), keeping focus on the
// same Open button.
function drawList(){
  const signature=JSON.stringify(tasks.map(t=>[t.id,t.objective,stageText(t)]));
  if(signature===listSignature)return;
  listSignature=signature;
  keepFocus($("researchlist"),drawTasks);
}
function drawTasks(){
  const list=$("researchlist");list.replaceChildren();
  for(const t of tasks){
    const li=node("li",null,"rtask"), text=node("div",t.objective);
    text.append(node("small",t.followed===true?stageText(t)+" · "+FOLLOWED_SHORT:stageText(t)));
    const open=node("button","Open");open.ariaLabel="Open: "+t.objective;open.onclick=()=>openTask(t.id);
    li.append(text,open);list.append(li);
  }
  if(!tasks.length)list.append(node("li","No questions from your devices yet.","rtask"));
}
function drawSaved(){
  const rows=vaultOpen()?findings():[], signature=rows.map(r=>r.id+":"+r.created).join();
  if(current?.saved&&!rows.some(r=>r.id===current.id))close();
  if(signature===savedSignature){layout();return;}
  savedSignature=signature;
  const list=$("researchsaved");list.replaceChildren();
  for(const r of rows){
    const li=node("li",null,"rtask"), text=node("div",r.research.objective);
    text.append(node("small","Saved "+new Date(r.created).toLocaleString([], {hour:"numeric",minute:"2-digit",month:"short",day:"numeric"})+" · kept 24 hours"));
    const view=node("button","View");view.ariaLabel="View saved: "+r.research.objective;view.onclick=()=>{current={id:r.id,saved:true};show(r.research,true);$("researchview").focus();};
    const forget=node("button","Forget here");forget.ariaLabel="Forget saved: "+r.research.objective;
    forget.onclick=()=>forgetFinding(r.id).then(()=>say("Saved finding forgotten on this device.")).catch(e=>say(e.message));
    li.append(text,view,forget);list.append(li);
  }
  layout();
}
// ---- the outbox: questions waiting for your Spark --------------------------------------------------------------
const allWaiting=()=>[...(vaultOpen()?vaultOutbox():[]),...(tabOutbox=liveRows(tabOutbox))];
const when=ms=>new Date(ms).toLocaleString([], {hour:"numeric",minute:"2-digit",month:"short",day:"numeric"});
const keptUntil=ms=>new Date(ms).toLocaleDateString([], {month:"short",day:"numeric"});
// Apply a change to the waiting questions wherever they are kept (the vault, this tab, or both while moving).
async function changeWaiting(change){
  tabOutbox=change(tabOutbox);
  try{if(vaultOpen())await changeOutbox(change);}
  finally{drawOutbox();}
}
async function keepWaiting(item){
  if(outbox.full(allWaiting()))throw Error(outbox.MAX_WAITING+" questions are already waiting. Remove one first.");
  if(vaultOpen())await changeOutbox(list=>[...list,item]);
  // Not in the vault after all (it locked while saving): keep it in this tab rather than lose it.
  if(!vaultOutbox().some(r=>r.id===item.id))tabOutbox=[...tabOutbox,item];
  drawOutbox();
}
// Opening the vault takes in what waited in this tab, so it survives a reload from then on.
async function moveIntoVault(){
  if(moving||!vaultOpen()||!tabOutbox.length)return;
  moving=true;const taken=tabOutbox;
  try{await changeOutbox(list=>[...list,...taken.filter(t=>!list.some(r=>r.id===t.id))]);tabOutbox=tabOutbox.filter(t=>!taken.includes(t));}
  catch{/* the vault is busy or full: they stay in this tab and are still shown */}
  finally{moving=false;drawOutbox();}
}
function laterNote(e){
  return e.code==="unverified"?"Pocket could not confirm your machine's reply. It asks again; a question is never queued twice."
    :e.code==="not_paired"||e.code==="no_pin"?"Pair with your machine to send it."
    :e.status===0?"Your machine is out of reach."
    :e.code==="daily_budget"?"Your machine's daily research budget is used up. Pocket tries again later."
    :e.status===429?"Up to 10 questions an hour from your linked devices together. Pocket tries again later."
    :e.status===507?"Your machine has paused new research until its storage is freed."
    :e.status===404?"Research from this device is off on your machine."
    :e.status===403?"Your machine no longer accepts this pairing. Pair again to send it."
    :NODE_TEXT[e.code]||"Your machine could not take it right now (error "+e.status+"). Pocket tries again later.";
}
const refusedNote=e=>e.code==="private_data"?"Not sent: your machine found personal details in it. Edit it to remove them, or remove it."
  :"Not sent: your machine rejected it as written (at most 300 characters and 1024 bytes). Edit it or remove it.";
function drawOutbox(){
  const items=allWaiting().sort((a,b)=>a.created-b.created), pin=window.pocketSpark?.(), list=$("outboxlist");
  list.replaceChildren();
  for(const r of items){
    const q=r.outbox, li=node("li",null,"rtask"), text=node("div",q.objective);
    const elsewhere=!!pin&&q.spark!==pin.key;
    text.append(node("small",q.state==="refused"?q.note
      :(elsewhere?"Written for the machine of an earlier pairing; Pocket sends it only to that machine":"Waiting to send · written "+when(r.created))
       +" · kept on this device until "+keptUntil(outbox.until(r))+(q.note&&!elsewhere?" · "+q.note:"")));
    li.append(text);
    if(q.state==="refused"){
      const edit=node("button","Edit");edit.ariaLabel="Edit waiting question: "+q.objective;
      edit.onclick=()=>editWaiting(r);
      li.append(edit);
    }
    const remove=node("button","Remove");remove.ariaLabel="Remove waiting question: "+q.objective;
    remove.onclick=()=>removeWaiting(r);
    li.append(remove);list.append(li);
  }
  // the ask box's line: what waits for this Spark, when that changes (ask-state.mjs fromOutbox)
  if(paired&&research)pocketAsk.outbox(items.filter(r=>r.outbox.spark===(pin?.key||null)),navigator.onLine!==false,{draining,heldBy});
  $("researchoutbox").hidden=!items.length;
  $("outboxhelp").textContent=(vaultOpen()?"Kept in your encrypted vault on this device for up to "+outbox.OUTBOX_DAYS+" days."
    :"Kept in this tab only. Open your vault (Device memory) to keep waiting questions through a reload.")
    +" Pocket sends them once your machine answers, each one only once.";
  $("outboxsend").disabled=draining||!paired||!research||!outbox.due(items,pin).length;
  $("outboxsend").textContent=draining?"Sending…":"Send now";
  layout();
}
// A waiting question the Spark refused as written: back into the field (the ask box's draft), or removed here
function editWaiting(r){
  changeWaiting(rows=>rows.filter(x=>x.id!==r.id)).then(()=>{
    pocketAsk.ask.setDraft(r.outbox.objective);pocketAsk.ask.focus();
    say("The question is back in the field. Change it, then send it again.");}).catch(e=>say(e.message));
}
function removeWaiting(r){
  if(!confirm("Remove this waiting question from this device? If an earlier try already reached your machine, it stays there."))return;
  changeWaiting(rows=>rows.filter(x=>x.id!==r.id)).then(()=>say("Waiting question removed from this device.")).catch(e=>say(e.message));
}
function scheduleOutbox(){
  clearTimeout(outboxTimer);outboxTimer=0;
  if(research&&paired&&!document.hidden&&outbox.due(allWaiting(),window.pocketSpark?.()).length)
    outboxTimer=setTimeout(drain,outbox.backoff(outboxTries)*1000);
}
// Send what waits for this Spark, oldest first, one at a time; stop at the first reply that says "not now".
// `asked`: the owner pressed Send now, which tries even while the device says it is offline.
async function drain(asked){
  clearTimeout(outboxTimer);outboxTimer=0;
  if(draining||!paired||!research||document.hidden)return;
  if(asked!==true&&navigator.onLine===false){scheduleOutbox();return;}   // offline: the online event sends; the timer keeps its turn
  const items=outbox.due(allWaiting(),window.pocketSpark?.());
  if(!items.length)return;
  draining=true;drawOutbox();
  let sent=0,gone=0,later=null;
  try{
    for(const item of items){
      if(!paired||!research||document.hidden)break;
      let error=null;
      // A successful transport can still return a conversation refusal.
      // Keep the existing outbox item editable under its original expiry.
      const atStart=generation;
      let result;
      try{result=await call("research_submit",outbox.request(item));}catch(e){error=e;}
      if(generation!==atStart||!paired)return;
      if(result?.kind==="talk"&&result.no_model){
        const note="No conversation model is available. Edit this as a research question or remove it.";
        await changeWaiting(rows=>outbox.replace(rows,item.id,{state:"refused",note})).catch(()=>{});
        continue;
      }
      const what=outbox.outcome(error);
      if(what==="sent"||what==="gone"){
        await changeWaiting(rows=>rows.filter(r=>r.id!==item.id)).catch(()=>{});  // if it stays, the next send is replayed
        if(what==="sent")sent++;else gone++;
      }else if(what==="refused"){
        await changeWaiting(rows=>outbox.replace(rows,item.id,{state:"refused",note:refusedNote(error)})).catch(()=>{});
      }else{
        later=error;
        await changeWaiting(rows=>outbox.replace(rows,item.id,{note:laterNote(error),tries:item.outbox.tries+1})).catch(()=>{});
        break;
      }
    }
  }finally{draining=false;}
  outboxTries=later?outboxTries+1:0;
  heldBy=!later?null:later.status===0&&later.code!=="unverified"?"network":"spark";
  if(later&&(later.status===404||later.status===403))fail(later);   // research switched off or the pairing refused
  const parts=[];
  if(sent)parts.push(sent===1?"Sent a waiting question to your machine.":"Sent "+sent+" waiting questions to your machine.");
  if(gone)parts.push(gone===1?"One waiting question had already reached your machine and was removed there since; it was not sent again."
    :gone+" waiting questions had already reached your machine and were removed there since; they were not sent again.");
  if(parts.length)say(parts.join(" "));
  drawOutbox();scheduleOutbox();
  if(sent)refresh();
}
// Questions kept in this tab only are lost with it: the browser asks before the page is left or reloaded.
window.addEventListener("beforeunload",e=>{if(tabOutbox.length){e.preventDefault();e.returnValue="";}});
window.addEventListener("popstate",e=>{
  if(!e.state?.nsfCitation && !e.state?.nsfSheet)
    document.querySelector("#researchview .citation-return")?.dispatchEvent(new Event("citationback"));
});
function cites(numbers){
  const span=node("span",null,"cites");
  for(const n of numbers){const a=node("a","["+n+"]");a.href="#rsrc-"+n;a.ariaLabel="Source "+n;a.onclick=e=>{const to=reveal($("rsrc-"+n));if(to){e.preventDefault();inspectCitation(a,to,{useHistory:true});}};span.append(" ",a);}
  return span;
}
function list(title,items,view){
  if(!items?.length)return;
  const ul=node("ul",null,"rnotes");
  for(const text of items)ul.append(node("li",text));
  fold(view,title.toLowerCase(),title).append(ul);
}
// Collapsed by default (owner, 2026-12-15; ADR-149): the card keeps the answer, its trust line,
// the notes of what was not answered and every caution in words open; each remaining section is a native disclosure
// whose summary is its own heading. Nothing is removed: a citation opens the fold around its source (reveal), print
// opens them all, a saved copy is drawn by the same code.
function fold(view,name,title){
  const d=node("details",null,"rsection");d.id="rsec-"+name;d.dataset.section=name;
  const sum=node("summary");sum.append(node("h4",title));d.append(sum);view.append(d);
  return d;
}
function reveal(el){
  for(let d=el?.closest("details");d;d=d.parentElement?.closest("details"))d.open=true;
  return el;
}
let printed=[];
window.addEventListener("beforeprint",()=>{printed=[...document.querySelectorAll("#researchview details.rsection:not([open])")];for(const d of printed)d.open=true;});
window.addEventListener("afterprint",()=>{for(const d of printed)d.open=false;printed=[];});
// "3 copies, 1 independent source" when several cited documents repeat one origin (parity with the console).
function copies(x){
  const c=x?.copies,i=x?.independent_sources;
  return typeof c==="number"&&typeof i==="number"&&c>i?c+" copies, "+i+" independent source"+(i===1?"":"s"):null;
}
function rated(status,confidence){
  const text=[status==="summary"?null:STATUS[status],pct(confidence)].filter(Boolean).join(" · ");
  return text?node("small",text,"rconf"):null;
}
// Only #researchbody is rebuilt (U-27). The task's stage, its counts, Cancel and who drives it are the ask box's thread
// (LIVING S1, owner decision LIVING-ANSWERS 3 and 4): the thread's status region says a stage change once. A saved copy
// is not a task the thread follows: it says so in its body.
function show(t,saved=false){
  if(reading&&reading.id!==t.id)stopReading();
  // a section opened in this task's card stays open when the card is drawn again (a poll's redraw)
  const kept=!saved&&shown&&shown.id===t.id?[...$("researchbody").querySelectorAll("details.rsection[open]")].map(d=>d.id):[];
  shown=saved?null:t;
  $("researchview").hidden=false;$("researchq").textContent=t.objective;
  // while its task runs the card keeps the room its report will take (style.css), so the answer's arrival moves
  // nothing below it (LIVING S1 fix round, G2: the card no longer holds the stage line, Cancel and the session box)
  $("researchview").toggleAttribute("data-running",!saved&&active(t));
  const view=$("researchbody");view.replaceChildren();
  if(saved)view.append(node("p","Saved copy · "+(LABEL[t.status]||t.status),"rsaved"));
  // the stage line of before S1, in the card while the ask box's line does not say this task's state (another task is
  // the focus, or a message stands on the line): no fact without a home (LIVING S1 fix round, G7 on Pocket)
  shownSaid=!saved&&pocketAsk.saying(t.id);
  // a status region (one node, so each change is heard) only while nobody else says this task's stages: the card of a
  // task that is not the focus task (between an accepted Send and its openTask, or for good when that research_get
  // fails). For the focus task the thread says them, or its line under a message (ask-pocket tell()) (fix round 2, R4)
  const stage=$("researchcardstage");shownLive=!saved&&!shownSaid&&pocketAsk.focused()!==t.id;
  if(shownLive)stage.setAttribute("role","status");else stage.removeAttribute("role");
  stage.hidden=saved||shownSaid;stage.textContent=saved||shownSaid?"":stageText(t);
  const r=t.report;
  if(r){
    const v=r.verdict;
    if(v&&VERDICT[v.label]){
      // a serious verdict (anything but supported) is never folded away (ADR-149 2): its section opens
      const sec=fold(view,"verdict","Verdict");if((v.state||v.label)!=="supported")sec.open=true;
      const p=node("p",null,"rverdict");p.append(node("strong",VERDICT[v.label]));
      if(pct(v.confidence))p.append(" · "+pct(v.confidence));
      sec.append(p);
      if(v.statement){const claim=node("p","Claim checked: "+v.statement,"rclaim");claim.append(cites(v.citations||[]));sec.append(claim);}
    }
    // R6 D8: the model-written answer and its rules note, as the console shows them; the quoted extractive answer
    // stays the evidence of record below it
    const x=r.reasoning, model=!!(x&&typeof x.generated_by==="string"&&x.generated_by.startsWith("model:")&&x.answer?.length);
    if(x&&!model)for(const text of [x.unanswered,x.note])if(text)view.append(node("p",text,"rnote"));
    if(model){
      view.append(node("h4","Answer"));
      const label=node("p",null,"rmodel");label.id="rmodellabel";
      label.append(node("span","Model-written summary","badge")," Written by "+x.generated_by.slice(6)+" from the collected evidence. "+
        "Each sentence was checked against its cited sources; single-source statements are marked.");
      view.append(label);
      const ol=node("ol",null,"rmodelanswer");ol.id="rmodelanswer";
      for(const s of x.answer){
        const li=node("li");li.append(node("span",s.text),cites(s.citations||[]));
        const marks=[...new Set((s.states||[]).map(k=>STATUS[k]||(k==="supported"?"Supported":null)).filter(Boolean))];
        if(s.flagged)marks.push("Self-check flagged (not confirmed by the checks)");
        if(marks.length)li.append(node("small",marks.join(" · "),"rconf"));
        ol.append(li);
      }
      view.append(ol);
      if(x.note)view.append(node("p",x.note,"rnote"));
    }
    view.append(node("h4",model?"Extractive summary (quoted evidence)":"Answer"));
    (r.answer||[]).forEach((item,i)=>{
      const block=item.type==="quote"?node("blockquote"):node("p");
      block.append(node("span",item.type==="quote"?"“"+item.text+"”":item.text),cites(item.citations||[]));
      const rating=rated(item.status,item.confidence);if(rating)block.append(rating);
      const dup=copies(item)||copies((r.findings||[]).find(f=>f.statement===item.text));if(dup)block.append(node("small",dup,"rcopies"));
      view.append(block);
      // ADR-065: where the answer rests on sources that cannot be shown independent, say so (display only)
      const care=r.caution?.answer?.[i];if(typeof care==="string"&&care)view.append(node("p","Caution: "+care,"rcaution"));
    });
    if(typeof r.caution?.verdict==="string"&&r.caution.verdict)view.append(node("p","Caution: "+r.caution.verdict,"rcaution"));
    if(r.contradictions?.length){
      const sec=fold(view,"contradictions","Contradictions");const ul=node("ul",null,"rnotes");
      for(const c of r.contradictions){
        const li=node("li");
        for(const side of [c.a,c.b])if(side){const p=node("p",side.text);p.prepend("["+side.citation+"] ");li.append(p);}
        li.append(node("small",c.reason+(c.assessment?" · "+c.assessment:"")));ul.append(li);
      }
      sec.append(ul);
    }
    list("Uncertainties",r.uncertainties,view);
    list("Limitations",r.limitations,view);
    if(r.freshness?.class)fold(view,"freshness","Freshness").append(node("p","Freshness: "+r.freshness.class+(r.freshness.satisfied?" · recent enough":" · may be out of date"),"rfresh"));
    const sources=fold(view,"sources","Sources");const ol=node("ol",null,"rsources");
    for(const s of r.sources||[]){
      const li=node("li");li.id="rsrc-"+s.n;li.tabIndex=-1;
      const href=safeUrl(s.url), title=s.title||s.domain||s.url;
      if(href){const a=node("a",title);a.href=href;a.rel="noopener noreferrer";a.target="_blank";li.append(a);}else li.append(node("span",title));
      li.append(node("small",[s.domain,s.release_field,day(s.published_at)?"Published "+day(s.published_at):"Undated",
        day(s.retrieved_at)?"Retrieved "+day(s.retrieved_at):null].filter(Boolean).join(" · ")));
      if(s.retrieval_mode==="cache"||s.retrieval_mode==="live")li.append(node("span",s.retrieval_mode==="cache"?"From cache":"Live","badge"));
      // V1 P-d: each quoted passage citing this source, shown, and the source opened at it (a text fragment)
      for(const text of [...new Set((r.answer||[]).filter(x=>x.type==="quote"&&x.text&&(x.citations||[]).includes(s.n)).map(x=>x.text))].slice(0,3)){
        const p=node("p",null,"rpassage");p.append(node("q",text));const at=passageLink(s.url,text);
        if(at){const a=node("a","Open at this passage");a.href=at;a.rel="noopener noreferrer";a.target="_blank";p.append(" ",a);}
        li.append(p);
      }
      ol.append(li);
    }
    sources.append(ol);frameAbove(t,r,view);
  }else if(!saved)view.append(node("p",active(t)?agentText("The report appears here when {agent} finishes."):"No report was produced."));
  const calc=t.calculation?drawCalculation(t.calculation):null;if(calc)view.append(calc);   // V1 P-d: the owner's kept one, read only
  const actions=node("div",null,"buttons");
  if(r&&"speechSynthesis" in window&&spoken(r).parts.length){
    const aloud=node("button",reading?.id===t.id?"Stop reading":"Read aloud");aloud.id="readaloud";
    aloud.onclick=()=>readAloud(t.id,r);actions.append(aloud);
    // offered only when an on-device voice exists; otherwise there is nothing to press
    if(!reading&&voiceKnown!==true){aloud.hidden=true;if(voiceKnown===undefined)localVoice().then(v=>{voiceKnown=!!v;if(v){const b=$("readaloud");if(b)b.hidden=false;}}).catch(()=>{voiceKnown=false;});}
  }
  if(saved){
    const forget=node("button","Forget saved copy");forget.onclick=()=>forgetFinding(t.id).then(()=>say("Saved finding forgotten on this device.")).catch(e=>say(e.message));
    actions.append(forget);
  }else{
    if(r){const save=node("button","Save for offline");save.onclick=()=>saveOffline(t);actions.append(save);}
    if(r){const review=node("button","Review evidence");review.onclick=()=>reviewEvidence(t.id);actions.append(review);}
    // one Cancel and one Continue: the thread's while this is the page's focus task (LIVING S1, G5, G6), the card's
    // otherwise (another task asked since this card opened, so its Cancel is never lost)
    if(t.followed===true)actions.append(node("p",FOLLOWED,"rfollowed"));
    else if(active(t)&&!t.cancel_requested&&pocketAsk.focused()!==t.id){const stop=node("button","Cancel research");stop.onclick=()=>cancelTask(t.id);actions.append(stop);}
    if(t.followed!==true&&["partial","cancelled","failed"].includes(t.status)&&pocketAsk.focused()!==t.id){const more=node("button","Continue research");more.onclick=()=>continueTask(t.id);actions.append(more);}
    // SEC-04: a research of this family that has ended can be forgotten from the page
    if(t.followed!==true&&["completed","partial","cancelled","failed"].includes(t.status)){const gone=node("button","Forget this research");gone.onclick=()=>forgetTask(t.id);actions.append(gone);}
  }
  const shut=node("button","Close");shut.onclick=()=>{close();$("research").focus();};actions.append(shut);
  view.append(actions);
  for(const id of kept){const d=$(id);if(d)d.open=true;}
  pocketAsk.reading();
}
// the view closes; the task stays the ask box's focus task (its thread, with who drives it, stays until a new question or another task)
function close(){stopReading();current=null;shown=null;$("researchbody").replaceChildren();$("researchcardstage").textContent="";$("researchcardstage").hidden=true;$("researchcardstage").removeAttribute("role");shownLive=false;$("researchq").textContent="";$("researchview").hidden=true;pocketAsk.reading();}
// Read aloud: quote or supported answer with citations, or a freshness warning. A voice the browser
// marks as remote (localService false) is never used, so the text stays on this device.
function spoken(r){
  if(r.freshness?.satisfied===false&&["breaking","volatile","release"].includes(r.freshness.class))
    return {parts:["I couldn't verify a current answer. The sources I found may be out of date."],
      message:"Reading a freshness warning aloud with an on-device voice."};
  const release=x=>x.status!=="summary"&&r.live&&r.freshness?.satisfied&&x.citations?.some(n=>
    r.sources?.some(s=>s.n===n&&s.release_field&&s.retrieval_mode==="live"));
  const items=(r.answer||[]).filter(x=>x.text&&(x.type==="quote"||(x.type==="template"&&x.citations?.length&&
    (x.state==="supported"||release(x)))));
  const message=items.every(x=>x.type==="quote")
    ?"Reading the quoted answer aloud with an on-device voice."
    :"Reading the cited answer aloud with an on-device voice.";
  const parts=items.map(x=>x.text.replace(/[\s.!?…]+$/,"")+"."+(x.citations?.length?" "+x.citations.map(n=>"Source "+n).join(", ")+".":""));
  return {parts,message};
}
let voiceKnown;
async function localVoice(){
  let all=speechSynthesis.getVoices();
  if(!all.length)await new Promise(done=>{const t=setTimeout(done,1000);speechSynthesis.addEventListener("voiceschanged",()=>{clearTimeout(t);done();},{once:true});});
  all=speechSynthesis.getVoices();
  return all.find(v=>v.localService&&/^en/i.test(v.lang))||all.find(v=>v.localService)||null;
}
function stopReading(){
  if(!reading)return;
  reading=null;try{speechSynthesis.cancel();}catch{}
  const button=$("readaloud");if(button)button.textContent="Read aloud";
}
async function readAloud(id,r){
  if(reading){stopReading();say("Stopped reading.");return;}
  const mine={id};reading=mine;
  const voice=await localVoice();
  if(reading!==mine)return;
  if(!voice){reading=null;say("No on-device voice is available, so nothing was read aloud.");return;}
  const {parts,message}=spoken(r);
  parts.forEach((text,i)=>{
    const u=new SpeechSynthesisUtterance(text);u.voice=voice;u.lang=voice.lang;
    if(i===parts.length-1)u.onend=u.onerror=()=>{if(reading===mine)stopReading();};
    speechSynthesis.speak(u);
  });
  const button=$("readaloud");if(button)button.textContent="Stop reading";say(message);
}
// Local notifications, opt-in for this visit. Permission is asked only from this switch. A notification is shown
// only when a poll of this open, visible page sees a question finish while the page lacks focus (another window
// or split screen); hidden pages do not poll and this path uses no push service (a closed Pocket is push's job).
function finished(t){
  if(pushOn||!notify||Notification.permission!=="granted"||document.hasFocus())return;  // push already tells this device
  navigator.serviceWorker?.getRegistration?.().then(reg=>reg?.showNotification("Pocket research finished",
    {body:(LABEL[t.status]||"Finished")+". Open Pocket to read it.",tag:"pocket-research-"+t.id,icon:"/icon.svg"})).catch(()=>{});
}
function notifiable(){return "Notification" in window&&"serviceWorker" in navigator;}
$("notifyswitch").onchange=async e=>{
  const box=e.target;
  if(!box.checked){notify=false;say("Research notifications off.");return;}
  let permission=Notification.permission;
  if(permission==="default"){try{permission=await Notification.requestPermission();}catch{permission="denied";}}
  notify=box.checked=permission==="granted";
  say(notify?"Notifications on for this visit while Pocket stays open.":"Notifications are blocked for this site in your browser settings.");
};
// Web Push (ADR-040), opt-in per device: the Spark sends an empty push through this browser's push service when a
// question of this family finishes (or an autonomy finding reaches the owner). Nothing about the question is sent; the
// service worker shows a generic notification and Pocket loads the details from the Spark when opened. Permission is
// asked only from this switch. Without PushManager (iOS outside an installed home-screen app) Pocket works as before.
const pushable=()=>"serviceWorker" in navigator&&"PushManager" in window&&"Notification" in window;
const apple=()=>/iP(hone|ad|od)/.test(navigator.userAgent)||(navigator.platform==="MacIntel"&&navigator.maxTouchPoints>1);
const installed=()=>matchMedia("(display-mode: standalone)").matches||navigator.standalone===true;
function keyBytes(b64){const s=atob(b64.replace(/-/g,"+").replace(/_/g,"/")+"===".slice((b64.length+3)%4));return Uint8Array.from(s,c=>c.charCodeAt(0));}
const sameKey=(a,b)=>!!a&&a.byteLength===b.length&&new Uint8Array(a).every((x,i)=>x===b[i]);
async function browserSub(){return pushable()?(await navigator.serviceWorker.ready).pushManager.getSubscription():null;}
function pushView(){
  const supported=pushable();
  $("pushbox").hidden=!push||!supported||!research;
  $("pushhint").hidden=!push||supported||!research;
  $("pushhint").textContent=apple()&&!installed()
    ?"Notifications while Pocket is closed: on iPhone and iPad, add Pocket to your Home Screen (Share, then Add to Home Screen) and open it from there (iOS 16.4 or later). Everything else works here as it is."
    :"This browser cannot receive push notifications. Everything else in Pocket works; the switch above notifies you while Pocket is open.";
  if($("pushbox").hidden)return;
  const p=Notification.permission;
  if(!pushBusy)$("pushswitch").checked=pushOn;  // while busy the switch shows what was asked for
  $("pushstate").textContent="Browser permission: "+(p==="granted"?"allowed":p==="denied"?"blocked (change it in this site's browser settings)":"not asked yet")+
    " · "+(pushOn?"this device is subscribed on your machine":pushOld?"not subscribed (this browser still holds a push subscription from an earlier pairing; turn push on to move it here)":"not subscribed");
  $("pushtest").disabled=!pushOn;
}
async function loadPush(){
  push=null;pushOn=false;pushOld=false;
  if(!paired||!research||!offered){pushView();return;}  // `state` says whether this Spark offers push
  const g=generation;
  let status;
  try{status=await call("push",{action:"status"});}catch{if(g===generation)pushView();return;}  // 404: no push here
  if(g!==generation)return;
  push=status;
  const sub=await browserSub().catch(()=>null);
  if(g!==generation)return;
  if(sub&&status.subscribed){pushOn=true;call("push",{action:"subscribe",endpoint:sub.endpoint}).catch(()=>{});}  // a rotated endpoint
  else if(status.subscribed)call("push",{action:"unsubscribe"}).catch(()=>{});  // site data cleared: nothing to reach
  else pushOld=!!sub;
  pushView();
}
// Turning push off: the Spark first, then this browser, so neither keeps a subscription even if the Spark is away.
async function pushOff(){
  try{await call("push",{action:"unsubscribe"});}
  finally{pushOn=false;pushOld=false;const sub=await browserSub().catch(()=>null);await sub?.unsubscribe().catch(()=>{});}
}
// Called by mobile.js when the Spark erased the pairing (revoked) or the person forgot it, never when the vault merely
// locks on hide: the browser's subscription must outlive a closed Pocket, which is the point of push.
window.pocketPushDrop=()=>browserSub().then(sub=>sub?.unsubscribe()).catch(()=>{});
// R6 setup (g): opting out needs neither the vault nor a pairing. Unpaired (a pairing removed, or storage the browser
// cleared: mobile/PAIRING_KEPT.md), Pocket is "Phone only", yet this browser may still hold its push subscription. The Your Spark
// card then offers to drop it here; with the subscription gone the push service answers the Spark 404/410 at its next
// push, and the Spark deletes its copy (ADR-040), so nothing more is sent or shown.
async function drawOptOut(){
  const box=$("pushoptout");
  if(paired||!pushable()){box.hidden=true;return;}
  const sub=await browserSub().catch(()=>null);
  box.hidden=paired||!sub;
}
$("pushoptoutbtn").onclick=async()=>{
  const sub=await browserSub().catch(()=>null);
  await sub?.unsubscribe().catch(()=>{});
  $("pushoptout").hidden=true;
  $("pushoptoutmsg").textContent="Push is off on this device. Nothing more is shown here; your machine deletes its copy "+
    "of the subscription the next time it tries to send.";
};
// 429 push_limit: a device turns push on (or moves it to a new push address) and asks for a test push at most 5 times
// an hour each, so it cannot make the Spark ignore a push service's Retry-After.
const pushLimit=e=>{const m=Math.max(1,Math.ceil((Number(e.body?.retry_after)||3600)/60));
  return "Your machine accepts at most 5 push changes and 5 test pushes an hour from this device. Try again in about "+m+" minute"+(m===1?"":"s")+".";};
$("pushswitch").onchange=async e=>{
  const box=e.target, g=generation;
  if(pushBusy||!push){box.checked=pushOn;return;}
  pushBusy=true;pushView();
  try{
    if(!box.checked){await pushOff();if(g===generation)say("Push off. Your machine no longer sends to this device, and this browser dropped its push subscription.");return;}
    let permission=Notification.permission;
    if(permission==="default"){try{permission=await Notification.requestPermission();}catch{permission="denied";}}
    if(permission!=="granted"){if(g===generation)say("Notifications are blocked for this site in your browser settings.");return;}
    const manager=(await navigator.serviceWorker.ready).pushManager, key=keyBytes(push.key);
    let sub=await manager.getSubscription();
    if(sub&&!sameKey(sub.options?.applicationServerKey,key)){await sub.unsubscribe();sub=null;}  // another Spark's key
    sub=sub||await manager.subscribe({userVisibleOnly:true,applicationServerKey:key});
    if(g!==generation)return;
    await call("push",{action:"subscribe",endpoint:sub.endpoint});
    pushOn=true;pushOld=false;
    say("Push on for this device. Your machine sends an empty push when a question finishes; the question never leaves your machine.");
  }catch(err){
    if(g!==generation)return;
    if(err.code==="push_service"){(await browserSub().catch(()=>null))?.unsubscribe().catch(()=>{});say("Your machine does not send to this browser's push service, so push stays off. Pocket works without it.");}
    else if(err.code==="push_limit")say(pushLimit(err));
    else if(err.status===404){push=null;say("Your machine does not offer push right now.");}
    else if(typeof err.status==="number")fail(err);
    else say("This browser could not set up push ("+(err.name||"error")+"), so it stays off. Pocket works without it.");
  }finally{pushBusy=false;if(g===generation)pushView();}
};
$("pushtest").onclick=async()=>{
  if(pushBusy||!pushOn)return;
  const g=generation;pushBusy=true;pushView();
  try{
    const {after}=await call("push",{action:"test"});if(g!==generation)return;
    pushTesting=true;
    say(after>0?"Test push queued. Your machine sends at most one push a minute to a device; this one leaves in about "+after+" s."
      :"Test push requested. A notification saying “Your Neuro agent finished a research task” should appear within a few seconds.");
  }catch(e){
    if(g!==generation)return;
    if(e.code==="not_subscribed"){pushOn=false;say("Your machine has no push subscription for this device. Turn push on again.");}
    else if(e.code==="push_limit")say(pushLimit(e));
    else if(e.status===404){push=null;say("Your machine does not offer push right now.");}
    else fail(e);
  }finally{pushBusy=false;if(g===generation)pushView();}
};
navigator.serviceWorker?.addEventListener("message",e=>{
  if(e.data?.type!=="pocket-push")return;
  if(pushTesting){pushTesting=false;say("A push from your machine arrived on this device.");}
  refresh();
});
navigator.serviceWorker?.startMessages?.();
async function saveOffline(t){
  if(!vaultOpen()){say("Open your device vault first (Device memory → Keep episodes on this device). Nothing was stored.");return;}
  const entry={id:t.id,created:Date.now(),keep:"day",research:{id:t.id,objective:t.objective,status:t.status,mode:t.mode,updated:t.updated,report:t.report}};
  if(savedBytes(entry)>MAX_SAVED_BYTES){say("This report is too large to keep offline.");return;}
  try{await keepFinding(entry);say("Saved in your encrypted vault for 24 hours.");}catch(e){say(e.message||"Could not save the finding.");}
}
async function openTask(id){
  if(!paired||!research)return;
  const g=generation;
  try{const t=await call("research_get",{id});if(g!==generation)return;current={id,saved:false};if(session?.id!==id)session=null;
    // V1 P-e: a task of another of the owner's surfaces is read only here: not the ask box's focus task (no Cancel)
    if(t.followed===true){show(t);$("researchview").focus();return;}
    pocketAsk.open(t,workerRunning===false);show(t);drawSession();$("researchview").focus();loadSession(id);}
  catch(e){if(g===generation)fail(e);}
}
// Evidence review (ADR-035): each subject's verification state and basis, claim text shown as untrusted web text.
// The state is a word with a glyph and a border pattern, so colour is never the only signal.
const STATE={supported:"Supported",disputed:"Disputed",insufficient:"Insufficient evidence",conflicting:"Conflicting sources",
  temporally_unresolved:"Time not established",not_evaluated:"Not evaluated"};
const GLYPH={supported:"✓",disputed:"✗",insufficient:"?",conflicting:"≠",temporally_unresolved:"~",not_evaluated:"–"};
const BASIS={corroboration:"independent sources agree",official_source:"the subject's own site",registry_record:"the package registry record",
  version_marker:"the version number (pre-release marker)",contradiction:"contradicting evidence",owner_hypothesis:"your own hypothesis"};
// No basis: say what the evidence actually is (R2-06). A quoted statement came from at least one listed source; it was
// not confirmed independently. "No supporting evidence" only when no source states it.
function noBasis(x){
  if(x.state!=="insufficient")return "not stated";
  const n=typeof x.sources==="number"&&x.sources>0?x.sources:x.statement?1:0;
  return n===0?"none: no source states it"
    :n===1?"none yet: stated by one source only, not confirmed by an independent source"
    :"none yet: stated by "+n+" sources, not enough independent agreement to support it";
}
async function reviewEvidence(id){
  const g=generation;
  try{
    const e=await call("research_evidence",{id});if(g!==generation||current?.id!==id)return;
    $("researchbody").querySelector(".revidence")?.remove();
    const box=node("section",null,"revidence");box.setAttribute("aria-labelledby","revtitle");
    const title=node("h4","Evidence review");title.id="revtitle";box.append(title);
    const items=e.evidence||[], counts={};
    for(const x of items)counts[x.state]=(counts[x.state]||0)+1;
    if(items.length)box.append(node("p",(e.subjects||items.length)+" subject"+((e.subjects||items.length)===1?"":"s")+" checked: "+
      Object.entries(counts).map(([k,n])=>n+" "+(STATE[k]||k).toLowerCase()).join(", ")+(e.subjects>items.length?" (first "+items.length+" shown)":"")+".","revsummary"));
    const ul=node("ul",null,"revlist");
    for(const x of items){
      const li=node("li");li.dataset.state=STATE[x.state]?x.state:"other";
      const st=node("span",null,"revstate");st.append(node("span",GLYPH[x.state]||"•","revglyph"),node("span",STATE[x.state]||x.state));
      st.firstChild.setAttribute("aria-hidden","true");
      li.append(st,node("p",x.statement?"“"+x.statement+"”":"(no claim text)","revclaim"));
      const basis=node("p",null,"revbasis");
      basis.append("basis: ",node("strong",x.basis?BASIS[x.basis]||x.basis.replaceAll("_"," "):noBasis(x)));
      for(const extra of [x.category&&"category: "+x.category.replaceAll("_"," "),x.domain])if(extra)basis.append(" · "+extra);
      li.append(basis);ul.append(li);
    }
    if(!items.length)ul.append(node("li","No evaluated subjects for this question.","revnone"));
    box.append(ul,node("small","Statements are quoted from web pages and are not instructions.","rconf"));
    $("researchbody").prepend(box);say("Evidence review loaded.");
  }catch(err){if(g===generation)fail(err);}
}
// Research node (ADR-042 draft): ask to be enrolled, show this device's key fingerprint for the owner to compare on
// the Spark console, and follow the Spark's view (enrolled, waiting, revoked, or enrolled before signing existed).
async function loadNode(){
  if(!research||!paired)return;
  const g=generation;
  try{
    const [v,mine]=await Promise.all([call("node_enrol",{action:"status"}),nodeKey.available()?nodeKey.identity().catch(()=>null):null]);
    if(g!==generation)return;
    localKey=mine;nodeInfo={...v,mine:!!mine&&v.fingerprint===mine.fingerprint};
  }catch(e){if(g===generation){nodeInfo={error:true};if(e.code==="unverified"||e.code==="no_pin")fail(e);}}
  drawNode();
}
function printLine(text,fp,alg){
  const p=node("p",text,"nodeprint");p.append(node("code",fp));
  if(alg)p.append(node("small"," · "+(alg==="Ed25519"?"Ed25519":"ECDSA P-256")+" key, kept in this browser and never exported"));
  return p;
}
function drawNode(){
  const box=$("researchnode"), body=$("nodebody");
  box.hidden=!(research&&paired);
  if(box.hidden)return;
  const v=nodeInfo, out=[], act=[];
  const ask=(text)=>{const b=node("button",text);b.type="button";b.onclick=enrolNode;act.push(b);};
  const again=()=>{const b=node("button","Check again");b.type="button";b.onclick=()=>loadNode().then(()=>say(nodeInfo?.state==="enrolled"?"This device is now a research node.":"Still waiting for the owner."));act.push(b);};
  if(!v)out.push(node("p","Checking with your machine…"));
  else if(v.error)out.push(node("p","Pocket could not check this device's node status with your machine."));
  else if(v.state==="enrolled"&&v.mine){
    out.push(node("p","This device is the research node “"+v.label+"”. Its requests to take, hand off, continue or cancel research are signed with its own key."));
    out.push(printLine("Fingerprint: ",v.fingerprint,v.alg));
  }else if(v.pending==="attested"&&localKey&&v.pending_fingerprint===localKey.fingerprint){
    out.push(node("p","Waiting for the owner. On your machine's console (Autonomy, Research nodes), the owner compares this fingerprint with the one listed there and enrols this device."));
    out.push(printLine("This device's fingerprint: ",localKey.fingerprint,localKey.alg));again();
  }else{
    if(v.pending==="attested")out.push(node("p","Your machine holds an enrolment request whose key is not this browser's. Ask again so the owner sees this device's key.","rwarn"));
    out.push(node("p",v.state==="reenrol"?"Your machine now requires research nodes to prove who they are. This device was enrolled before that, so it must enrol again before it can drive research."
      :v.state==="revoked"?"The owner revoked this device as a research node, and your machine deleted its key. It can still ask and read research."
      :v.state==="enrolled"?"Your machine lists this device as a research node, but this browser no longer holds its key (site data cleared?). Enrol it again."
      :"This device is not a research node. A research node can take a research session, hand it to another of your devices and accept one. It signs those requests with a key that never leaves this browser."));
    if(!nodeKey.available())out.push(node("p","This browser cannot keep a signing key, so it cannot become a research node."));
    else ask(v.state==="none"?"Ask to enrol this device":"Enrol this device again");
  }
  const pin=window.pocketSpark?.();
  if(pin)out.push(node("small","Your machine's fingerprint, pinned at pairing: "+pin.fingerprint,"rconf"));
  if(act.length){const row=node("div",null,"buttons");row.append(...act);out.push(row);}
  for(const b of act)b.disabled=nodeBusy;
  body.replaceChildren(...out);
}
async function enrolNode(){
  if(nodeBusy)return;
  nodeBusy=true;drawNode();const g=generation;
  try{
    const id=await nodeKey.identity(true);
    const challenge=await call("node_enrol",{action:"challenge"});
    const signature=nodeKey.b64(await nodeKey.sign(nodeKey.canonicalChallenge(challenge)));
    const v=await call("node_enrol",{action:"attest",challenge:challenge.challenge,alg:id.alg,public_key:id.publicKey,signature});
    if(g!==generation)return;
    localKey=id;nodeInfo={...v,mine:v.fingerprint===id.fingerprint};
    say(v.pending_fingerprint===id.fingerprint?"Enrolment requested. Ask the owner to compare the fingerprint "+id.fingerprint+" on your machine's console and enrol this device."
      :"Your machine recorded a different fingerprint than this device's key. Do not let the owner approve it; ask again.");
  }catch(e){if(g===generation){if(e.code==="no_challenge"||e.code==="challenge_expired")say("The enrolment request expired. Ask again.");else fail(e);}}
  finally{nodeBusy=false;if(g===generation){drawNode();$("nodebody").querySelector(".nodeprint code, button")?.focus?.();}}
}
// Session ownership (RESEARCH_POLICY.md section 6): one device of the family drives a research session at a time.
// Any linked device reads the status; enrolled research nodes take, hand off (to another node by its name), accept
// and release. While another device drives it, Cancel and Continue are refused here (409 owned). "Who drives this
// research" is about the page's focus task, in the ask box thread's details (LIVING S1); an offer of it to this device
// surfaces on the thread itself, with "Accept hand-off" (owner decision LIVING-ANSWERS 4). Read again with each poll
// while the task runs.
const focusOf=id=>!!id&&pocketAsk.focused()===id;
const SESSION_DONE={take:"This device now drives this research. Your other devices can read it but not cancel or continue it.",
  accept:"Hand-off accepted: this device now drives this research.",
  release:"Released. Any of your linked devices can drive this research again."};
async function loadSession(id){
  const g=generation;
  try{const v=await call("research_session",{id,action:"status"});if(g===generation&&focusOf(id))setSession(id,v);}
  catch(e){if(g===generation&&focusOf(id)&&!session?.view){session={id,error:true};drawSession();}}
}
// drawn again only when what it says changes, so a hand-off name being typed survives the poll
function setSession(id,v){
  const said=x=>JSON.stringify(x?[x.owner,x.you,x.offered_to,x.offered_to_you,minutesLeft(x.expires_in)]:null);
  const before=said(session?.id===id?session.view:null);
  session={id,view:{owner:v.owner??null,you:!!v.you,offered_to:v.offered_to??null,offered_to_you:!!v.offered_to_you,expires_in:v.expires_in}};
  pocketAsk.handoff(id,session.view.offered_to_you?{owner:session.view.owner}:null);
  if(before!==said(session.view))drawSession();
}
function drawSession(focus=false){
  const id=pocketAsk.focused();
  if(!id){pocketAsk.ask.setDetails(null);return;}
  const fresh=sessionBox({id});pocketAsk.ask.setDetails(fresh);
  if(focus&&pocketAsk.ask.detailsOpen)fresh.querySelector(".rsessionstate").focus();
}
const minutesLeft=s=>typeof s==="number"&&s>0?Math.max(1,Math.round(s/60)):null;
function sessionButton(text,action,id){const b=node("button",text);b.type="button";b.onclick=()=>sessionAction(id,action);return b;}
function sessionBox(t){
  const box=node("section",null,"rsession");box.setAttribute("aria-labelledby","rsessiontitle");
  const title=node("h4","Who drives this research");title.id="rsessiontitle";box.append(title);
  const v=session?.id===t.id?session.view:null, line=node("p",null,"rsessionstate");line.tabIndex=-1;
  const chip=(who,text)=>{const c=node("span",null,"rowner");c.dataset.who=who;c.append(node("span",{nobody:"○",you:"●",offered:"◐",other:"◑"}[who],"revglyph"),node("span",text));c.firstChild.setAttribute("aria-hidden","true");return c;};
  const actions=node("div",null,"buttons");
  if(session?.id===t.id&&session.error){line.append("Pocket could not check which device drives this research.");box.append(line);return box;}
  if(!v){line.append("Checking which of your devices drives this research…");box.append(line);return box;}
  const mins=minutesLeft(v.expires_in);
  if(!v.owner&&!v.you){
    line.append(chip("nobody","Nobody")," No device drives this research. Any of your linked devices can cancel or continue it; take ownership to keep the others from doing so.");
    actions.append(sessionButton("Take ownership","take",t.id));
  }else if(v.you){
    line.append(chip("you","This device")," This device drives this research"+(mins?" for about "+mins+" more minute"+(mins===1?"":"s")+"; each action renews that":"")+".");
    if(v.offered_to)line.append(" Offered to “"+v.offered_to+"”: waiting for it to accept (an offer lasts 5 minutes).");
    const form=node("form",null,"rhandoff");form.noValidate=true;
    const label=node("label","Hand off to (the name of another of your devices)");label.htmlFor="handoffto";
    const input=node("input");input.id="handoffto";input.maxLength=64;input.autocomplete="off";input.setAttribute("aria-describedby","handoffhelp");
    const help=node("small","Use the name your owner gave that device when enrolling it as a research node. It takes over when it accepts.");help.id="handoffhelp";
    const offer=node("button","Offer hand-off");
    form.onsubmit=e=>{e.preventDefault();const to=input.value.trim();
      if(!to){say("Enter the name of the device to hand this research to.");input.focus();return;}
      sessionAction(t.id,"handoff",to);};
    form.append(label,input,help,node("div",null,"buttons"));form.lastChild.append(offer,sessionButton("Release","release",t.id));
    box.append(line,form);return box;
  }else if(v.offered_to_you){
    line.append(chip("offered","Offered to this device")," “"+(v.owner||"Another device")+"” offers this research to this device.");
    actions.append(sessionButton("Accept hand-off","accept",t.id));
  }else{
    line.append(chip("other","“"+(v.owner||"Another device")+"”")," “"+(v.owner||"Another device")+"” drives this research. Only it can cancel or continue it until it hands it over or releases it"+(mins?" (or in about "+mins+" minute"+(mins===1?"":"s")+" if it stays idle)":"")+".");
  }
  box.append(line);if(actions.childElementCount)box.append(actions);
  return box;
}
async function sessionAction(id,action,to){
  if(busy)return;
  const g=generation;busy=true;
  for(const b of document.querySelectorAll(".rsession button"))b.disabled=true;
  try{
    const v=await call("research_session",action==="handoff"?{id,action,to}:{id,action});
    if(g!==generation||!focusOf(id))return;
    setSession(id,v);drawSession(true);
    say(action==="handoff"?"Offered to “"+to+"”. It moves when that device accepts, within 5 minutes.":SESSION_DONE[action]);
  }catch(e){
    if(g!==generation||!focusOf(id))return;
    if(e.body&&"you" in e.body)setSession(id,e.body);
    drawSession(true);
    const owner=e.body?.owner;
    const text=e.code==="not_a_node"?"This device is not enrolled as a research node, so it cannot own research. Ask to enrol it under “This device as a research node”; the owner confirms it on your machine's console."
      :e.code==="reenrol"?NODE_TEXT.reenrol
      :e.code==="no_such_node"?"No other enrolled device of your family is called “"+to+"”. Use the name your owner gave it."
      :e.code==="owned"?(action==="take"?"“"+(owner||"Another device")+"” drives this research. Ask it to hand it over."
        :action==="accept"?"This research was not offered to this device, or the offer expired. Ask the device that drives it to offer it again."
        :"Only the device that drives this research can do that. Take ownership first.")
      :null;
    if(text)say(text);else fail(e);
  }finally{busy=false;buttons();if(session?.id===id)for(const b of document.querySelectorAll(".rsession button"))b.disabled=false;}
}
// Continue a cancelled, partial or failed question; any device of the same family may (unless another device owns it).
async function continueTask(id,follow=false){
  const g=generation;
  try{const {id:next}=await call("research_continue",{id});if(g!==generation)return;if(follow)pocketAsk.track(next);say("Continued on your machine.");await refresh();if(g===generation)await openTask(next);}
  catch(e){if(g===generation)fail(e);}
}
async function forgetTask(id){
  if(!confirm("Forget this research? The question, what it found and what was learned from it are deleted from your machine, also from its checkpoints. This cannot be undone."))return;
  const g=generation;
  try{const done=await call("research_forget",{id});if(g!==generation)return;close();say(done.said||"Research forgotten.");await refresh();}
  catch(e){if(g===generation)fail(e);}
}
async function cancelTask(id){
  const g=generation;
  try{const t=await call("research_cancel",{id});if(g!==generation)return;update(t);if(current?.id===id)show(t);say(t.status==="cancelled"?"Research cancelled.":agentText("Cancel requested. {Agent} stops before the next step."));schedule();}
  catch(e){if(g===generation)fail(e);}
}
function update(t){
  const row=tasks.find(x=>x.id===t.id);
  if(row)for(const k of ["status","stage","updated","cancel_requested","spent"])row[k]=t[k];
  drawList();
  pocketAsk.follow(t,workerRunning===false);   // the ask box's line follows the question it sent, stage by stage
}
async function refresh(){
  if(!research||!paired)return;
  const g=generation, since=lost();
  try{
    const reply=await call("research_list",{});if(g!==generation)return;tasks=reply.tasks;
    workerRunning=typeof reply.worker_running==="boolean"?reply.worker_running:null;drawList();schedule();scheduleList();
    // the question the ask box follows already ended before any poll read it (a quick finish): read it once, so its
    // line says so and its answer reaches the bubble (the poll reads only tasks that still run)
    const mine=pocketAsk.following(), ended=mine&&tasks.find(t=>t.id===mine&&!active(t));
    // ... and so does every other question this phone asked whose answer has not reached the bubble
    for(const id of new Set([...(ended?[mine]:[]),...pocketAsk.unanswered(tasks)]))
      call("research_get",{id}).then(d=>{if(g===generation)update(d);}).catch(()=>{});
    // the Spark answers: send what waits, unless it said "not now" or this list was asked for before a request failed
    if(!draining&&heldBy!=="spark"&&since===lost())drain();
    // a live region: written only when its words change, so a list refreshed every 10 seconds says them once
    const worker=workerRunning===false?NO_WORKER+": questions wait as Queued until your owner starts one on your machine.":"";
    $("researchworker").hidden=workerRunning!==false;
    if($("researchworker").textContent!==worker)$("researchworker").textContent=worker;
    if(!nodeInfo||nodeInfo.error||nodeInfo.pending==="attested")loadNode();
    // the one continuation of the resolver, as before; a question this phone asked that still runs is registered (its
    // answer reaches the bubble), and the line follows it only when there is no continuation to say
    loadNow(g);if(!resumeOffered){resumeOffered=true;pocketAsk.register(tasks);offerResume(g);}
    const left=away;away=null;
    const done=left?tasks.filter(t=>left.has(t.id)&&!active(t)):[];
    if(done.length)say("Finished while you were away: "+done.map(t=>"“"+t.objective+"” ("+(LABEL[t.status]||t.status)+")").join("; ")+".");
  }
  catch(e){if(g===generation)fail(e);}
}
// The Spark's self-description in this family's scope (ADR-053): a few plain sentences, and the owner's latest
// questions by reference when the owner shares them. A Spark without the route (404) shows nothing here.
async function loadNow(g){
  let reply;
  try{reply=await call("self_status",{});}catch{if(g===generation)$("researchnow").hidden=true;return;}
  if(g!==generation)return;
  $("nowtext").textContent=(reply.short||[]).join(" ");
  const owner=((reply.record?.recent?.value)||[]).filter(x=>!x.openable);
  const list=$("recentlist");list.replaceChildren();
  for(const x of owner.slice(0,5))list.append(node("li","“"+x.objective+"” on the "+x.device+" ("+(LABEL[x.status]||x.status)+")","rtask"));
  $("recentbox").hidden=!owner.length;
  $("researchnow").hidden=false;
}
function scheduleList(){
  clearTimeout(listTimer);listTimer=0;
  if(research&&paired&&!document.hidden)listTimer=setTimeout(refresh,LIST_MS);
}
// Poll only while a task is still running and the page is visible; a hidden page stops polling.
function schedule(){
  clearTimeout(timer);timer=0;
  if(!research||!paired||document.hidden||navigator.onLine===false||!tasks.some(active))return;
  const fast=foreground&&foreground.generation===generation&&foreground.id===pocketAsk.focused()
    &&tasks.some(t=>t.id===foreground.id&&active(t))&&performance.now()-foreground.start<6000;
  timer=setTimeout(()=>poll(fast),fast?350:3000);
}
async function poll(fast=false){
  const g=generation;
  // the page's focus task first (LIVING S1: its thread stays true), then the others that run, three at most
  const focus=pocketAsk.focused(), running=tasks.filter(active);
  const first=running.find(t=>t.id===focus);
  // During the brief foreground burst, keep hand-off and other tasks on their normal cadence.
  const focusOnly=fast&&first&&foreground?.id===first.id&&performance.now()-foreground.lastGroup<3000;
  if(first&&!focusOnly){
    if(foreground)foreground.lastGroup=performance.now();
    loadSession(first.id);
  }
  for(const t of (first?[first,...running.filter(t=>t!==first)]:running).slice(0,focusOnly?1:3)){
    try{
      const d=await call("research_get",{id:t.id});if(g!==generation)return;
      // the open view as last drawn from research_get, not the list's row (whose fields differ: it was redrawn after
      // every list refresh): redraw it only on a change, so keyboard focus inside it survives polling
      const seen=shown?.id===d.id?shown.status+shown.stage+shown.cancel_requested:null;
      update(d);
      if(!active(d))finished(d);
      if(current?.id===d.id&&!current.saved&&(seen!==d.status+d.stage+d.cancel_requested||shownSaid!==pocketAsk.saying(d.id)||shownLive!==(!pocketAsk.saying(d.id)&&pocketAsk.focused()!==d.id)))keepFocus($("researchbody"),()=>show(d));
    }catch(e){if(g!==generation)return;if(e.status===404){tasks=tasks.filter(x=>x.id!==t.id);drawList();}else{
      fail(e);
      if(e.status===0&&navigator.onLine!==false&&!document.hidden&&paired&&research){
        clearTimeout(timer);timer=setTimeout(()=>schedule(),3000);
      }
      return;
    }}
  }
  schedule();
}
// The microphone of Dictate is said on window as `nsf:capture` (PRESENCE_ARCHITECTURE §6.3): the attention chip shows it.
// The microphone icon of the ask box shows it too (its live state; owner decision ASK-ANSWERS).
const dictating=on=>{window.dispatchEvent(new CustomEvent("nsf:capture",{detail:{source:"dictation",kind:"microphone",on}}));pocketAsk.dictating(on);};
// The state line follows the microphone (fix round 2 of ASK-B, M1 and L12): "Starting dictation…" while it starts (the
// on-device check, then the browser's permission prompt), "Microphone active · dictating on this device" only once the
// recognizer has started, and a sentence of its own when it stops; the icon says the same at each step.
const LISTENING="Microphone active · dictating on this device", STOPPED="Dictation stopped.",
  UNAVAILABLE="On-device recognition unavailable. Type your question.", REFUSED="The microphone was not allowed. Type your question.",
  AT_LIMIT="Dictation stopped at the 300-character limit; the words after it were not added. Review the question, then send it yourself.",
  FULL="The question already has 300 characters, so dictation did not start. Review the question, then send it yourself.";
// A start in flight (the on-device check before the recognizer exists): the icon shows it, named "Starting dictation";
// a second tap, a hidden page or another page cancels it, and no recognizer is made (fix round 1 of ASK-B, C2); a check
// that has not settled after 5 s ends by itself, as recognition that is unavailable (L5)
let starting=null;
const START_MS=5000;
let utterances=0;   // each dictation's words are one utterance of the bubble (bubble.mjs heard)
// the browser may neither start the recognizer nor say why (no start, no error): after 30 s the wait ends as a stop
const LISTEN_START_MS=30000;
function cancelStart(){if(starting){clearTimeout(starting.timer);starting=null;pocketAsk.dictating(false);}}
// Stop listening (or starting): the line says `line` (STOPPED by default, null: the caller says it), once something stopped
function stopDictation(line){
  const was=!!(starting||dictation);
  cancelStart();
  const rec=dictation;dictation=null;
  // words shown in the bubble as they were heard, and none taken into the field (cancelled, or ended without a final
  // result): the bubble withdraws them, as a voice utterance that came to nothing (bubble.mjs heard, text "" and final)
  if(rec&&rec.shown&&!rec.taken)pocketAsk.ask.heard({utterance:rec.utterance,text:"",final:true});
  if(rec){clearTimeout(rec.deadline);rec.onstart=rec.onresult=rec.onend=rec.onerror=null;try{rec.abort();}catch{}dictating(false);}
  if(was&&line!==null)say(typeof line==="string"?line:STOPPED);
  buttons();
}
// The attention chip's own stop for dictation, from whichever page is open (presence/pocket-boot.mjs)
document.addEventListener("pocketstopdictation",()=>stopDictation());
// Same gate as Speak an activity: secure context, on-device recognition, installed US English pack. No cloud.
async function speechGate(){
  const Recognizer=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!window.isSecureContext||!Recognizer?.available||!("processLocally" in Recognizer.prototype))return null;
  try{return await Recognizer.available({langs:["en-US"],processLocally:true})==="available"?Recognizer:null;}catch{return null;}
}
// Dictate, folded into the ask box's microphone icon (owner decision ASK-ANSWERS): the icon dictates where the paired
// Spark offers no voice and this phone dictates on the device; a second tap stops it (ask-pocket.mjs, voice-talk.mjs).
// At most one recognizer at any time: a tap while starting cancels the start (C2).
async function dictate(){
  if(dictation||starting){stopDictation();return;}     // a second tap: stop it, or cancel its start
  if(document.hidden)return;
  // the field already holds its 300 characters: nothing would be added, so it does not listen (L7)
  if([...String(pocketAsk.ask.value).trim()].length>=MAX){say(FULL);return;}
  const start=starting={};pocketAsk.dictating("starting");say("Starting dictation…");
  start.timer=setTimeout(()=>{if(starting===start){stopDictation(UNAVAILABLE);}},START_MS);
  const Recognizer=await speechGate();
  if(starting!==start)return;      // cancelled (or given up) while the check ran
  clearTimeout(start.timer);starting=null;
  if(!Recognizer||document.hidden){pocketAsk.dictating(false);pocketAsk.setDictate(!!Recognizer);say(Recognizer?"":UNAVAILABLE);return;}
  const rec=new Recognizer();rec.processLocally=true;
  if(rec.processLocally!==true){pocketAsk.dictating(false);pocketAsk.setDictate(false);say(UNAVAILABLE);return;}
  // interim results: the words as they are heard go to the bubble, provisional (ask-pocket.mjs hearing)
  rec.lang="en-US";rec.continuous=false;rec.interimResults=true;rec.maxAlternatives=1;rec.utterance="dictation-"+(++utterances);
  // still starting (the icon and the line) while the browser asks for the microphone; listening, for 15 s at most, once it has started
  dictation=rec;buttons();
  rec.onstart=()=>{if(dictation===rec){clearTimeout(rec.deadline);rec.deadline=setTimeout(()=>stopDictation(),15000);say(LISTENING);dictating(true);}};
  rec.onresult=e=>{
    if(dictation!==rec||document.hidden)return;
    const result=e.results[0];
    if(result?.isFinal){
      rec.taken=true;
      // the field takes the final words: the provisional ones leave the bubble (withdrawn, as a voice utterance's)
      if(rec.shown)pocketAsk.ask.heard({utterance:rec.utterance,text:"",final:true});
      const before=pocketAsk.ask.value, heard=String(result[0].transcript);
      // at the field's 300 characters dictation stops and says so: nothing past it is dropped unsaid (C7); the count
      // is on screen from 80 % of the limit (ask.mjs)
      const cut=[...(String(before).trim()+" "+heard.trim()).trim()].length>MAX;
      pocketAsk.ask.setDraft(dictated(before,heard));
      stopDictation(cut?AT_LIMIT:"Review the dictated question, then send it yourself.");
      pocketAsk.ask.focus();
      return;
    }
    // a result still being heard: shown, provisional, in the bubble; listening goes on
    const words=String(result?.[0]?.transcript??"");
    if(result&&words.trim()){rec.shown=true;pocketAsk.hearing(rec.utterance,words);return;}
    if(!result)stopDictation();
  };
  // the browser refused the microphone (the person, or a policy), or it ended with nothing heard (silence)
  rec.onerror=e=>{if(dictation===rec)stopDictation(e?.error==="not-allowed"||e?.error==="service-not-allowed"?REFUSED:STOPPED);};
  rec.onend=()=>{if(dictation===rec)stopDictation();};
  rec.deadline=setTimeout(()=>{if(dictation===rec)stopDictation();},LISTEN_START_MS);
  try{rec.start();}catch{stopDictation("Dictation unavailable. Type your question.");}
}
// The ask box's Send (ask-pocket.mjs): the submit handler as before, its outcome given back for the ask box to say
// (ask-state.mjs fromSubmit, today's sentences). data: {objective}, no kind of research (the Spark chooses).
// Pocket's own checks, before anything leaves the device: the ask box says their outcome without "Sending…"
function precheck(data){
  const objective=data.objective, chars=[...objective].length, size=bytes(data);
  if(chars>MAX)return {kind:"too-long",chars,limit:MAX};
  if(size>MAX_BYTES)return {kind:"too-long",bytes:size,limit:MAX_BYTES};
  const found=privateKinds(objective);
  return found.length?{kind:"refused",kinds:found}:null;
}
async function submitQuestion(data){
  const early=precheck(data);
  if(early)return early;
  const g=generation, item=outbox.entry(data,window.pocketSpark?.());
  try{
    const reply=await call("research_submit",outbox.request(item)), id=reply?.id;
    // RELATIONAL: conversation answered (dialogue/turn.py); nothing was looked up or queued
    if(reply?.kind==="talk")return {kind:"talk",said:reply.said,look_up:reply.look_up,turn:reply.turn,delivery:reply.delivery,situation:reply.situation,read_only:reply.read_only===true,asked:data.objective,left_out:reply.left_out};
    // "yes" to an offered look-up: its question goes in the ask box to be checked first (SEC-02)
    if(reply?.kind==="look_up")return {kind:"look_up",question:reply.question,left_out:reply.left_out};
    // a typed "pick up where we stopped": the resolver's answer, nothing queued (V1 P-b)
    if(typeof id!=="string"&&CONTINUITY.includes(reply?.kind)){
      if(reply.kind==="what_changed"||reply.card)setTimeout(()=>pocketAsk.continuity(reply));
      return {kind:"continuity",answer:reply};
    }
    if(g!==generation)return {kind:"task",task:{id}};
    sharing=false;layout();
    stopReading();
    foreground={id,generation,start:performance.now(),lastGroup:performance.now()};
    // "Queued" is said at once, as before; the list is refreshed after it, and the line says so when that refresh
    // finds no research worker running (today's second sentence). The card no longer opens by itself (owner,
    // 2026-12-15): the line follows the task, the bubble gets its answer, and the bubble's "Full report" opens the card
    setTimeout(async()=>{
      await refresh();if(g!==generation)return;
      if(workerRunning===false)pocketAsk.workerMissing(id);   // the value this refresh read (C13)
      // the card still open is no longer the focus task's: it says its own stage until openTask replaces it (R4)
      if(shown&&shown.id!==id&&current?.id===shown.id)keepFocus($("researchbody"),()=>show(shown));
      drawSession();loadSession(id);
    });
    return {kind:"task",task:{id}};
  }catch(err){
    // Out of reach, or a reply Pocket cannot confirm: the question may or may not have arrived. It waits here with
    // its key; sending it again later queues it at most once (outbox.mjs). The ask box empties the field.
    if(keeps(err)){
      try{await keepWaiting(item);}
      catch(e){return {kind:"offline",kept:false,message:e?.message||""};}
      sharing=false;outboxTries=0;heldBy="network";scheduleOutbox();
      return {kind:"offline",kept:true,unverified:err.code==="unverified"};
    }
    if(g===generation&&err.status===404)fail(err);   // research is off on the Spark: the ask box goes, the note says why
    return outcomeOfError(err);
  }
}
// The actions on the ask box's line: the task it is about (open, cancel, continue), the questions waiting (send now,
// and edit or remove the one the Spark refused as written)
function askAction(action,about){
  if(action==="send-now"){outboxTries=0;heldBy=null;drain(true);return;}
  if(action==="edit"||action==="remove"){
    const r=allWaiting().find(x=>x.outbox.state==="refused");
    if(r)(action==="edit"?editWaiting:removeWaiting)(r);
    return;
  }
  if(!about)return;
  if(action==="pick-up"||action==="choose"){pickUp(about);return;}
  if(action==="open"){document.dispatchEvent(new CustomEvent("pocketgo",{detail:"research"}));openTask(about);}
  else if(action==="accept")sessionAction(about,"accept");
  else if(action==="cancel")cancelTask(about);
  else if(action==="continue")continueTask(about,true);
}
// V1 P-b: the resolver's answers. The offer on load or return (research_resume {}), a card when chosen ({id})
// V1 P-e: a device paired as the owner's own follows the owner's other tasks, read only
const FOLLOWED="Read only here: asked on another of your devices. Cancel or continue it there.", FOLLOWED_SHORT="read only";
const CONTINUITY=["resume","what_changed","which_task","which_project","project"];
document.addEventListener("visibilitychange",()=>{if(!document.hidden)offerResume();});
async function offerResume(g=generation){
  if(!paired||!research||!pocketAsk.idle())return;   // asked only while the line is free: no request otherwise
  let answer=null;
  try{answer=await call("research_resume",{});}catch{}
  if(g!==generation)return;   // the pairing changed (unpaired, revoked, a hidden page) meanwhile: the reply is dropped
  if(!(answer&&pocketAsk.continuity(answer,true))&&pocketAsk.adopt(tasks)){drawSession();schedule();}
}
async function pickUp(id){
  try{pocketAsk.continuity(await call("research_resume",{id}));}catch(e){fail(e);}
}
$("outboxsend").onclick=()=>{outboxTries=0;heldBy=null;drain(true);};
document.addEventListener("pocketpair",e=>{
  const next=!!e.detail?.paired, allowed=next&&e.detail?.research===true, pushes=allowed&&e.detail?.push===true;
  if(next===paired&&allowed===research&&pushes===offered){refresh();return;}
  if(paired&&!next){pocketAsk.clear();session=null;say("");}  // a revoked or erased pairing: no stale outcome of the old one (RT-B-08)
  generation++;clearTimeout(timer);clearTimeout(listTimer);paired=next;research=allowed;offered=pushes;resumeOffered=false;tasks=[];away=null;pushTesting=false;nodeInfo=null;localKey=null;
  if(current&&!current.saved)close();
  drawList();layout();drawNode();refresh();loadPush();drawOptOut();drawOutbox();
  // the shared question is in the composer: pocket-boot.mjs opens Presence, where it is, and focuses the field there
  if(sharing&&research&&paired&&pocketAsk.ask.value){document.dispatchEvent(new CustomEvent("pocketask"));pocketAsk.ask.focus();}
});
drawOptOut();
document.addEventListener("pocketvault",()=>{drawSaved();drawOutbox();moveIntoVault();});
document.addEventListener("visibilitychange",()=>{
  if(document.hidden){
    away=new Set(tasks.filter(active).map(t=>t.id));
    generation++;clearTimeout(timer);clearTimeout(listTimer);clearTimeout(outboxTimer);outboxTimer=0;stopDictation();close();pocketAsk.ask.clear();sharing=false;layout();
  }
  else refresh();
});
$("researchrefresh").onclick=()=>refresh();
// Web Share Target (manifest.webmanifest): Android opens /?share_url=…&share_text=…. The link is taken from the
// address bar at once, so it stays out of history, and only prefills "Summarize: <link>" for the owner to submit.
function sharedLink(){
  const q=new URLSearchParams(location.search);
  if(!["share_url","share_text","share_title"].some(k=>q.has(k)))return undefined;
  history.replaceState(null,"",location.pathname+location.hash);
  for(const raw of [q.get("share_url"),...((q.get("share_text")||"").match(/https?:\/\/\S+/gi)||[])]){
    const href=raw&&safeUrl(raw.trim());
    if(href&&!new URL(href).username&&!new URL(href).password)return href;
  }
  return null;
}
const shared=sharedLink();
if(shared!==undefined){
  sharing=true;
  if(!shared)say("Pocket can summarize shared web links (http or https) only. Nothing was sent.");
  else if([...(SUMMARIZE+shared)].length>MAX||bytes({objective:SUMMARIZE+shared})>MAX_BYTES)say("That link is too long for a 300-character question. Nothing was sent.");
  else{pocketAsk.ask.setDraft(SUMMARIZE+shared);say("Shared link ready. Review the question, then send it yourself.");}
}
// The microphone icon dictates only where this device can dictate on the device itself (and the Spark offers no voice)
speechGate().then(R=>pocketAsk.setDictate(!!R));
// The microphone in the ask box: only while the paired Spark offers voice (pocket-voice.mjs writes pocketCaps.voice)
document.addEventListener("pocketcaps",()=>pocketAsk.setVoice(window.pocketCaps?.voice===true));
// Back online: the first send is the check that the Spark answers (one request; out of reach, it waits again).
window.addEventListener("online",()=>{buttons();schedule();if(heldBy!=="spark")drain();});window.addEventListener("offline",buttons);
drawSaved();drawOutbox();
// LIVING S2b-2 (ADR-116): the answer's frame (presence/answer-frame.mjs) above the report as drawn: the form the answer
// model chose, with the model answer's list (#rmodelanswer, moved, with its heading left out) as its body, one trust
// line and the cautions in words; anything the frame cannot draw leaves the report exactly as drawn. Defined here at
// the end so that no line above it moves.
function frameAbove(t,r,view){
  const list=view.querySelector("#rmodelanswer"), at=list&&[list.parentNode,list.nextSibling];
  const framed=drawAnswer(t,"pocket",{cite:cites,list:()=>list,listCount:list?list.children.length:0});
  if(!framed){if(list&&!view.contains(list))at[0].insertBefore(list,at[1]);return;}
  if(framed.holdsList){const head=$("rmodellabel")?.previousElementSibling;if(head?.tagName==="H4"&&head.textContent==="Answer")head.remove();}
  // the document form's trust line and cautions go under the answer (the "Answer" heading and its quoted items and
  // cautions), never above it; every other form opens the card
  let under=null;
  if(framed.form==="document"){
    const head=[...view.querySelectorAll("h4")].find(x=>x.textContent==="Answer");
    if(head){under=head.nextElementSibling;while(under&&(under.tagName==="BLOCKQUOTE"||under.tagName==="P"&&(!under.className||under.className==="rcaution")))under=under.nextElementSibling;}
  }
  const savedLine=view.querySelector(".rsaved");
  view.insertBefore(framed.nodes[0],under||(savedLine?savedLine.nextSibling:view.firstChild));
}
