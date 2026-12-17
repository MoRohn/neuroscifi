// The compact microphone control for the ask box's voice slot (package 5C; docs/ui/PRESENCE_ARCHITECTURE.md §7.1,
// §7.3; docs/ui/RESPONSIVE_SPEC.md §3.5, §6.7-§6.9, §7.2, §7.3): the owner's "microphone icon for switching to/from
// voice mode" (2026-12-04). It is always in the ask box (the ask box never swaps it for Send); a tap while voice mode is
// off switches to it by the rule below, a tap while the microphone is live switches from it. One 44 px button that
// shows the voice panel's own
// microphone and drives it: it holds no microphone, lease, session or stream of its own. It follows this page's panel
// (voice-ui.mjs watchPanel; the console mounts the panel on the first visit to #voice) and reads the panel's client
// (voice-client.mjs) again on each of the client's "state" events, so the panel, the compact control and a second
// compact control on the same page always show the same capture.
//
//   const talk = mountTalk(parent, { app, onOpenVoice, onLive, onDictate, onHeard, onSpoken });
//   parent        an element: the control's node is appended to it (a page may then move talk.node into
//                 mountAsk's slots.voice)
//   app           'console' (the default) or 'pocket': which of today's sentences says the page is not secure
//   onOpenVoice() the page's "Talk": go to the voice page (#voice)
//   onLive(live)  called once at mount with the current value, then on each change: true when the panel's capture
//                 becomes live, false when a live capture ends (the page calls ask.setCapture(live)). A start that
//                 never went live calls nothing.
//   onDictate()   Pocket only (owner decision ASK-ANSWERS: Dictate folds into the microphone icon): a tap while the page
//                 has set dictation on; the page dictates into the field on the device, or stops (a second tap)
//   onHeard(detail)  the panel's client heard the person: detail = voice-client.mjs "heard" {utterance, text,
//                 settled, final} (provisional words, then the final text; text "" with final true withdraws an
//                 utterance's words). For the bubble under the entity (package C calls its heard()).
//   onSpoken(detail) a sentence of the spoken reply started playing: detail = voice-client.mjs "spoken" {turn, n,
//                 text, at, duration, task, utterance} (for the bubble's spoken(); task binds the turn to its research task).
//                 Both follow whichever panel client is mounted, like onLive. The words go only to these callbacks of
//                 the page that mounted the control: the page-wide "nsf:voice" event carries no text, and nothing here
//                 keeps them.
//   -> { node, button, state, live, setDisabled(on), setDictation({ on, live, starting }), dispose() }
//   setDisabled(on)  the composer's busy state: while on, the button is aria-disabled="true" and ignores taps (it is
//                 not made disabled, so it keeps focus); never while a capture is live (it can always be stopped)
//   setDictation({ on, live })  Pocket, where the paired Spark offers no voice and the phone dictates on the device:
//                 on, a tap calls onDictate and never opens the voice page; the control is named "Dictate", and while
//                 live (the page listens) shows the live state, named "Microphone on"; while starting (the page checks
//                 the device before it listens) the dashed ring of "asking", named "Starting dictation", and a tap then
//                 calls onDictate too, which cancels the start (fix round 1 of ASK-B, C2). A live capture of the panel
//                 wins: it is shown and stopped as below. Off (the default), nothing here changes.
//   mountTalk throws what onLive throws at mount, and then leaves nothing mounted
//
// What a tap does, by state (each state read from the client, never guessed). Owner decision O31, answered by the
// owner's words of 2026-12-04 (ASK-SIMPLE in OWNER_DECISIONS.md): the microphone starts in place only where the reply
// will be heard.
//   off          start in place only when ALL hold: consent given in this page and this session (the consent dialog's
//                "Allow microphone", or a capture already started here from the panel), a session open, speech
//                recognition up, mode "voice_text", speech output up and not muted, the guided voice check not
//                capturing. Then the panel's own start path (voice-ui.mjs startMic: consent check, lease,
//                getUserMedia, the busy and hand-off notices). Otherwise the voice page opens, as Talk does; the
//                microphone is never opened by this control on first use. A start that leaves no live capture opens
//                the voice page too, where the panel says why.
//   asking       (a start in flight: the lease, the browser's prompt) the voice page opens; nothing starts.
//   live         stop: the panel's own stop path (client.micOff: tracks stopped, lease released, "nsf:capture" off,
//                "nsf:voice" as today). Taps while that stop is in flight do nothing.
//   speaking     as off (a capture started while it speaks lets the voice interrupt it, as today).
//   unavailable  (not a secure page, the browser blocked the microphone, speech recognition down, text-only mode) the
//                voice page opens; the reason is the button's description, in today's own words. It wins over asking.
// No live region: the shell's attention chip announces "Microphone on" / "Microphone off" (#shellLive), and the
// control's name says its state when it has focus. DOM through createElement/textContent only (strict CSP).
import { ASR_DOWN, NOT_SET_UP } from "./voice-client.mjs";
import { MODE_TEXT, watchPanel } from "./voice-ui.mjs";

export const TALK_TEXT = Object.freeze({
  talk: "Talk",                                   // the composer's Talk (presence/web/ask-state.mjs TEXT.both.talk)
  live: "Microphone on",                          // the shell's chip (shell.mjs CAPTURE_ON), the panel's indicator
  speaking: "reply playing",                      // new (5C): a spoken reply plays (the product's name is not needed)
  asking: "Waiting for microphone permission",    // new (5C): a start in flight (the panel has no words for it)
  dictate: "Dictate",                             // the icon's name while it dictates on Pocket (ASK-ANSWERS)
  dictateStarting: "Starting dictation",          // new (fix round 1 of ASK-B, C2): the start in flight, a tap cancels it
  reason: Object.freeze({
    insecure: Object.freeze({
      console: "microphone needs a secure context (HTTPS)",                                           // voice-client.mjs
      pocket: "This page is not on HTTPS, so the browser does not allow the microphone. Typing works.", // pocket-voice.mjs
    }),
    blocked: "The browser blocked the microphone.",                                                   // voice-ui.mjs
    asrDown: ASR_DOWN,                                                                                // voice-client.mjs
    notSetUp: NOT_SET_UP,                                                                             // voice-client.mjs (I5)
    textOnly: MODE_TEXT.text_only[1],                                                                 // voice-ui.mjs
  }),
});

const SVG = "http://www.w3.org/2000/svg";
// The two states the owner's microphone icon switches between are told apart by shape, not by colour alone (ASK-A D4):
// off is the microphone, live adds a sound mark either side (and the filled disc of voice.css); unavailable is crossed.
const GLYPH = {
  mic: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3",
  live: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3M2 8v5M22 8v5",
  off: "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3M4 4l16 16",
};
let made = 0;

// What the control shows, from the panel's client (null while no panel is mounted) and whether the page is secure.
// -> { state: 'off' | 'asking' | 'live' | 'speaking' | 'unavailable', reason: key of TALK_TEXT.reason | null,
//      speaking, canStart }
export function talkState(client, { secure = true } = {}) {
  const s = client ? client.snapshot() : null;
  const speaking = Boolean(s && s.speaking && !s.outputMuted);
  const reason = !secure ? "insecure"
    : !s ? null
    : s.blocked ? "blocked"
    : s.voiceIn === false ? (s.notSetUp ? "notSetUp" : "asrDown")
    : s.session && s.mode === "text_only" ? "textOnly"
    : null;
  // O31 (default b): in place only where the reply will be spoken and heard
  const canStart = Boolean(s && secure && !reason && s.consentedHere && s.consented && s.session && s.voiceIn === true
    && s.mode === "voice_text" && s.voiceOut === true && !s.outputMuted && !s.checking
    && !s.micOn && !s.starting);
  const state = s && s.live ? "live"
    : reason ? "unavailable"
    : s && s.starting ? "asking"
    : speaking ? "speaking"
    : "off";
  return { state, reason, speaking, canStart };
}

export function mountTalk(parent, { app = "console", onOpenVoice, onLive, onDictate, onHeard, onSpoken } = {}) {
  const doc = parent.ownerDocument;
  const win = doc.defaultView || globalThis.window || globalThis;
  const nav = win.navigator || globalThis.navigator;
  // read once, requests nothing: no getUserMedia, no permission query, no device list
  const secure = win.isSecureContext !== false && Boolean(nav && nav.mediaDevices);
  const words = app === "pocket" ? "pocket" : "console";
  const n = (made += 1);
  const el = (tag, attrs = {}) => {
    const node = doc.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    return node;
  };
  const node = el("span", { class: "nsfv-talk-wrap" });
  const button = el("button", { type: "button", class: "nsfv-talk", "data-state": "off" });
  const disc = el("span", { class: "nsfv-talk-disc", "aria-hidden": "true" });
  const svg = doc.createElementNS(SVG, "svg");
  for (const [k, v] of [["viewBox", "0 0 24 24"], ["aria-hidden", "true"], ["focusable", "false"], ["class", "nsfv-talk-glyph"]]) svg.setAttribute(k, v);
  const path = doc.createElementNS(SVG, "path");
  path.setAttribute("d", GLYPH.mic);
  svg.append(path);
  disc.append(svg);
  const name = el("span", { class: "nsfv-vh" });
  button.append(disc, name);
  const whyId = `nsfv-talk-${n}-why`;
  const why = el("span", { id: whyId, hidden: "" });   // the description only: hidden, read through aria-describedby
  node.append(button, why);

  let panel = null, client = null, disposed = false, stopping = false, held = false;
  let shown = talkState(null, { secure }), live = null;
  let dictation = { on: false, live: false, starting: false };

  function render() {
    if (disposed) return;
    shown = talkState(client, { secure });
    const panelLive = shown.state === "live";
    const dictating = dictation.on && !panelLive;
    if (dictating) shown = { state: dictation.live ? "live" : dictation.starting ? "asking" : "off", reason: null, speaking: false, canStart: false };
    button.setAttribute("data-state", shown.state);
    // busy: aria-disabled, not disabled, so a focused button keeps its focus; a live capture can always be stopped, and
    // a dictation that is starting cancelled: an enabled control then (fix round 2 of ASK-B, L6)
    if (held && shown.state !== "live" && !(dictating && shown.state === "asking")) button.setAttribute("aria-disabled", "true");
    else button.removeAttribute("aria-disabled");
    const base = shown.state === "live" ? TALK_TEXT.live : dictating && shown.state === "asking" ? TALK_TEXT.dictateStarting
      : shown.state === "asking" ? TALK_TEXT.asking
      : dictating ? TALK_TEXT.dictate : TALK_TEXT.talk;
    name.textContent = shown.speaking && shown.state !== "asking" ? `${base} · ${TALK_TEXT.speaking}` : base;
    path.setAttribute("d", shown.state === "unavailable" ? GLYPH.off : shown.state === "live" ? GLYPH.live : GLYPH.mic);
    const said = shown.reason ? (shown.reason === "insecure" ? TALK_TEXT.reason.insecure[words] : TALK_TEXT.reason[shown.reason]) : "";
    why.textContent = said;
    if (said && shown.state !== "live" && shown.state !== "asking") button.setAttribute("aria-describedby", whyId);
    else button.removeAttribute("aria-describedby");
    const now = panelLive;   // the panel's capture only: dictation is the page's own (it says it on "nsf:capture")
    if (now !== live) {
      live = now;
      if (typeof onLive === "function") onLive(now);
    }
  }

  const heard = (e) => { if (!disposed && typeof onHeard === "function") onHeard(e.detail); };
  const spoken = (e) => { if (!disposed && typeof onSpoken === "function") onSpoken(e.detail); };
  function listen(on) {
    if (!client) return;
    const how = on ? "addEventListener" : "removeEventListener";
    client[how]("state", render);
    client[how]("heard", heard);
    client[how]("spoken", spoken);
  }

  function bind(api) {   // never after dispose: dispose stops watching
    if (api === panel) return;
    listen(false);
    panel = api;
    client = api && api.client ? api.client : null;
    listen(true);
    render();
  }

  const open = () => { if (!disposed && typeof onOpenVoice === "function") onOpenVoice(); };

  async function tap() {
    if (disposed || stopping) return;
    const now = talkState(client, { secure });
    if (now.state === "live") {
      stopping = true;
      try { await panel.stopMic(); } finally { stopping = false; }
      render();
      return;
    }
    if (dictation.on) {   // the page's own dictation: start, or stop or cancel its start with a second tap (even while busy)
      if ((held && !dictation.live && !dictation.starting) || typeof onDictate !== "function") return;
      onDictate();
      return;
    }
    if (held) return;
    // a start in flight (client.starting) is the one guard: a tap then opens the voice page
    if (!now.canStart || !panel || typeof panel.startMic !== "function") { open(); return; }
    await panel.startMic();
    render();
    if (!disposed && shown.state !== "live") open();
  }

  // follow the panel first: a host whose onLive throws here gets the error and nothing stays mounted (no node in the
  // page, no click or state listener, no watcher)
  let unwatch = null;
  try {
    unwatch = watchPanel(bind);
    render();
  } catch (err) {
    disposed = true;
    if (unwatch) unwatch();
    listen(false);
    client = panel = null;
    throw err;
  }
  parent.append(node);
  const onClick = () => { tap(); };
  button.addEventListener("click", onClick);

  return {
    node,
    button,
    get state() { return shown.state; },
    get live() { return live === true; },
    setDisabled(on) { held = on === true; render(); },
    setDictation({ on = false, live = false, starting = false } = {}) {
      dictation = { on: on === true, live: on === true && live === true, starting: on === true && live !== true && starting === true };
      render();
    },
    dispose() {
      if (disposed) return;
      disposed = true;
      unwatch();
      listen(false);
      button.removeEventListener("click", onClick);
      client = panel = null;
      node.remove();
    },
  };
}
