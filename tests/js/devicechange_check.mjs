// Pocket's sensing (src/neuroscifi/pocket/web/mobile.js) when the browser fires `devicechange`. Right after a grant
// Pocket notes each track's device (id and group) and the devices of the same kind. A change stops the capture with
// "Input devices changed" unless the devices of that kind are exactly the ones noted, each in the same group
// (Playwright's WebKit announces the devices a first grant shows: the same set). It stops when a track ended, has no
// device id, another id or another group, getSettings is missing, a listed device has no id, its device is gone, a
// device of its kind was added, removed or moved to another group, or the list cannot be read or does not answer
// within a second. Speech recognition stops on any change; a change while permission is being asked does not cancel
// the request. No reading becomes a draft while any check runs, however the checks overlap. Shipped code, synthetic
// media, no hardware; same harness as sensor_check.mjs.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {randomUUID} from "node:crypto";
import vm from "node:vm";
const ui=readFileSync(new URL("../../src/neuroscifi/pocket/web/mobile.js",import.meta.url),"utf8");
const markup=readFileSync(new URL("../../src/neuroscifi/pocket/web/index.html",import.meta.url),"utf8");
const nodes=new Map(), listeners={}, media={}, tracks=[], timeouts=new Map(), intervals=new Map();
let devices=[], pendingGrant=null, grants=0, seq=0, now=0, nextPlay=null, level=.02;
const lists=[];   // the next device-list reads: each answers when the check says so (or never), or fails
const made=[];    // the elements mobile.js made: the light reader's <video> among them
function element(){
  return {focus(){},textContent:"",disabled:false,checked:false,hidden:false,dataset:{},kids:[],append(...c){this.kids.push(...c);},replaceChildren(){this.kids=[];},remove(){this.removed=true;},setAttribute(k,v){this[k]=v;},
    getContext(){return {drawImage(){},getImageData(){return {data:[45,45,45,255]};}};},
    play(){if(!nextPlay)return Promise.resolve();const p=nextPlay;nextPlay=null;return p;},pause(){}};
}
for(const m of markup.matchAll(/\bid="([^"]+)"/g)) nodes.set(m[1],element());
const document={hidden:false,getElementById(id){assert(nodes.has(id),id);return nodes.get(id);},
  createElement:tag=>{const e=element();e.tag=tag;made.push(e);return e;},body:{append(...c){for(const e of c)e.attached=true;}},createTextNode:s=>s,querySelectorAll:()=>[],addEventListener:(e,f)=>listeners[e]=f};
// A track bound to one device, as a browser gives it: its id and group are in getSettings().
function stream(deviceId,kind="audio",groupId="g-"+deviceId){
  const track={kind,readyState:"live",stopped:false,deviceId,groupId,stop(){this.stopped=true;this.readyState="ended";},
    getSettings(){return {deviceId:this.deviceId,groupId:this.groupId};}};
  tracks.push(track);
  return {getTracks:()=>[track]};
}
class AudioContext {
  createAnalyser(){return {getFloatTimeDomainData:b=>b.fill(level)};}
  createMediaStreamSource(){return {connect(){}};}
  async resume(){} async close(){}
}
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};};
const mediaDevices={
  addEventListener:(e,f)=>media[e]=f,
  enumerateDevices:()=>lists.length?lists.shift():Promise.resolve(devices.map(d=>({...d}))),
  getUserMedia:async(c)=>{grants++;return pendingGrant?await pendingGrant:stream("mic-A",c.video?"video":"audio");},
};
// a capture says when it starts and stops (`nsf:capture`, the shell's attention chip, package 3C)
const captures=[];class CustomEvent{constructor(type,init){this.type=type;this.detail=init?.detail;}}
const window={isSecureContext:true,addEventListener:(e,f)=>listeners[e]=f,dispatchEvent:e=>captures.push([e.type,{...e.detail}])};
const ctx=vm.createContext({document,window,CustomEvent,AudioContext,Float32Array,crypto:{randomUUID},performance:{now:()=>now},
  navigator:{mediaDevices},
  setInterval:f=>(intervals.set(++seq,f),seq),clearInterval:id=>intervals.delete(id),
  setTimeout:(f,ms)=>(timeouts.set(++seq,{f,ms}),seq),clearTimeout:id=>timeouts.delete(id),
  fetch:async()=>({ok:true,json:async()=>({records:[],prediction:{}})})});
vm.runInContext(ui,ctx);
const n=id=>nodes.get(id);
const settle=async()=>{for(let i=0;i<30;i++)await new Promise(r=>setImmediate(r));};
const change=async()=>{media.devicechange();await settle();};
const tick=async ms=>{for(let i=0;i<ms;i+=100){now+=100;for(const f of [...intervals.values()])await f();}};
const fireTimeouts=ms=>{for(const [id,t] of [...timeouts])if(t.ms===ms){timeouts.delete(id);t.f();}};
const mic=(deviceId,label="",kind="audioinput",groupId=deviceId&&"g-"+deviceId)=>({kind,deviceId,groupId,label});
const FOUR=[mic("mic-A","Mock audio device 1"),mic("mic-B","Mock audio device 2"),mic("mic-C","Mock audio device 3"),mic("mic-D","Mock audio device 4")];
const LISTENING="Listening · up to five minutes", CHANGED="Input devices changed";
async function listen(){await n("listen").onclick();await settle();assert.equal(n("status").textContent,LISTENING);return tracks.at(-1);}
function stopped(track,why){assert.equal(n("status").textContent,CHANGED,why);assert.equal(track.stopped,true,why);assert.equal(n("stop").disabled,true);}
function going(track,why){assert.equal(n("status").textContent,LISTENING,why);assert.equal(track.stopped,false,why);}
assert.equal(typeof media.devicechange,"function","mobile.js listens for devicechange");

// WebKit's first grant, as measured in Playwright WebKit: the list read right after the grant already holds the four
// named microphones, and the devicechange that announces them brings the same set. Sensing goes on, same track.
devices=FOUR;
let track=await listen();
await change();
going(track,"the devices shown by the first grant (same set) do not stop sensing");
assert.equal(grants,1,"no new capture was asked for");
// A microphone added (a headset connecting; the phone may move the sound to it): stop.
devices=[...FOUR,mic("mic-E","USB headset")];
await change();
stopped(track,"a device of the same kind added stops sensing");

// Devices noted without their ids (one unnamed microphone), then two named ones: stop, as before. Playwright's WebKit
// lists the named devices by the time of the grant, so no measured browser needs this to go on.
devices=[mic("")];
track=await listen();
devices=[mic("mic-A","Built-in"),mic("mic-B","AirPods")];
await change();
stopped(track,"devices noted without ids, then two named ones, stop sensing");
// A listed device without an id stops sensing too, even when the track's own device is listed and the list is the
// same as at the grant.
devices=[...FOUR,mic("")];track=await listen();
await change();
stopped(track,"a listed device without an id stops sensing");
// The same ids, but the "default" entry now belongs to another device (Chrome's default moved): stop.
devices=[mic("default","Default","audioinput","g-1"),mic("mic-B","Headset","audioinput","g-2")];
pendingGrant=Promise.resolve(stream("default","audio","g-1"));track=await listen();pendingGrant=null;
devices=[mic("default","Default","audioinput","g-2"),mic("mic-B","Headset","audioinput","g-2")];await change();
stopped(track,"the default entry moved to another device stops sensing");
devices=[mic("default","Default","audioinput","g-1"),mic("mic-B","Headset","audioinput","g-2")];
pendingGrant=Promise.resolve(stream("default","audio","g-1"));track=await listen();pendingGrant=null;
track.groupId="g-2";await change();
stopped(track,"the track moved to another group stops sensing");

// A device of another kind added (speakers): the microphones are the same set, sensing goes on.
devices=[...FOUR,mic("default","Speakers","audiooutput")];
track=await listen();
devices=[...FOUR,mic("default","Speakers","audiooutput"),mic("out-2","Headphones","audiooutput")];
await change();
going(track,"an output device added does not stop sensing");
// The track now reports another device (the platform moved it): stop.
track.deviceId="mic-B";
await change();
stopped(track,"a track switched to another listed device stops sensing");

// A headset added, and the track moved to it, while the list is read right after the grant: the track's device was
// noted before that read, so the next change stops sensing.
devices=FOUR;
const noting=deferred();lists.push(noting.promise);
const asked=n("listen").onclick();await settle();
track=tracks.at(-1);
track.deviceId="mic-E";track.groupId="g-mic-E";
noting.resolve([...FOUR,mic("mic-E","USB headset")]);await asked;await settle();
devices=[...FOUR,mic("mic-E","USB headset")];
await change();
stopped(track,"a device added and taken during the note after the grant stops sensing");

// The device in use removed; another device removed; the track ended; no id; no getSettings.
devices=FOUR;track=await listen();
devices=FOUR.filter(d=>d.deviceId!=="mic-A");await change();
stopped(track,"the device in use removed stops sensing");
devices=FOUR;track=await listen();
devices=FOUR.filter(d=>d.deviceId!=="mic-D");await change();
stopped(track,"another microphone removed stops sensing (not the same set)");
devices=FOUR;track=await listen();
track.readyState="ended";await change();
stopped(track,"an ended track stops sensing");
pendingGrant=Promise.resolve(stream(""));devices=FOUR;track=await listen();pendingGrant=null;
await change();
stopped(track,"a live track without a device id stops sensing");
pendingGrant=Promise.resolve(stream(""));devices=[mic("")];track=await listen();pendingGrant=null;
await change();
stopped(track,"a live track without a device id stops sensing, even when the list shows no ids either");
devices=FOUR;track=await listen();
track.getSettings=undefined;await change();
stopped(track,"a track without getSettings stops sensing");

// The list cannot be read, or does not answer: stop. A list that never answers is given up after one second.
devices=FOUR;track=await listen();
const refused=Promise.reject(Error("not allowed"));refused.catch(()=>{});lists.push(refused);
await change();
stopped(track,"an unreadable device list stops sensing");
devices=FOUR;track=await listen();
lists.push(new Promise(()=>{}));
await change();
assert.equal(n("status").textContent,LISTENING,"still checking");
fireTimeouts(1000);await settle();
stopped(track,"a device list that does not answer within a second stops sensing");

// While a check runs, no reading becomes a draft; the verdict "same set" lets sensing go on.
n("drop").onclick();
devices=FOUR;track=await listen();
let answer=deferred();lists.push(answer.promise);
media.devicechange();await settle();
await tick(3000);
assert.equal(n("draft").textContent,"No observation waiting.","no reading is kept while a device change is checked");
answer.resolve(FOUR.map(d=>({...d})));await settle();
going(track,"same set: sensing goes on");
await tick(1700);
assert.match(n("draft").textContent,/^sound · /,"readings come again after the check");
n("stop").onclick();n("drop").onclick();

// Two changes in quick succession; the second check finishes first (same set) while the first still reads the list:
// no reading is kept until both are over; then the first finds a microphone added and stops sensing, with no draft.
devices=FOUR;track=await listen();
const slow=deferred(), fast=deferred();lists.push(slow.promise,fast.promise);
media.devicechange();media.devicechange();await settle();
fast.resolve(FOUR.map(d=>({...d})));await settle();
await tick(3000);
assert.equal(n("draft").textContent,"No observation waiting.","no reading is kept while an earlier check still runs");
going(track,"still checking");
slow.resolve([...FOUR,mic("mic-E","USB headset")]);await settle();
stopped(track,"the earlier check finds a microphone added");
assert.equal(n("draft").textContent,"No observation waiting.");

// The 8-second sound pattern: what was heard before a check is dropped with it, and the eight seconds start again
// after the check (a loud start, then a quiet room: the pattern is "steady", from the quiet part only).
devices=FOUR;level=.5;
await n("survey").onclick();await settle();
assert.equal(n("status").textContent,"Microphone active · 8-second sound pattern");
track=tracks.at(-1);
await tick(3000);
answer=deferred();lists.push(answer.promise);
media.devicechange();await settle();
await tick(2000);
level=.02;
answer.resolve(FOUR.map(d=>({...d})));await settle();
await tick(7000);
assert.equal(n("draft").textContent,"No observation waiting.","the eight seconds start again after the check");
await tick(1200);
assert.equal(n("draft").textContent,"dynamics · steady","only what was heard after the check counts");
assert.equal(track.stopped,true);
n("drop").onclick();

// Stopped, then a new capture, while the old check still reads the list: the old verdict does not stop the new one.
devices=FOUR;track=await listen();
answer=deferred();lists.push(answer.promise);
media.devicechange();await settle();
n("stop").onclick();
const second=await listen();
answer.resolve(FOUR.filter(d=>d.deviceId!=="mic-A"));await settle();
going(second,"a check of an earlier capture does not stop the next one");
n("stop").onclick();

// The light: a frame is read only once every check is over. The camera starts while one check runs; a second
// starts before the first ends; the first ends (same set): still no frame; the second finds the camera gone.
devices=[mic("mic-A","Camera 1","videoinput")];
let play=deferred();nextPlay=play.promise;
let light=n("light").onclick();await settle();
const cam1=deferred(), cam2=deferred();lists.push(cam1.promise);
media.devicechange();await settle();
play.resolve();await settle();
lists.push(cam2.promise);media.devicechange();await settle();
cam1.resolve([mic("mic-A","Camera 1","videoinput")]);await settle();
assert.equal(n("draft").textContent,"No observation waiting.","no frame is read while a later check still runs");
cam2.resolve([]);await light;await settle();
assert.equal(n("status").textContent,CHANGED);assert.equal(n("draft").textContent,"No observation waiting.");
// One check, the same camera: the frame is read after it.
play=deferred();nextPlay=play.promise;
light=n("light").onclick();await settle();
answer=deferred();lists.push(answer.promise);
media.devicechange();await settle();
play.resolve();await settle();
assert.equal(n("draft").textContent,"No observation waiting.","no frame is read while a device change is checked");
answer.resolve([mic("mic-A","Camera 1","videoinput")]);await light;await settle();
assert.match(n("draft").textContent,/^light · /,"the frame is read once the check is over");
n("drop").onclick();
// A changed camera means no draft.
play=deferred();nextPlay=play.promise;
light=n("light").onclick();await settle();
assert.equal(n("status").textContent,"Camera active · measuring light");
answer=deferred();lists.push(answer.promise);
media.devicechange();await settle();
play.resolve();await settle();
assert.equal(n("draft").textContent,"No observation waiting.","no frame is read while a device change is checked");
answer.resolve([]);await light;await settle();
assert.equal(n("status").textContent,CHANGED);assert.equal(n("draft").textContent,"No observation waiting.");

// Every light reader left the document with its capture, also those stopped by a device change, and the chip went
// out for each: the camera's last two events are its "on" and "off".
const videos=made.filter(e=>e.tag==="video");
assert.equal(videos.length,3);assert(videos.every(v=>v.attached&&v.removed),"each reader was in the document, then removed");
assert.deepEqual(captures.slice(-2).map(([,d])=>[d.source,d.kind,d.on]),[["sensing","camera",true],["sensing","camera",false]]);

// Still waiting for permission: the request is not cancelled (WebKit announces a first grant's devices just before
// the request resolves); the devices are noted after the grant, and a later change is judged against them.
let grant;pendingGrant=new Promise(r=>grant=r);
devices=[mic("")];
const asking=n("listen").onclick();
devices=FOUR;
await change();
assert.equal(n("status").textContent,"Requesting microphone","a change while asking for permission does not cancel the request");
grant(stream("mic-A"));await asking;pendingGrant=null;await settle();
track=tracks.at(-1);
going(track,"the grant starts sensing");
await change();
going(track,"same set after the grant");
devices=FOUR.filter(d=>d.deviceId!=="mic-A");await change();
stopped(track,"a device removed after the grant stops sensing");

// Speech recognition does not say which input it uses: any change stops it, as before.
class Recognizer {
  static available(){return new Promise(()=>{});}   // still checking local support
}
Object.defineProperty(Recognizer.prototype,"processLocally",{get(){return true;},set(){}});
window.SpeechRecognition=Recognizer;
n("speak").onclick();
assert.equal(n("status").textContent,"Checking local speech support");
await change();
assert.equal(n("status").textContent,CHANGED,"speech input stops on any device change");
assert.equal(n("stop").disabled,true);
// Every capture said "on" once and then "off" once, with the same source and kind, whatever ended it: Stop, a
// reading, an ended or changed device, a list that could not be read or did not answer, speech on any change.
assert(captures.length>=40,captures.length);
for(let i=0;i<captures.length;i+=2){
  assert.equal(captures[i][1].on,true,"capture "+i+" starts");
  assert.deepEqual(captures[i+1]?.[1],{...captures[i][1],on:false},"capture "+i+" ends once, as it started");
}
console.log("Passed devicechange: the same set (WebKit's first grant) keeps sensing; added, removed, unnamed, switched or regrouped devices, an ended track, no id, no getSettings and an unreadable or silent list stop it; no reading while any check runs (overlapping checks, sound pattern, light); an old check spares a new capture; permission requests are not cancelled; speech stops on any change.");
