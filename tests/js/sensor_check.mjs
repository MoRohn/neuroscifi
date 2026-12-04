// Run the shipped UI code with synthetic media, DOM events, a virtual clock and an inspected transport.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {randomUUID} from "node:crypto";
import vm from "node:vm";
const ui=readFileSync(new URL("../../src/neuroscifi/pocket/web/mobile.js",import.meta.url),"utf8");
const markup=readFileSync(new URL("../../src/neuroscifi/pocket/web/index.html",import.meta.url),"utf8");
const nodes=new Map(), listeners={}, intervals=new Map(), timeouts=new Map(), network=[], tracks=[];
let now=0, seq=0, pendingGrant=null, respond=null, playError=null;
// what the light reader drew from: whether its <video> was in the document then (WebKit starts no stream otherwise)
const made=[], drawn=[];
function element(){
  return {focus(){},textContent:"",disabled:false,checked:false,hidden:false,dataset:{},kids:[],append(...c){this.kids.push(...c);},replaceChildren(){this.kids=[];},remove(){this.removed=true;},setAttribute(k,v){this[k]=v;},
    getContext(){return {drawImage(src){drawn.push(!!src.attached&&!src.removed);},getImageData(){return {data:[45,45,45,255]};}};},
    async play(){if(playError){const e=playError;playError=null;throw e;}},pause(){}};
}
const videos=()=>made.filter(e=>e.tag==="video");
for(const m of markup.matchAll(/\bid="([^"]+)"/g)) nodes.set(m[1],element());
const document={hidden:false, getElementById(id){assert(nodes.has(id),id);return nodes.get(id);},
  createElement:tag=>{const e=element();e.tag=tag;made.push(e);return e;},body:{append(...c){for(const e of c)e.attached=true;}},createTextNode:s=>s,querySelectorAll:()=>[],addEventListener:(e,f)=>listeners[e]=f};
function stream(){
  const track={stopped:false,stop(){this.stopped=true;}}; tracks.push(track);
  return {getTracks:()=>[track]};
}
class AudioContext {
  createAnalyser(){return {getFloatTimeDomainData:b=>b.fill(.02)};}
  createMediaStreamSource(){return {connect(){}};}
  async resume(){} async close(){}
}
// a capture says when it starts and stops (`nsf:capture`, the shell's attention chip, package 3C)
const captures=[];class CustomEvent{constructor(type,init){this.type=type;this.detail=init?.detail;}}
const window={isSecureContext:true,addEventListener:(e,f)=>listeners[e]=f,dispatchEvent:e=>captures.push([e.type,{...e.detail}])};
const ctx=vm.createContext({document,window,CustomEvent,AudioContext,Float32Array,crypto:{randomUUID},performance:{now:()=>now},
  navigator:{mediaDevices:{getUserMedia:async()=>pendingGrant?await pendingGrant:stream()}},
  setInterval:f=>(intervals.set(++seq,f),seq),clearInterval:id=>intervals.delete(id),
  setTimeout:(f,d)=>(timeouts.set(++seq,{f,due:now+d}),seq),clearTimeout:id=>timeouts.delete(id),
  fetch:async(path,options)=>{
    const data=JSON.parse(options.body);network.push([path,data]);
    const answer=respond&&respond(path,data);if(answer)return answer;
    return {ok:true,json:async()=>path==="/api/pair"?{key:"test"}:{records:[],prediction:{}}};
  }});
vm.runInContext(ui,ctx);
async function tick(ms){
  for(let i=0;i<ms;i+=100){
    now+=100;
    for(const [id,t] of [...timeouts])if(t.due<=now){timeouts.delete(id);t.f();}
    for(const f of [...intervals.values()])await f();
  }
}
const n=id=>nodes.get(id);
await n("sound").onclick();await tick(1700);
assert.equal(n("draft").textContent,"sound · moderate");assert(tracks.at(-1).stopped);
await n("survey").onclick();await tick(8200);assert.equal(n("draft").textContent,"dynamics · steady");assert(tracks.at(-1).stopped);
await n("light").onclick();assert.equal(n("draft").textContent,"light · dim");
assert(tracks.at(-1).stopped);assert.deepEqual(network,[]);
// each capture lit the shell's chip while it ran and put it out when it ended (package 3C); the light reader's <video>
// was in the document while it read (WebKit starts no stream otherwise) and left with the capture
assert.deepEqual(captures.map(([t,d])=>[t,d.source,d.kind,d.on]),[
  ["nsf:capture","sensing","microphone",true],["nsf:capture","sensing","microphone",false],
  ["nsf:capture","sensing","microphone",true],["nsf:capture","sensing","microphone",false],
  ["nsf:capture","sensing","camera",true],["nsf:capture","sensing","camera",false]]);
assert.deepEqual(drawn,[true],"the frame was read from a <video> in the document");
assert.equal(videos().length,1);assert.equal(videos()[0].removed,true,"the reader left the document with the capture");
// An error after getUserMedia (the camera gives no frame: play() fails): the capture stops through stop(), the reader
// leaves the document, the track ends and the chip goes off.
playError=Error("no frame");await n("light").onclick();
assert.equal(videos().length,2);assert.equal(videos()[1].removed,true,"the reader left on the error path");
assert(tracks.at(-1).stopped);assert.equal(n("status").textContent,"Sensors off");
assert.deepEqual(captures.slice(-2).map(([,d])=>[d.source,d.kind,d.on]),[["sensing","camera",true],["sensing","camera",false]]);
assert.equal(drawn.length,1,"no frame read on the error path");n("message").textContent="";
n("code").value="test";await n("pairform").onsubmit({preventDefault(){}});
await n("save").onclick();
let saves=()=>network.filter(([path])=>path==="/api/save").map(([,body])=>body);
assert.equal(saves()[0].learn,false);
await n("listen").onclick();await tick(64000);assert.equal(saves().length,1);n("stop").onclick();
n("auto").checked=true;await n("listen").onclick();await tick(64000);
assert.equal(saves().length,2);assert.equal(saves()[1].learn,true);
assert.deepEqual(Object.keys(saves()[1]).sort(),["channel","id","learn","value"]);
n("stop").onclick();await tick(65000);assert.equal(saves().length,2);assert(!n("auto").checked);
await n("listen").onclick();await tick(301000);assert(tracks.at(-1).stopped);
let grant;pendingGrant=new Promise(r=>grant=r);
const acquisition=n("sound").onclick();document.hidden=true;listeners.visibilitychange();
const late=stream();grant(late);await acquisition;assert(late.getTracks()[0].stopped);assert.equal(intervals.size,0);
assert.equal(n("draft").textContent,"No observation waiting.");
pendingGrant=null;document.hidden=false;await n("listen").onclick();tracks.at(-1).onmute();
assert(tracks.at(-1).stopped);
assert.deepEqual(captures.slice(-2).map(([,d])=>d.on),[true,false],"a muted or ended track puts the chip out");
// A live capture on a page that goes to the background (privatePause): stopped, and the chip goes out.
await n("listen").onclick();document.hidden=true;listeners.visibilitychange();document.hidden=false;
assert(tracks.at(-1).stopped);assert.deepEqual(captures.slice(-2).map(([,d])=>d.on),[true,false],"a hidden page puts the chip out");
await n("listen").onclick();listeners.pagehide();
assert(tracks.at(-1).stopped);assert.deepEqual(captures.slice(-2).map(([,d])=>d.on),[true,false],"pagehide puts the chip out");
const before=network.length;
await n("speak").onclick();assert.match(n("message").textContent,/unavailable/);
let recognition,availability="available";
class Recognizer {
  static async available(options){assert.equal(options.processLocally,true);return availability;}
  get processLocally(){return this.local;} set processLocally(x){this.local=x;}
  start(){assert(this.local); recognition=this;} abort(){this.aborted=true;}
}
window.SpeechRecognition=Recognizer;
availability="downloadable";await n("speak").onclick();assert.equal(recognition,undefined);
availability="available";await n("speak").onclick();
function result(s){return {results:[Object.assign([{transcript:s}],{isFinal:true})]};}
recognition.onresult(result("Walk with Jane."));assert.match(n("draft").textContent,/No observation/);
await n("speak").onclick();recognition.onresult(result("Walk."));assert.equal(n("draft").textContent,"activity · walk");
assert.equal(n("learn").checked,false);
await n("speak").onclick();const lateResult=recognition.onresult;n("stop").onclick();lateResult(result("rest"));assert.match(n("draft").textContent,/No observation/);
// marking by voice lit the chip while the microphone listened: three listenings (a name rejected, "Walk.", stopped),
// each one "on" and one "off" (the pack that was only downloadable never opened the microphone)
assert.deepEqual(captures.filter(([,d])=>d.source==="mark-voice").map(([,d])=>[d.kind,d.on]),
  [["microphone",true],["microphone",false],["microphone",true],["microphone",false],["microphone",true],["microphone",false]]);
assert.equal(network.length,before);
// Evening review: sensor time, waiting draft, paused learning, forget this session, per-pattern mute.
assert.notEqual(n("lastactive").textContent,"none since this page opened");assert.notEqual(n("lastactive").textContent,"active now");
assert(!network.some(([path,body])=>JSON.stringify(body).includes("lastactive")));
n("drop").onclick();assert.equal(n("waiting").textContent,"nothing");
assert.equal(n("evenbridge").hidden,false);
const findButton=(list,text)=>list.kids.flatMap(li=>li.kids).find(k=>k.textContent===text);
respond=(path,body)=>path==="/api/state"?{ok:true,json:async()=>({records:[{id:"a",channel:"sound",value:"soft",learn:true},{id:"b",channel:"light",value:"dim",learn:false}],prediction:{},muted:["activity"]})}:null;
await n("refresh").onclick();
assert.equal(n("changed").kids.length,1);assert(findButton(n("changed"),"Forget this"));
assert.equal(n("patterns").kids.length,2);
respond=(path,body)=>path==="/api/mute"?{ok:true,json:async()=>({unlearned:1})}:path==="/api/state"?{ok:true,json:async()=>({records:[],prediction:{},muted:["sound"]})}:null;
const mark=network.length;await findButton(n("patterns"),"Stop learning this pattern").onclick();
assert.deepEqual(network[mark],["/api/mute",{channel:"sound"}]);assert.match(n("message").textContent,/paused for sound. 1 observation/);
respond=path=>path==="/api/save"?{ok:false,status:423,json:async()=>({})}:null;
await n("sound").onclick();await tick(1700);n("learn").checked=true;await n("save").onclick();
assert.match(n("message").textContent,/Learning is paused for sound/);
let failing=true;const forgot=[];
respond=(path,body)=>{if(path==="/api/forget"||path==="/api/forget_episode"){forgot.push(body.id);if(failing&&forgot.length===2)return {ok:false,status:500,json:async()=>({})};}return null;};
await n("forgetsession").onclick();
assert.match(n("sessionprogress").textContent,/^Forgot \d+ of \d+\. 1 could not be confirmed/);
failing=false;forgot.length=0;await n("forgetsession").onclick();
assert.equal(forgot.length,1);assert.match(n("sessionprogress").textContent,/^Forgot all 1 items/);
await n("forgetsession").onclick();assert.match(n("sessionprogress").textContent,/Nothing shared/);
window.pocketSetPair("");assert.equal(n("evenbridge").hidden,true);
// Whatever ended them (a reading, Stop, the deadline, an error after getUserMedia, a muted track, a hidden page,
// pagehide, Stop during speech), every capture said "on" once and then "off" once, with the same source and kind.
assert(captures.length>=20,captures.length);
for(let i=0;i<captures.length;i+=2){
  assert.equal(captures[i][1].on,true,"capture "+i+" starts");
  assert.deepEqual(captures[i+1]?.[1],{...captures[i][1],on:false},"capture "+i+" ends once, as it started");
}
console.log("Passed capture events: one on and one off for each capture on every end; the light reader in the document while it reads and removed after, also on the error path.");
console.log("Passed evening review: sensor time, waiting draft, pattern mute and resume labels, paused-learning message, partial and complete forget this session.");
console.log("Passed local-only speech feature gate, unavailable pack, third-party name rejection, approved label review and late-result suppression.");
console.log("Passed synthetic sound/light, local-only default, reviewed share, opt-in automatic share, session deadline, stop, hidden pending permission, route mute and wire schema.");
