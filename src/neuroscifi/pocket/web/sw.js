const CACHE="neuroscifi-pocket-shell-89";
const shell=["/","/style.css","/mobile.js","/field-ui.mjs","/field-model.mjs","/research-ui.mjs","/node-key.mjs","/outbox.mjs","/ask-pocket.mjs","/pair-keep.mjs","/sw.js","/manifest.webmanifest","/icon.svg","/apple-touch-icon.png","/icon-192.png","/icon-512.png","/icon-maskable-512.png",
 "/presence/ui.css","/presence/theme-boot.js","/presence/theme.css","/presence/theme.mjs","/presence/contracts.mjs","/presence/geometry.mjs","/presence/canonical.mjs","/presence/composer.mjs","/presence/validator.mjs","/presence/interpreter.mjs","/presence/planner.mjs","/presence/motion.mjs","/presence/renderer.mjs","/presence/a11y.mjs","/presence/channel.mjs","/presence/presence.mjs","/presence/pocket-boot.mjs","/presence/line.mjs","/presence/destinations.mjs","/presence/shell.mjs","/presence/shell.css","/presence/ask.mjs","/presence/ask-state.mjs","/presence/ask.css","/presence/agent.mjs","/presence/answer-model.mjs","/presence/answer-frame.mjs","/presence/bubble.mjs","/presence/talk-card.mjs","/presence/events.mjs","/presence/director.mjs","/presence/behavior.mjs","/presence/morphology.mjs","/presence/nerve.mjs","/presence/expression.mjs","/presence/organism.mjs","/presence/imagine.mjs","/presence/objects.mjs","/presence/pose.mjs","/presence/stage.mjs","/presence/living.mjs","/presence/discourse.mjs","/presence/context.mjs","/presence/form.mjs","/presence/converse.mjs","/presence/shared.mjs",
 "/voice/voice.css","/voice/voice-talk.mjs","/voice/voice-ui.mjs","/voice/voice-client.mjs","/voice/capture-worklet.mjs","/voice/pocket-voice.mjs",
 "/voice/vad.mjs","/voice/voice-check.mjs"];
self.addEventListener("install",e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(shell)).then(()=>self.skipWaiting())));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith("neuroscifi-pocket-shell-")&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{
 const u=new URL(e.request.url);
 const asset=u.pathname==="/neurosf"||u.pathname==="/neurosf/pair"?"/":u.pathname;
 if(e.request.method==="GET"&&u.origin===location.origin&&shell.includes(asset)&&!u.search){
   e.respondWith(caches.open(CACHE).then(async c=>(await c.match(asset))||fetch(e.request)));
 }
});
// Research notifications come from the open page (research-ui.mjs) or, for a device that opted in, from an empty Web
// Push (ADR-040). The push carries no data, and this worker never reads the pairing credential (DD-2; the page alone unseals it, pair-keep.mjs), so
// it cannot ask the Spark what finished: the text is always the same and Pocket loads the details when opened. Open
// pages are told so they refresh. A tap brings Pocket forward at Research: an open Pocket window, whether this worker
// controls it or not (so an uncontrolled tab never gets a second window), is told to open Research itself (no reload,
// so a pairing kept only in the tab survives) and brought forward; with none open, a new one opens at /#research.
const PUSHED="Your Neuro agent finished a research task";
self.addEventListener("push",e=>e.waitUntil(self.clients.matchAll({type:"window",includeUncontrolled:true}).then(list=>{
 for(const c of list)c.postMessage({type:"pocket-push"});
 return self.registration.showNotification("Pocket",{body:PUSHED+".",tag:"pocket-push",icon:"/icon-192.png"});
})));
self.addEventListener("notificationclick",e=>{e.notification.close();
 e.waitUntil(self.clients.matchAll({type:"window",includeUncontrolled:true}).then(list=>{
  if(!list.length)return self.clients.openWindow("/#research");
  list[0].postMessage({type:"pocket-open"});
  return list[0].focus();
 }));});
