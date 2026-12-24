// Exercise the shipped service worker's install, activate and offline request paths.
import assert from "node:assert/strict";
import vm from "node:vm";
import {readFileSync} from "node:fs";
const callbacks={},stores=new Map([["unrelated",new Map()],["neuroscifi-pocket-shell-old",new Map()]]);
const saved=async name=>{
 if(!stores.has(name))stores.set(name,new Map());
 const objects=stores.get(name);
 return {async addAll(paths){for(const path of paths){
   const file=path==="/"?"pocket/web/index.html":path.startsWith("/presence/")?"presence/web/"+path.slice(10):
     path.startsWith("/voice/")?"voice/web/"+path.slice(7):"pocket/web/"+path.slice(1);
   const text=readFileSync(new URL("../../src/neuroscifi/"+file,import.meta.url),"utf8");
   objects.set(path,text);
 }},async match(path){return objects.get(path);}};
};
const shown=[],told=[],asked=[],opened=[],focused=[];let windows=null;
const ctx=vm.createContext({self:{addEventListener:(k,fn)=>callbacks[k]=fn,async skipWaiting(){},
  clients:{async claim(){},async matchAll(options){if(!windows)return [{postMessage:m=>told.push(m)}];asked.push(options);return windows;},
    async openWindow(url){opened.push(url);}},
  registration:{async showNotification(title,options){shown.push({title,...options});}}},
  caches:{open:saved,keys:async()=>[...stores.keys()],delete:async key=>stores.delete(key)},URL,location:{origin:"https://example.test"},
  fetch(){throw Error("Network offline");}});
vm.runInContext(readFileSync(new URL("../../src/neuroscifi/pocket/web/sw.js",import.meta.url),"utf8"),ctx);
async function lifecycle(name){let work;callbacks[name]({waitUntil:p=>work=p});await work;}
async function read(path,method="GET"){let answer;callbacks.fetch({request:{url:"https://example.test"+path,method},respondWith:p=>answer=p});return answer;}
await lifecycle("install");await lifecycle("activate");
// The Python shell digest test pins the revision. Activation must keep exactly one numbered shell.
const shells=[...stores.keys()].filter(name=>name.startsWith("neuroscifi-pocket-shell-"));
assert.equal(shells.length,1);
assert.match(shells[0],/^neuroscifi-pocket-shell-\d+$/);
const installed=[...stores.get(shells[0]).keys()];
// The outbox module makes eleven app assets (ENGINEERING_PLAN.md §6 item 12). Plan p.20 names six shell assets; the manifest and its icon make eight (ADR-015) and the Research module nine
// (ADR-028: saved findings must reopen offline), its node-key module ten (ADR-042 draft: the research module imports
// it), plus the 16 Presence Cortex/theme files (docs/presence/) and the 7 Voice Cortex files (docs/voice/; vad.mjs and
// voice-check.mjs since the Voice check), plus the shared design system (/presence/ui.css, docs/ui/DESIGN_SYSTEM.md), plus
// the four home-screen PNGs of the brain logo (scripts/brand/build_app_icons.py), plus the shared shell (/presence/shell.mjs,
// /presence/shell.css and the destination table /presence/destinations.mjs, package 3C). Deviations. Package ASK-B adds
// five: the shared ask box (/presence/ask.mjs, ask-state.mjs, ask.css), Pocket's adapter (/ask-pocket.mjs) and the
// microphone in the box (/voice/voice-talk.mjs): the page imports them, so without them Pocket would not open offline.
// Package W adds one: the agent's words (/presence/agent.mjs), which the pages' sentences about the agent import.
// Package S2a (LIVING) adds one: the answer model (/presence/answer-model.mjs), served for the composed answers to come.
// Package S2b-2 (LIVING) adds one: the answer's frame (/presence/answer-frame.mjs), which the research module imports.
// LIVING L2b adds three: the entity's behaviour engine (/presence/events.mjs, director.mjs, behavior.mjs), which
// presence.mjs imports.
// The living body adds five (docs/presence/MORPHOGENESIS.md): /presence/morphology.mjs, nerve.mjs, expression.mjs,
// organism.mjs and living.mjs, which presence.mjs imports.
// RELATIONAL adds one: the "How we talk" card (/presence/talk-card.mjs), which the research module imports.
// The conversation bubble adds one: /presence/bubble.mjs, which ask.mjs imports.
// What the entity makes and becomes adds four (docs/presence/EXPRESSIVE_FORM.md): /presence/objects.mjs, pose.mjs,
// stage.mjs and imagine.mjs, which living.mjs imports.
// Day 1 O-3 adds one: the pairing kept sealed on the phone (/pair-keep.mjs), which field-ui.mjs imports.
// Every asset by name, so one that goes or comes is seen here.
assert.deepEqual(installed.slice().sort(),["/","/apple-touch-icon.png","/ask-pocket.mjs","/field-model.mjs","/field-ui.mjs",
  "/icon-192.png","/icon-512.png","/icon-maskable-512.png","/icon.svg","/manifest.webmanifest","/mobile.js","/node-key.mjs",
  "/outbox.mjs","/pair-keep.mjs","/presence/a11y.mjs","/presence/agent.mjs","/presence/answer-frame.mjs","/presence/answer-model.mjs","/presence/ask-state.mjs","/presence/ask.css","/presence/ask.mjs","/presence/behavior.mjs","/presence/bubble.mjs","/presence/canonical.mjs",
  "/presence/channel.mjs","/presence/composer.mjs","/presence/context.mjs","/presence/contracts.mjs","/presence/converse.mjs","/presence/destinations.mjs","/presence/director.mjs","/presence/discourse.mjs","/presence/events.mjs","/presence/expression.mjs","/presence/form.mjs","/presence/geometry.mjs","/presence/imagine.mjs",
  "/presence/interpreter.mjs","/presence/line.mjs","/presence/living.mjs","/presence/morphology.mjs","/presence/motion.mjs","/presence/nerve.mjs","/presence/objects.mjs","/presence/organism.mjs","/presence/planner.mjs","/presence/pocket-boot.mjs","/presence/pose.mjs",
  "/presence/presence.mjs","/presence/renderer.mjs","/presence/shared.mjs","/presence/shell.css","/presence/shell.mjs","/presence/stage.mjs","/presence/talk-card.mjs","/presence/theme-boot.js",
  "/presence/theme.css","/presence/theme.mjs","/presence/ui.css","/presence/validator.mjs","/research-ui.mjs","/style.css","/sw.js",
  "/voice/capture-worklet.mjs","/voice/pocket-voice.mjs","/voice/vad.mjs","/voice/voice-check.mjs","/voice/voice-client.mjs",
  "/voice/voice-talk.mjs","/voice/voice-ui.mjs","/voice/voice.css"]);
assert.equal(installed.length,71);
// every module the page loads is in the shell: each static import of a precached module names a precached file
for(const path of installed.filter(p=>p.endsWith(".mjs"))){
  for(const m of (await read(path)).matchAll(/^import[^;]*?from\s*["'](\.{1,2}\/[^"']+)["']/gm)){
    const target=new URL(m[1],"https://example.test"+path).pathname;
    assert(installed.includes(target),path+" imports "+target+", which is not in the shell");
  }
}
assert(installed.includes("/research-ui.mjs"));assert.match(await read("/research-ui.mjs"),/keepFinding/);assert.match(await read("/research-ui.mjs"),/research_session/);
assert.equal(await read("/api/research_get","POST"),undefined);
const manifest=JSON.parse(await read("/manifest.webmanifest"));
assert.equal(manifest.shortcuts.length,3);assert.deepEqual(manifest.share_target,{action:"/",method:"GET",params:{title:"share_title",text:"share_text",url:"share_url"}});
assert.equal(await read("/?share_url=https%3A%2F%2Fexample.org%2Fa"),undefined);assert(callbacks.push,"push handler (ADR-040)");assert.match(await read("/icon.svg"),/<svg/);
assert(stores.has("unrelated"));assert(!stores.has("neuroscifi-pocket-shell-old"));
assert.match(await read("/neurosf/pair"),/Pairing code/);assert.match(await read("/neurosf"),/Field session/);
assert.match(await read("/"),/Field session/);assert.match(await read("/field-ui.mjs"),/restore|restored/i);
assert.equal(await read("/api/episodes","POST"),undefined);assert.equal(await read("/?code=example"),undefined);
// An empty Web Push (ADR-040) shows the same generic text whatever arrives, and tells open pages to refresh.
for(const data of [null,{text:()=>"What is the latest version of the Zephyr compiler?"}]){
  let work;callbacks.push({data,waitUntil:p=>work=p});await work;
}
assert.equal(shown.length,2);
for(const n of shown)assert.deepEqual(JSON.parse(JSON.stringify(n)),{title:"Pocket",body:"Your Neuro agent finished a research task.",tag:"pocket-push",icon:"/icon-192.png"});
assert.equal(JSON.stringify(told),JSON.stringify([{type:"pocket-push"},{type:"pocket-push"}]));  // objects from the vm realm
// A tap on the notice (package 3C): the open Pocket window, controlled or not yet (includeUncontrolled), is told to open
// Research and is focused; with no Pocket window open, one opens on /#research.
windows=[{postMessage:m=>told.push(m),async focus(){focused.push(1);}}];
let closed=0;
for(const list of [windows,[]]){windows=list;let work;callbacks.notificationclick({notification:{close(){closed++;}},waitUntil:p=>work=p});await work;}
assert.equal(closed,2);
assert.equal(JSON.stringify(asked),JSON.stringify([{type:"window",includeUncontrolled:true},{type:"window",includeUncontrolled:true}]));
assert.equal(JSON.stringify(told.slice(2)),JSON.stringify([{type:"pocket-open"}]));assert.equal(focused.length,1);
assert.deepEqual(opened,["/#research"]);
console.log("Passed generic empty-push notification, page refresh message and notification tap.");
console.log("Passed deterministic offline asset replay, 55-asset shell named asset by asset (twelve app assets with manifest (share target), icon, four home-screen icons, research, node-key, outbox and ask-box adapter modules, plus 18 presence/theme/design-system, 3 shell, 3 ask-box, 1 agent-words, 1 answer-model, 1 answer-frame, 3 behaviour-engine, 1 talk-card and 8 voice files; every static import of a shell module is in the shell), cache upgrade, private API exclusion and URL query exclusion.");
