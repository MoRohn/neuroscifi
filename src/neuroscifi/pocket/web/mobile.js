"use strict";
const el = id => document.getElementById(id);
let key = "", draft = null, selected = null, generation = 0, sharing = false, lastActive = 0;
let reach = "", refused = false, muting = false, pairingNow = false, messageTimer = 0, lingering = "", pointerIn = false, problem = null, held = "", heldFor = "";
let probeTimer = 0, probeDelay = 0, restoring = false;
// Requests to the Spark that failed, from any part of Pocket (reached(false)). A reply to a request sent before the
// latest failure says nothing about reaching the Spark now (research-ui.mjs reads it through window.pocketLost).
let lost = 0;
// A pairing invitation from a QR code (ADR-043): https://<host>/neurosf/pair#pair=<code> from "Add a device".
// The fragment never reaches a server. It is read once and removed from the address bar and this tab's history at
// once (the browser's own history may still list the visited link; the code works once, for 5 minutes), and used only
// when the person taps Pair, with "via": "invitation" so the Spark accepts only its own invitation from a link, never
// a linked device's handoff code (a link cannot put this device into someone else's family). The address becomes
// #spark, so the router (presence/pocket-boot.mjs) opens Your Spark; the code never reaches the router or the history.
const INVITED = "This device was invited to pair with your machine. Tap Pair to finish.";
const manualPairHelp = el("pairhelp").textContent;
function readInvite(hash) {   // undefined: no invitation in this address; null: one that holds no valid code
  const direct = globalThis.location?.pathname === "/neurosf/pair";
  if (!direct && !/^#pair=/.test(hash)) return undefined;
  const m = /^#pair=([A-Za-z0-9_-]{16,64})$/.exec(hash);
  // Both scans and typed addresses open Your machine. Drop the invitation in one history update.
  const path = direct ? "/neurosf" : location.pathname + location.search;
  globalThis.history?.replaceState?.(null, "", path + "#spark");
  return m ? m[1] : null;
}
let invited = readInvite(globalThis.location?.hash ?? "") ?? null;
// The Spark's signing key as pinned at pairing (ADR-042 draft): kept with the credential, in tab memory, sealed on the phone (pair-keep.mjs) or in the vault.
// research-ui.mjs checks every research reply against it before showing anything as from your Spark.
let spark = null;
function showPin() {   // a bridge without research pins nothing; research-ui.mjs explains a missing pin where it matters
  el("sparkprint").textContent = key && spark ? "Your machine's key fingerprint, pinned when this device paired: " + spark.fingerprint : "";
  el("sparkprint").hidden = !el("sparkprint").textContent;
}
const shared = new Map();  // ids this tab shared since pairing: memory only, never sent anywhere
const guards = new Set();  // one-shot actions in flight (double-tap guard), released shortly after they finish
const paused = channel => "Learning is paused for " + channel + ". Resume it under Evening review, or share without learning.";
const UNREACHABLE = "Your machine is unreachable. Check that this device is on the same network and Pocket is running on your machine.";
// One status line (U-09): a plain confirmation (`transient`, "Paired.") shows for 6 seconds, longer while the focus or the pointer is in the bar (B1, holding()); errors, stops and refusals
// stay until Dismiss (RT-B-02). A problem is never lost to a confirmation (L8): set aside (`held`), it comes back when the confirmation leaves or is dismissed, unannounced (back()); a newer problem replaces it; the success of the same action (`act`: "pair", "share", "review") ends that action's problem instead (H1). `problem`: the shown problem's action ("" none), null for no problem.
const statusText = (text, transient = false, act = "") => { if (!text && held) return back(); if (!text || !transient) held = heldFor = ""; else if (problem !== null) [held, heldFor] = act && problem === act ? ["", ""] : [el("message").textContent, problem]; else if (act && heldFor === act) held = heldFor = "";
  el("message").removeAttribute?.("aria-live"); el("message").textContent = text; lingering = ""; pointerIn = false; problem = text && !transient ? act : null; clearTimeout(messageTimer);
  if (text && transient) messageTimer = setTimeout(() => { if (el("message").textContent === text) { if (holding()) lingering = text; else back(); } }, 6000);
}, back = () => { const m = el("message"), quiet = !!held; if (quiet) m.setAttribute?.("aria-live", "off"); m.textContent = held; problem = quiet ? heldFor : null; held = heldFor = lingering = "";
  if (quiet) setTimeout(() => m.removeAttribute?.("aria-live"), 1000); };   // the same message coming back: not announced again
// Focus moves only when the control that had it was disabled or hidden by the action (WCAG 2.4.3).
function rescue(target) {
  const active = document.activeElement;
  if (!active || active === document.body || active.disabled || active.checkVisibility?.() === false) target.focus?.();
}
async function once(name, action) {
  if (guards.has(name)) return;
  guards.add(name);
  try { return await action(); } finally { setTimeout(() => guards.delete(name), 600); }
}
// The header tells the truth about the Spark: paired and answering, unreachable, offline, or refused (U-19).
function linkText() {
  const offline = navigator.onLine === false;
  el("linkstate").textContent = !key ? (refused ? "Not paired · pair again" : "Phone only") + (offline ? " · offline" : "")
    : offline ? "Paired · this device is offline" : reach === "checking" ? "Checking your machine…"
    : reach === "down" ? "Paired · machine unreachable" : "Paired with your machine";
  // the attention chip shows these words while they say something is wrong (presence/pocket-boot.mjs, row 6)
  el("linkstate").dataset.ok = offline || (!key && refused) || (key && reach === "down") ? "no" : "yes";
}
// Paired but unreachable (a bridge restart, a dropped request): check again with backoff (1 s doubling to 30 s) until
// the Spark answers, then reload state so the header, Research and Voice come back without a reload (R2-01). A reload
// keeps the pairing: the phone keeps it sealed with a device key (O-3, pair-keep.mjs; it was tab memory only, POC-07),
// and on load it is restored and checked with your machine before the header says "Paired", as the vault's copy is.
function reached(ok) {
  if (!ok) lost++;
  if (!key) return;
  const next = ok ? "ok" : "down", was = reach;
  if (reach !== next) { reach = next; linkText(); }
  if (!ok) { if (!probeTimer) reprobeLater(); return; }
  clearTimeout(probeTimer); probeTimer = 0; probeDelay = 0;
  if (was === "down") restore();
}
function reprobeLater() {
  probeDelay = Math.min(30000, probeDelay ? probeDelay * 2 : 1000);
  probeTimer = setTimeout(() => { probeTimer = 0; if (key && reach === "down") restore(); }, probeDelay);
}
function restore() {
  if (restoring) return;
  restoring = true;
  historyView().then(() => {   // api() records the outcome via reached(); a vault pairing is now confirmed too
    if (el("pairhelp").textContent.startsWith("Your machine did not answer")) el("pairhelp").textContent = "This tab is paired from your vault. Shared observations expire after 24 hours.";
  }, () => {}).finally(() => { restoring = false; });
}
function stopProbing() { clearTimeout(probeTimer); probeTimer = 0; probeDelay = 0; }
// A 403 to a credential this tab holds: the Spark erased the pairing. Say so, forget it here and in the vault.
function revoked() {
  if (!key) return;
  key = ""; spark = null; refused = true; shared.clear(); stopProbing(); showPin(); coded = false; askKeep(false);
  el("pairform").hidden = false; el("paired").hidden = true;
  el("pairhelp").textContent = "Your machine no longer accepts this pairing. Enter a new code from your machine or a linked device.";
  el("history").replaceChildren(); el("forecast").textContent = ""; el("handoff").textContent = "";
  linkText(); statusText("Your machine no longer accepts this pairing. Pair again.", false, "pair");
  window.pocketDropPair?.(); window.pocketPushDrop?.(); dispatchEvent(new Event("nsf:forget"));
  pairing(false); buttons();
}

async function api(route, data) {
  const headers = {"Content-Type": "application/json"}, sent = key, since = lost;
  if (key) headers.Authorization = "Bearer " + key;
  let response;
  try {
    const signal = route === "pair" ? globalThis.AbortSignal?.timeout?.(15000) : undefined;
    response = await fetch("/api/" + route, {method:"POST", headers, signal, body:JSON.stringify(data), cache:"no-store", credentials:"omit"});
  } catch {
    if (sent && sent === key) reached(false);
    throw Object.assign(Error("Machine unreachable"), {status: 0});
  }
  if (sent && sent === key) {
    if (response.status === 403 && route !== "pair") { revoked(); throw Object.assign(Error("Pairing refused"), {status: 403, revoked: true}); }
    if (since === lost) reached(true);
  }
  if (!response.ok) {
    const body = await Promise.resolve(response.json?.()).catch(() => ({}));
    throw Object.assign(Error("Machine returned " + response.status), {status: response.status, code: body?.error, said: typeof body?.said === "string" ? body.said : undefined});
  }
  if ((route === "save" || route === "episode") && data.id) shared.set(data.id, route === "save" ? "forget" : "forget_episode");
  return response.json();
}
function review(item) {
  draft = item;
  el("draft").textContent = item ? item.channel + " · " + item.value : "No observation waiting.";
  el("draft").dataset.waiting = item ? "yes" : "no";   // the attention chip's "1 to review" (row 7)
  el("learn").checked = false;
  el("waiting").textContent = item ? item.channel + " · " + item.value : "nothing";
  buttons();
}
function buttons() {
  el("save").disabled = !key || !draft || sharing;
  el("drop").disabled = !draft || sharing;
  el("auto").disabled = !key || !!selected;
  for (const id of ["sound","survey","light","listen","speak"]) el(id).disabled = !!selected;
  el("stop").disabled = !selected;
  el("evenbridge").hidden = !key;
  el("evenpair").hidden = !!key;
  const nudge = el("pairnudge");                  // unpaired: say where pairing starts, at the top of the page
  if (nudge) nudge.hidden = !!key || !!invited;
}
function sensorTime() {
  el("lastactive").textContent = el("sensor").dataset.live === "yes" ? "active now"
    : lastActive ? new Date(lastActive).toLocaleTimeString([], {hour:"numeric", minute:"2-digit"}) : "none since this page opened";
}
// Tells the Research panel whether this pairing may research (the bridge says so in `state` only when enabled).
function pairing(research, push = false) { document.dispatchEvent?.(new CustomEvent("pocketpair", {detail:{paired:!!key, research, push}})); }
function item(channel, value) { return {id:crypto.randomUUID(), channel, value}; }
// Every live capture is said on window as `nsf:capture` (PRESENCE_ARCHITECTURE §6.3): the shell's attention chip shows
// it on every page, with "Stop sensing" (#stop). Said once when the input is live and once when it stops.
function capture(run, source, kind) {
  run.capture = {source, kind};
  window.dispatchEvent(new CustomEvent("nsf:capture", {detail:{source, kind, on:true}}));
}
function stop(reason = "Sensors off") {
  generation++;
  const old = selected;
  selected = null;
  if (old) {
    clearInterval(old.timer);
    clearTimeout(old.deadline);
    if (old.rec) { old.rec.onresult = old.rec.onend = old.rec.onerror = null; try { old.rec.abort(); } catch {} }
    if (old.stream) old.stream.getTracks().forEach(track => track.stop());
    if (old.ctx) old.ctx.close().catch(()=>{});
    if (old.video) { old.video.pause(); old.video.srcObject = null; old.video.remove(); }
    if (old.capture) window.dispatchEvent(new CustomEvent("nsf:capture", {detail:{...old.capture, on:false}}));
  }
  el("auto").checked = false;
  if (el("sensor").dataset.live === "yes") lastActive = Date.now();
  el("sensor").dataset.live = "no";
  sensorTime();
  el("status").textContent = reason;
  buttons();
  if (old) rescue(draft ? el("draft") : el(old.origin || "sound"));
}
async function acquire(kind, timed = false, survey = false) {
  if (selected || document.hidden) return;
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    statusText("Open this page over trusted HTTPS, or use localhost on the same device."); return;
  }
  const serial = ++generation;
  const run = {auto:timed && !!key && el("auto").checked, pending:false, origin:timed ? "listen" : survey ? "survey" : kind};
  selected = run; buttons(); rescue(el("stop"));
  el("status").textContent = "Requesting " + (kind === "sound" ? "microphone" : "camera");
  // Also bounds a pending request or a camera that never produces a frame.
  run.deadline = setTimeout(()=>{ if (serial === generation) stop("Session ended"); },timed ? 300000 : 20000);
  try {
    const stream = await navigator.mediaDevices.getUserMedia(kind === "sound"
      ? {audio:{channelCount:1,echoCancellation:false,noiseSuppression:false,autoGainControl:false},video:false}
      : {audio:false,video:{facingMode:{ideal:"environment"},width:{ideal:320},height:{ideal:240}}});
    if (serial !== generation || document.hidden) {stream.getTracks().forEach(t=>t.stop()); return;}
    run.stream = stream; run.inputs = noteInputs(stream);
    stream.getTracks().forEach(track=>{
      track.onended = track.onmute = ()=>{if (serial === generation) stop("Input interrupted");};
    });
    el("sensor").dataset.live = "yes"; sensorTime();
    capture(run, "sensing", kind === "sound" ? "microphone" : "camera");
    if (kind === "light") {
      el("status").textContent = "Camera active · measuring light";
      // In the document, or WebKit never starts the stream (play() waits forever); it shows nothing, takes no focus and
      // no room, is not announced (style.css .frame-reader), and leaves with the capture (stop()).
      const v = document.createElement("video");
      run.video = v; v.muted = true; v.playsInline = true; v.srcObject = stream;
      v.className = "frame-reader"; v.tabIndex = -1; v.setAttribute("aria-hidden", "true"); v.disablePictureInPicture = true;
      document.body.append(v);
      await v.play();
      while (run.checks) await run.checking;   // a frame is read only once every device-change check is over
      if (serial !== generation) return;
      const canvas = document.createElement("canvas"); canvas.width = canvas.height = 1;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(v,0,0,1,1);
      const [r,g,b] = ctx.getImageData(0,0,1,1).data;
      const y = .2126*r+.7152*g+.0722*b;
      review(item("light", y<65 ? "dim" : y<175 ? "midrange" : "bright"));
      canvas.width = 0;
      stop(); return;
    }
    const ctx = new AudioContext(); run.ctx = ctx;
    await ctx.resume(); if (serial !== generation) return;
    const analyser = ctx.createAnalyser(); analyser.fftSize = 2048;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const buf = new Float32Array(analyser.fftSize);
    const envelope=[];
    let power=0, count=0, lastShare=performance.now(), lastPreview=lastShare;
    el("status").textContent = survey ? "Microphone active · 8-second sound pattern" : timed ? "Listening · up to five minutes" : "Microphone active · sampling";
    run.timer = setInterval(async ()=>{
      if (serial !== generation) return;
      if (document.hidden) { stop(); return; }
      // while a device change is checked, readings are dropped (no draft, no share), as an immediate stop would
      if (run.checks) { power=0; count=0; envelope.length=0; lastPreview=performance.now(); return; }
      analyser.getFloatTimeDomainData(buf);
      let samplePower=0;
      for(const v of buf) samplePower+=v*v;
      power+=samplePower;
      if(survey) envelope.push(10*Math.log10(Math.max(samplePower/buf.length,1e-12)));
      count += buf.length; buf.fill(0);
      const now = performance.now();
      if(survey){
        if(now-lastPreview<8000)return;
        if(envelope.length<40){stop();statusText("Too few sound samples. Try again.", false, "review");return;}
        envelope.sort((a,b)=>a-b);
        const spread=envelope[Math.floor(.90*envelope.length)]-envelope[Math.floor(.10*envelope.length)];
        review(item("dynamics",spread<6?"steady":spread<16?"variable":"wide"));stop();return;
      }
      if (now-lastPreview < 1500) return;
      const db = 10*Math.log10(Math.max(power/count,1e-12));
      const reading = item("sound", db < -45 ? "soft" : db < -22 ? "moderate" : "strong");
      power=0; count=0; lastPreview=now;
      if (!timed || !run.auto) review(reading);
      if (!timed) { stop(); return; }
      if (run.auto && !run.pending && now-lastShare >= 60000) {
        lastShare=now; run.pending=true;
        try { await api("save",{...reading,learn:true}); if (generation===serial) await historyView(); }
        catch (e) { if (generation===serial) { stop(); if (!e.revoked) statusText(e.status===423 ? paused("sound")+" Automatic sharing stopped." : e.status===0 ? UNREACHABLE+" Automatic sharing stopped." : "Sync interrupted. Check history before restarting."); } }
        finally {run.pending=false;}
      }
    },100);
  } catch {
    if (serial === generation) {stop("Sensors off"); statusText("Capture unavailable. Check permissions or try a different input.");}
  }
}
async function spokenActivity() {
  if (selected || document.hidden) return;
  review(null);
  const Recognizer = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!window.isSecureContext || !Recognizer?.available || !("processLocally" in Recognizer.prototype)) {
    statusText("On-device recognition unavailable. Tap an activity instead."); return;
  }
  const serial = ++generation, run = {origin:"speak"};
  selected = run; buttons(); rescue(el("stop"));
  el("status").textContent = "Checking local speech support";
  run.deadline = setTimeout(()=>{if (serial===generation) stop("Voice input ended");},10000);
  try {
    const available = await Recognizer.available({langs:["en-US"],processLocally:true});
    if (serial!==generation || document.hidden) return;
    if (available!=="available") {
      stop(); statusText("Local US English pack unavailable. Tap an activity instead.", false, "review"); return;
    }
    const rec = new Recognizer(); run.rec=rec;
    rec.processLocally=true;
    if (rec.processLocally!==true) { stop(); statusText("Local recognition unavailable.", false, "review"); return; }
    rec.lang="en-US"; rec.continuous=false; rec.interimResults=false; rec.maxAlternatives=1;
    rec.onresult=e=>{
      if (serial!==generation || document.hidden) return;
      // Require the complete final utterance to be a single allowed label.
      const results=e.results;
      if (results.length===1 && results[0].isFinal) {
        const label=results[0][0].transcript.trim().toLowerCase().replace(/[.!?]$/,"");
        if (["focus","walk","rest","other"].includes(label)) {
          review(item("activity",label)); statusText("Review the suggested activity before sharing.", true, "review");
        } else statusText("Speech discarded. Tap an activity or try a single label.", false, "review");
      }
      stop();
    };
    rec.onerror=rec.onend=()=>{if (serial===generation) stop();};
    el("sensor").dataset.live="yes"; sensorTime();
    capture(run, "mark-voice", "microphone");
    el("status").textContent="Microphone active · listening for one activity";
    rec.start();
  } catch {if(serial===generation){stop();statusText("Local speech unavailable. Tap an activity instead.", false, "review");}}
}
function failure(e, text, act = "") {
  if (!e.revoked) statusText(e.status === 0 ? UNREACHABLE + " " + text : e.status === 507 ? "Your machine has paused new writes because its storage needs attention. " + text : text, false, act);
}
async function forgetItem(r) {
  try {await api(r.episode?"forget_episode":"forget",{id:r.id}); await historyView(); el("refresh").focus();} catch (e) {failure(e, "Could not confirm deletion. Refresh and retry.");}
}
let patternButtons = new Map();
async function setMute(channel, on) {
  if (muting) return;  // a double click sends one request and reports its count (P-05)
  muting = true; for (const b of patternButtons.values()) b.disabled = true;
  try {
    const reply = await api(on ? "mute" : "unmute", {channel});
    await historyView();
    const n = reply.unlearned;
    statusText(on ? "Learning paused for "+channel+". "+(n === 1 ? "1 observation no longer changes" : n+" observations no longer change")+" the forecast."
      : "Learning resumed for "+channel+". New observations can opt in again.");
  } catch (e) {failure(e, "Could not confirm the change. Refresh and retry.");}
  finally {
    muting = false; for (const b of patternButtons.values()) b.disabled = false;
    (patternButtons.get(channel) || el("refresh")).focus?.();
  }
}
function reviewView(records, muted) {
  const learning = records.filter(r => r.learn), counts = {};
  el("changed").replaceChildren(); el("patterns").replaceChildren();
  for (const r of learning) {
    counts[r.channel] = (counts[r.channel] || 0) + 1;
    const li = document.createElement("li"), btn = document.createElement("button");
    li.append(document.createTextNode(r.channel+" · "+r.value));
    btn.textContent = "Forget this"; btn.ariaLabel = "Forget this: "+r.channel+" · "+r.value; btn.onclick = () => forgetItem(r);
    li.append(btn); el("changed").append(li);
  }
  if (!learning.length) { const li = document.createElement("li"); li.append(document.createTextNode("Nothing shared is changing the forecast.")); el("changed").append(li); }
  patternButtons = new Map();
  for (const channel of [...new Set([...Object.keys(counts), ...muted])].sort()) {
    const on = !muted.includes(channel), li = document.createElement("li"), btn = document.createElement("button");
    li.append(document.createTextNode(channel+(on ? " · "+counts[channel]+" learning" : " · learning paused")));
    btn.textContent = on ? "Stop learning this pattern" : "Resume learning"; btn.ariaLabel = btn.textContent+": "+channel;
    btn.disabled = muting; btn.onclick = () => setMute(channel, on); patternButtons.set(channel, btn); li.append(btn); el("patterns").append(li);
  }
}
async function forgetSession() {
  const ids = [...shared], owner = key;
  if (!ids.length) { el("sessionprogress").textContent = "Nothing shared from this tab since pairing."; return; }
  el("forgetsession").disabled = true;
  let done = 0;
  for (const [id, route] of ids) {
    if (key !== owner) break;
    el("sessionprogress").textContent = "Forgetting " + (done + 1) + " of " + ids.length + "…";
    try { await api(route, {id}); shared.delete(id); done++; } catch {}
  }
  el("sessionprogress").textContent = done === ids.length ? "Forgot all " + done + " items shared from this tab."
    : "Forgot " + done + " of " + ids.length + ". " + (ids.length - done) + " could not be confirmed. Retry to finish.";
  el("forgetsession").disabled = false;
  try { await historyView(); } catch {}
  el("refresh").focus();
}
async function historyView() {
  const requestedKey=key;
  const {records,prediction,muted,research,push} = await api("state",{});
  const {episodes} = await api("episodes",{});
  if (requestedKey!==key || document.hidden) return;
  pairing(research === true, push === true);
  el("history").replaceChildren();
  for (const r of [...records,...(episodes||[]).map(e=>({id:e.id,channel:"field episode",value:e.outcome,learn:e.learn,episode:true}))]) {
    const li = document.createElement("li"), btn = document.createElement("button");
    li.append(document.createTextNode(r.channel+" · "+r.value+(r.learn?" · learning":" · memory only")));
    btn.textContent="Forget"; btn.ariaLabel="Forget "+r.channel+" · "+r.value; btn.onclick=()=>forgetItem(r);
    li.append(btn); el("history").append(li);
  }
  reviewView(records,muted||[]);
  const summaries=Object.entries(prediction).map(([c,dist])=>{
    const values = Object.entries(dist);
    const best = Math.max(...values.map(x=>x[1]));
    return c+" · "+values.filter(x=>x[1]===best).map(x=>x[0]).join(" / ")+" ("+Math.round(100*best)+"%)";
  });
  el("forecast").textContent=summaries.length ? "Next observation estimate: "+summaries.join(", ") : "No learning observations retained.";
}
el("survey").onclick=()=>acquire("sound",false,true);
el("sound").onclick=()=>acquire("sound"); el("light").onclick=()=>acquire("light"); el("listen").onclick=()=>acquire("sound",true);
el("speak").onclick=spokenActivity;
el("forgetsession").onclick=forgetSession;
el("stop").onclick=()=>stop(); el("drop").onclick=()=>{review(null); rescue(el("draft"));};
document.querySelectorAll("[data-tag]").forEach(b=>b.onclick=()=>review(item("activity",b.dataset.tag)));
// Wrong, expired or reused codes are told apart from a Spark that cannot be reached (UX 1, U-20).
function pairFailure(e) {
  return e.status === 0 ? "Could not reach your machine. Check that this device is on the same network as your machine and that Pocket is running there, then try again."
    : e.status === 429 ? "Too many code attempts. Choose Show new codes on your computer or scan the pairing QR."
    : e.status === 409 && e.code === "family_full" ? "That pairing already has 6 devices. Forget one of them (on that device, or on your machine), then ask for a new code."
    : e.status === 403 || e.status === 400 ? "That code was not accepted. Codes work once and expire after 5 minutes. Check it, or get a new code from your machine or a linked device."
    : "Your machine could not pair right now (error " + e.status + "). Try again in a moment.";
}
el("pairform").onsubmit=async e=>{
  e.preventDefault();
  if (pairingNow) return;
  pairingNow=true;
  const submit = el("pairform").querySelector?.("button");
  if (submit) { submit.disabled = true; submit.textContent = "Pairing…"; }
  try {
    let reply;
    const code=el("code").value.replace(/\s+/g,"");   // codes have no spaces; typed groups may
    try { reply=await api("pair",invited&&code===invited?{code,via:"invitation"}:{code}); }
    catch (err) {
      statusText(pairFailure(err), false, "pair");
      // A transport failure does not mean the invitation was refused. Keep
      // the scanned code and its invitation-only provenance for a retry.
      if (invited && [400, 403].includes(err.status)) {
        invited=null;
        el("code").value="";
        el("spark").classList?.remove("invited");
        el("pairhelp").textContent="Scan the current pairing QR or enter the latest code from Add a device.";
        buttons();
      }
      el("code").focus?.();
      return;
    }
    key=reply.key; spark=reply.spark||null; refused=false; reach="ok"; stopProbing(); shared.clear(); el("code").value=""; el("pairform").hidden=true; el("paired").hidden=false; showPin();
    invited=null; el("spark").classList?.remove("invited");
    el("pairhelp").textContent="This tab is paired. Shared observations expire after 24 hours.";
    coded=false; window.pocketDropKept?.(); askKeep(true);   // nothing is kept until "Keep this phone paired" (O-8)
    linkText(); buttons(); el("keepno").focus?.({preventScroll:true});
    try { await historyView(); statusText("Paired.", true, "pair"); }
    catch (err) { failure(err, "Paired, but history is unavailable right now. Use Refresh history.", "pair"); }
  } finally {
    pairingNow=false;
    if (submit) { submit.disabled = false; submit.textContent = "Pair"; }
  }
};
el("save").onclick=async ()=>{
  if (!draft || sharing) return;
  const current=draft; sharing=true; buttons();
  try {
    await api("save",{...current,learn:el("learn").checked});
    if (draft===current) review(null);
    await historyView(); statusText("Shared with your Neuro agent.", true, "share");
  } catch (e) {failure(e, e.status===423 ? paused(current.channel) : e.status===0 ? "Nothing was shared; the observation is still waiting." : "Could not confirm sharing. Refresh history before retrying.", e.status===423 ? "" : "share");}
  finally {sharing=false; buttons(); rescue(draft ? el("save") : el("draft"));}
};
// Keep this phone paired? (O-3, O-8; mobile/PAIRING_KEPT.md) Asked once the pairing works. Until the answer the pairing
// lives in this tab only; "Only for now" keeps it so. A code, when given, seals the kept copy (pair-keep.mjs); it is
// never sent or logged, and it is asked again when the page opens and after AWAY hidden, the credential leaving memory.
let coded = false, hiddenAt = 0;
const AWAY = 300000, later = ms => ms < 60000 ? Math.ceil(ms / 1000) + " seconds" : Math.ceil(ms / 60000) + " minutes";
function askKeep(show) { el("keepask").hidden = !show; el("keepcode").value = ""; el("keepmsg").textContent = ""; }
el("keepyes").onclick = async () => {
  const code = el("keepcode").value, mine = key;
  if (code && code.length < 4) { el("keepmsg").textContent = "Use at least 4 characters, or leave the code empty."; return; }
  el("keepcode").value = ""; el("keepyes").disabled = el("keepno").disabled = true;
  const kept = await window.pocketKeepPair?.(key, spark, code);
  el("keepyes").disabled = el("keepno").disabled = false;
  if (key !== mine) return;
  askKeep(false); coded = !!(kept && code);
  el("pairhelp").textContent = kept ? (code ? "This device stays paired, behind your code." : "This device stays paired.") + " Shared observations expire after 24 hours. To unpair it: Forget this pairing, here or on your machine's Add a device page."
    : "This browser cannot keep the pairing, so it lasts while this tab is open. Shared observations expire after 24 hours.";
  el("refresh").focus?.();
};
el("keepno").onclick = () => { askKeep(false); coded = false; window.pocketDropKept?.(); el("refresh").focus?.(); };
// A pairing kept behind a code: Pocket asks for it before using the pairing.
window.pocketCodeAsk = () => {
  if (key) return;
  coded = true; el("pairform").hidden = true; el("codeask").hidden = false; el("codemsg").textContent = "";
  el("pairhelp").textContent = "This device’s pairing waits for your code.";
};
el("codeask").onsubmit = async e => {
  e.preventDefault();
  const code = el("codeentry").value; el("codeentry").value = "";
  const out = await window.pocketUnlockPair?.(code);
  if (out?.credential) { el("codeask").hidden = true; el("codemsg").textContent = ""; window.pocketSetPair(out.credential, out.spark, "device"); return; }
  if (!out) { coded = false; el("codeask").hidden = true; window.pocketSetPair(""); return; }
  el("codemsg").textContent = (out.wrong ? "That code does not open this pairing." : "Too many wrong codes.") + (out.wait ? " Try again in " + later(out.wait) + "." : "");
};
el("codeforget").onclick = async () => {
  await window.pocketDropKept?.(); coded = false; el("codeask").hidden = true; window.pocketSetPair("");
  el("pairhelp").textContent = "Forgotten on this device. Pair again with a new code. To end the old pairing on your machine too, Unpair it on its Add a device page.";
};
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { hiddenAt = Date.now(); return; }
  if (coded && key && hiddenAt && Date.now() - hiddenAt >= AWAY) { window.pocketSetPair(""); window.pocketCodeAsk(); }
});
el("refresh").onclick=()=>historyView().catch(e=>failure(e, "History will load when it answers."));
async function forgetPairing(family) {
  if (!confirm(family ? "Erase this pairing and every device linked with it? Each loses access and its records on your machine."
    : "Erase this pairing, its observations, and its learned counts?")) return;
  stop(); review(null);
  try {
    await api("unpair", family ? {family:true} : {});
    key=""; await window.pocketDropPair?.(); await window.pocketPushDrop?.(); dispatchEvent(new Event("nsf:forget")); location.reload();
  } catch (e) {failure(e, "Could not confirm erasure. Retry or erase the pairing on your machine.");}
}
el("unpair").onclick=()=>once("unpair", ()=>forgetPairing(false));
el("unpairall").onclick=()=>once("unpair", ()=>forgetPairing(true));
el("dismiss").onclick=()=>{statusText(""); el("main").focus?.();};
// Back online: whatever failed while offline said nothing about the Spark, so check it again instead of keeping a
// stale "Spark unreachable" until some unrelated request happens to succeed.
function backOnline() {
  if (!key) { linkText(); return; }
  reach = "checking"; linkText();
  api("state", {}).catch(() => {});  // api() records the outcome through reached() / revoked()
}
window.addEventListener("online", backOnline); window.addEventListener("offline", linkText);
function privatePause() { stop(); review(null); el("handoff").textContent=""; }
document.addEventListener("visibilitychange",()=>{if (document.hidden) privatePause();});
window.addEventListener("pagehide",privatePause);

// A changed input (devicechange). Right after a grant Pocket notes each track's device (id and group) and then the
// devices of the same kind. A change stops the capture with "Input devices changed" unless the devices of that kind
// are still exactly the ones noted, each with the same group: a track that ended, a track with no device id or another
// id or group, a device without an id, its device gone, a device of its kind added or moved to another group (the
// phone may move the sound to it), or a list that cannot be read within a second all stop it. Speech recognition does
// not say which input it uses, so any change stops it. A change while the permission request is still open does not
// cancel it: Playwright's WebKit announces the devices that a first grant shows just before the request resolves, and
// the devices are noted after the grant. While any check runs, no reading is kept.
const INPUT_KIND = {audio:"audioinput", video:"videoinput"};
function devicesNow() {
  return Promise.race([Promise.resolve().then(()=>navigator.mediaDevices.enumerateDevices()).catch(()=>null),
    new Promise(done=>setTimeout(()=>done(null),1000))]);
}
function inputOf(track) {
  const settings = typeof track.getSettings === "function" ? track.getSettings() : null;
  return settings ? {id:settings.deviceId || "", group:settings.groupId || ""} : null;
}
const sameDevices = (a, b) => a.length === b.length && a.every(x=>b.some(y=>y.id === x.id && y.group === x.group));
async function noteInputs(stream) {
  const noted = stream.getTracks().map(track=>({track, kind:INPUT_KIND[track.kind], input:inputOf(track)}));
  const listed = await devicesNow();
  for (const n of noted) n.devices = listed && listed.filter(d=>d.kind===n.kind).map(d=>({id:d.deviceId, group:d.groupId}));
  return noted;
}
async function inputChanged(run) {
  const noted = await run.inputs, listed = await devicesNow();
  if (!listed) return true;
  for (const n of noted) {
    const now = inputOf(n.track), devices = listed.filter(d=>d.kind===n.kind).map(d=>({id:d.deviceId, group:d.groupId}));
    if (n.track.readyState === "ended" || !now || !n.input || !now.id || now.id !== n.input.id || now.group !== n.input.group) return true;
    if (!n.devices || devices.some(d=>!d.id) || !devices.some(d=>d.id === now.id && d.group === now.group)) return true;
    if (!sameDevices(devices, n.devices)) return true;
  }
  return false;
}
navigator.mediaDevices?.addEventListener?.("devicechange",async()=>{
  const run=selected;
  if(!run) return;
  if(run.origin==="speak") {stop("Input devices changed"); return;}
  if(!run.stream) return;
  const check=inputChanged(run).catch(()=>true);
  run.checks=(run.checks||0)+1;
  run.checking=Promise.all([run.checking,check]);   // settles once every check so far is over
  const changed=await check;
  run.checks--;
  if(changed&&selected===run) stop("Input devices changed");
});

window.pocketBridge=api; window.pocketHistory=historyView; window.pocketSound=()=>["sound","dynamics"].includes(draft?.channel)?{[draft.channel]:[draft.value,"mic"]}:null;

// One dialog and one code per tap, however fast the taps (UX 10).
el("linkdevice").onclick=()=>once("link", async()=>{
  if(!confirm("Allow your other device to read and forget shared field episodes? Keep this code private."))return;
  try{const current=key;const reply=await api("link",{});if(document.hidden||key!==current)return;const text="Enter on your other device within five minutes: "+reply.code;el("handoff").textContent=text;
    // The code stops working after five minutes: stop showing it then (RT-B-08).
    setTimeout(()=>{if(el("handoff").textContent===text)el("handoff").textContent="";},300000);}
  catch(e){failure(e, e.code==="family_full" ? "This pairing already has 6 devices. Forget one before linking another." : "Link unavailable.");}
});


window.pocketToken=()=>key;
window.pocketSpark=()=>key?spark:null;
window.pocketReach=reached; window.pocketRefused=revoked; window.pocketLost=()=>lost;
// A credential restored from the vault is checked with the Spark before the header says "Paired" (P-02).
window.pocketSetPair=(token,pin=null,from="vault")=>{
 const where=from==="device"?"kept on this device":"kept in your vault";
 key=token; spark=key&&pin?.alg?pin:null; shared.clear(); refused=false; reach=key?"checking":""; stopProbing(); showPin();
 el("pairform").hidden=!!key;el("paired").hidden=!key;
 linkText();
 el("pairhelp").textContent=key?"Checking the pairing "+where+" with your machine…":invited?INVITED:manualPairHelp;
 if(!key){el("history").replaceChildren();el("forecast").textContent="";el("handoff").textContent="";askKeep(false);}
 pairing(false);
 buttons();
 if(!key)return Promise.resolve(false);
 return historyView().then(()=>{
   if (token !== key) return false;
   if (invited) {
     invited=null;
     el("spark").classList?.remove("invited");
     el("code").value="";
     el("pairhelp").textContent="This browser is already paired. You can return to Presence without using another code.";
   } else {
     el("pairhelp").textContent=(from==="device"?"This device stays paired.":"This tab is paired from your vault.")+" Shared observations expire after 24 hours.";
   }
   return true;
 },
   e=>{if(e.revoked)return false;el("pairhelp").textContent="Your machine did not answer, so this pairing is not confirmed yet. Use Refresh history when it is reachable.";return null;});
};
// The invitation (see INVITED): fill the code, bring the pairing card into view and wait for a tap.
function invite() {
  if (!invited || key) return;
  el("code").value = invited;
  el("pairhelp").textContent = INVITED;
  el("spark").classList?.add("invited");
  el("spark").scrollIntoView?.({block: "center"});
  el("pairform").querySelector?.("button")?.focus?.({preventScroll: true});
}
invite();
// A #pair= link opened while Pocket is already open (a hashchange): the same reader, through the shell's intercept.
window.pocketInvite = hash => {
  const code = readInvite(hash);
  if (code === undefined) return false;
  if (pairingNow || key) return true;
  invited = code; invite(); buttons();
  return true;
};
buttons();
// Should presence/pocket-boot.mjs not run (it or one of its imports failed to load), the shell never mounts and no
// page is ever chosen: once the page's scripts have run, Pocket is the long page of before PRESENCE again (shell.css
// and the one-page rules of style.css apply under shell-root only), so pairing, forgetting it and Stop sensing stay
// reachable, and the message bar says what can help (the console's words, console.js SHELL_MISSING_TEXT).
document.addEventListener?.("DOMContentLoaded", () => {
  const root = document.documentElement;
  if (!root || root.hasAttribute("data-view")) return;
  root.classList.remove("shell-root");
  statusText("This page did not load completely. Reload it.");
}, {once: true});

// The message bar (fix round 1 of ASK-B, B1): a confirmation still there when its 6 seconds ended (statusText) leaves
// once the focus and the pointer have left the bar; its real height while it shows is the page's (style.css --message-h:
// the scroll padding and the page's end), 0 while it is empty. The pointer holds it once it has moved inside the bar
// since the message came: a bar that comes up under a resting pointer, or under the finger that tapped Share or Pair
// (a touch screen keeps that place "hovered"), still leaves.
function holding() { return el("messagebar").contains?.(document.activeElement) === true || pointerIn; }
el("messagebar").addEventListener?.("pointermove", (e) => { if (e.pointerType !== "touch") pointerIn = true; });
for (const type of ["focusout", "pointerleave"]) el("messagebar").addEventListener?.(type, () => setTimeout(() => {
  if (type === "pointerleave") pointerIn = false;
  if (lingering && el("message").textContent === lingering && !holding()) back();   // the problem set aside comes back (L8)
}));
// written in the next frame: a size written inside the observation would re-lay the page out under it ("ResizeObserver
// loop completed with undelivered notifications", C4)
let messageFrame = 0;
if (typeof ResizeObserver === "function") new ResizeObserver(() => { if (!messageFrame) messageFrame = requestAnimationFrame(() => {
  messageFrame = 0;
  document.documentElement.style.setProperty("--message-h",
    el("message").textContent ? Math.ceil(el("messagebar").getBoundingClientRect().height) + 8 + "px" : "0px");
}); }).observe(el("messagebar"));
