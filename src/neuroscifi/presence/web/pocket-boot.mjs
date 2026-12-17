// Pocket's boot (package 3C): the one Presence entity, the shared shell (header, menu, attention chip, router) and the
// line under the entity on Presence. The pairing key stays in mobile.js (window.pocketToken); "pocketpair" fires when
// a pairing is made or dropped. Pocket sees only its own family's activity (presence/routes.py). The shell is mounted
// here, before any microphone, camera or sensor can start (each needs a tap), so it hears every `nsf:capture` event.
import { Presence, expose } from './presence.mjs';
import { PocketChannel } from './channel.mjs';
import { motionReduced } from './theme.mjs';
import { mountShell } from './shell.mjs';
import { forApp } from './destinations.mjs';
import { readingStage, lineUnder } from './line.mjs';

const $ = (id) => document.getElementById(id);
const token = () => window.pocketToken?.() || null;
const channel = new PocketChannel({ token });
const presence = new Presence($('presence'), { channel });
expose(presence);

// One destination at a time (PRESENCE_ARCHITECTURE §3.3): the sections of the other destinations are set aside with
// data-off (style.css), never with `hidden`, which research-ui.mjs and pocket-voice.mjs keep as their own gates. The
// composer (the ask box, which research-ui.mjs mounts in #researchask, and the page's note beside it) is on the
// destinations that ask (`ask` in destinations.mjs).
const PAGES = forApp('pocket');
const composer = $('researchask');
// #fieldmsg is the status line of the Field session and of Device memory alike (field-ui.mjs writes the outcome of a
// prediction there, and of sharing or forgetting a kept episode): it stands at the end of whichever of the two is open,
// so its words are seen and its live region is in the page, and goes back to its place in the Field session.
const fieldmsg = $('fieldmsg');
const fieldmsgHome = fieldmsg?.parentNode;
// #researchnote, the page's own line while the ask box cannot send (not paired, research off) and on Your Spark, says
// the outcome of the notices' switches there too (research-ui.mjs say()): on Your Spark it stands at the end of the
// page, elsewhere beside the ask box.
const researchnote = $('researchnote');
const researchnoteHome = researchnote?.parentNode;
let open = null;
let cameFrom = null;   // the page the Voice page was opened from: "Type instead" goes back to it
function show(dest) {
  open = dest;
  for (const e of PAGES) for (const s of e.sections) $(s)?.toggleAttribute('data-off', e.id !== dest.id);
  composer?.toggleAttribute('data-off', !dest.ask);
  const at = dest.id === 'localmem' ? $('localmem') : fieldmsgHome;
  if (fieldmsg && at && fieldmsg.parentNode !== at) at.append(fieldmsg);
  const noteAt = dest.id === 'spark' ? $('spark') : researchnoteHome;
  if (researchnote && noteAt && researchnote.parentNode !== noteAt) {
    // the ask box stays the last child of its holder (its note before it)
    if (noteAt === researchnoteHome) noteAt.prepend(researchnote); else noteAt.append(researchnote);
  }
}

// Where the entity stands (PRESENCE_ARCHITECTURE §4.2): the hero host on a Presence-mode page (#stageHero on Presence,
// the voice page's own host on Voice), #stageAdjacent above a Workspace page, the header's #presence on a Control page.
// The same element every time, re-parented without animation (package 4A's stage animates the move).
function hostFor(place) {
  if (place === 'hero') return (open && $(open.sections[0])?.querySelector('[data-stage="hero"]')) || $('stageHero');
  return document.querySelector(`[data-stage="${place}"]`) ?? $('presence');
}
const stage = {
  transition(place, apply) {
    apply();
    const hadFocus = presence.root.contains(document.activeElement);
    presence.mount(hostFor(place));
    if (hadFocus && !presence.root.contains(document.activeElement)) presence.toggle.focus({ preventScroll: true });
  },
};

// A #pair= link opened while Pocket is open arrives as a hashchange: mobile.js's own reader takes it (the code leaves
// the address and this tab's history at once, the address becomes #spark) and Your Spark opens with the code filled
// in and the Pair button focused, as on a fresh load (PRESENCE_ARCHITECTURE §3.1 rule 2).
let shell = null;
// After a stop from the chip's list: once the list has closed (nothing left in it), the focus is on the chip if it
// still shows, else on the open page's heading; never left on the page's body, on <main> (the shell's fallback when
// the chip it came back to has gone) or on a control of a page not shown (mobile.js's stop() hands it to Field
// session's own controls, which only that page shows).
function stopping(stop) {
  return () => {
    stop();
    const land = () => {
      const now = document.activeElement;
      if (now && now !== document.body && now.id !== 'main' && now.checkVisibility?.() !== false) return;
      const chip = $('attention');
      if (chip && !chip.hidden) chip.focus(); else if (open) $(open.heading)?.focus();
    };
    const list = $('attentionList');
    // after the close has finished: WebKit moves the focus once more right after the dialog's close event
    if (list?.open) list.addEventListener('close', () => setTimeout(land), { once: true }); else land();
  };
}
const focusPair = () => { if (!token()) $('pairform')?.querySelector('button')?.focus({ preventScroll: true }); };
function intercept(hash) {
  if (!/^#pair=/.test(hash) || typeof window.pocketInvite !== 'function') return false;
  window.pocketInvite(hash);
  shell?.go('spark', { replace: true });
  queueMicrotask(focusPair);
  return true;
}

// The server's answers (destinations.mjs isAllowed): research-ui.mjs and pocket-voice.mjs write theirs into
// window.pocketCaps and say "pocketcaps". Research: true while research-ui.mjs has something to show (research on,
// saved answers, a shared link, questions waiting to send); false only once a paired Spark has said research is off;
// null (not known) while this device is not paired, since a pairing kept in the vault may still be restored. Voice is
// not offered to a device that is not paired.
const caps = () => ({ research: window.pocketCaps?.research === true ? true : token() ? false : null,
  voice: window.pocketCaps?.voice ?? (token() ? null : false) });
const NOT_ALLOWED = 'Research is not available from your machine.';   // research-ui.mjs, the Spark's own refusal
// An address to Research while this device is not paired (a reload, a bookmark, the notification's /#research with
// Pocket closed): an unpaired Pocket has nothing to show there (research-ui.mjs hides the section), so Presence opens,
// with the pairing nudge and without the refusal, which no Spark gave. Research opens once a pairing is made and the
// Spark allows it, on the straight path only (Presence, then Your Spark, then Pair): any other page the person opens
// (Memory included, where unlocking the vault may allow Research for its saved findings) drops the request, and so
// does opening Research once, and so does the Spark's own refusal.
let pendingResearch = false;
const PAIRING_PAGES = new Set(['presence', 'spark']);

// A shared link's question, ready once the device is paired (research-ui.mjs "pocketask"): Pairing is on Your Spark, so
// Presence opens, where the composer is, and its field takes the focus (after the shell has focused the page heading).
let asking = false;
document.addEventListener('pocketask', () => { if (!open?.ask) { asking = true; shell.go('presence'); } });

// The heading an address inside a page gives the focus to: a part of the page (Field session's #sensor, #mark,
// #review: old links, the manifest's shortcuts) its own heading; any other place inside the page (#pushbox, an id in a
// list) the page's heading, unless that place takes the focus itself (the shell focuses it after this). The address
// of the page itself (its first section) is the shell's.
function placeFocus(dest, anchor) {
  if (!anchor || anchor === dest.sections[0] || !$(anchor)) return null;
  if (dest.sections.includes(anchor)) return $(anchor).querySelector(':scope > h2');
  return $(dest.heading);
}
// The same, when the address changes inside the page already open (#sensor while on Field session): the shell
// only scrolls there and calls no onRoute. Not on back/forward (a popstate onto this address, as in shell.mjs).
let routed = false, traversed = null;
addEventListener('popstate', (e) => { traversed = e.state?.nsfEntry ? location.hash : null; });
addEventListener('hashchange', () => {
  const skip = routed || (traversed !== null && traversed === location.hash);
  routed = false; traversed = null;
  const anchor = decodeURIComponent(location.hash.slice(1));
  if (skip || !open || !$(anchor) || !open.sections.some((s) => $(s)?.contains($(anchor)))) return;
  if (document.activeElement === $(anchor)) return;
  placeFocus(open, anchor)?.focus({ preventScroll: true });
});

const onRoute = (route) => {
  if (route.dest.id === 'research' && route.allowed === null) {
    pendingResearch = true;
    // the first route runs inside mountShell, before `shell` is set: the redirect then runs right after it
    const toPresence = () => shell.go('presence', { replace: true });
    if (shell) toPresence(); else queueMicrotask(toPresence);
    return;
  }
  if (!PAIRING_PAGES.has(route.dest.id)) pendingResearch = false;
  if (route.dest.id === 'voice' && route.from && route.from.id !== 'voice') cameFrom = route.from.id;
  show(route.dest);
  window.pocketAsk?.layout();   // the ask box's dock and room on this page (ask-pocket.mjs)
  // An address inside the page: the shell brings the place into view (scroll-padding keeps it clear of the header,
  // the band and the composer) and focuses it when it can take the focus; else a heading does (placeFocus below).
  // Loaded at such an address, the browser clears the focus when it goes to the fragment as the page finishes loading
  // (Chromium; as for #pair= below), so the heading takes it once that is done.
  const heading = placeFocus(route.dest, route.anchor);
  if (heading) {
    heading.focus({ preventScroll: true });
    if (!route.from && document.readyState !== 'complete') {
      addEventListener('load', () => requestAnimationFrame(() => {
        if (open?.id === route.dest.id && document.activeElement === document.body) heading.focus({ preventScroll: true });
      }), { once: true });
    }
  }
  routed = true;                 // this route came from the address event being handled, if any: no second focus
  setTimeout(() => { routed = false; });
  if (asking && route.dest.ask) { asking = false; queueMicrotask(() => $('objective').focus()); }
  if (route.dest.id === 'presence') $('emblem').setAttribute('aria-current', 'page');
  else $('emblem').removeAttribute('aria-current');
  // an address to Research that the paired Spark does not allow (a link, a bookmark, the notification); not when
  // Research closes under the person because the pairing ended (mobile.js says why, and no old words stay: RT-B-08)
  if (route.refused === 'research' && token() && route.from?.id !== 'research') $('researchnote').textContent = NOT_ALLOWED;
  // Loaded from a #pair= link: mobile.js filled the code before Your Spark was shown, and the address it left (#spark)
  // names a section that takes no focus, so the browser clears the focus when it goes to that fragment as the page
  // finishes loading (Chromium). The Pair button takes the focus once that is done.
  if (!route.from && route.dest.id === 'spark' && $('spark').classList.contains('invited')) {
    if (document.readyState === 'complete') queueMicrotask(focusPair);
    else addEventListener('load', () => requestAnimationFrame(focusPair), { once: true });
  }
  if (!route.anchor && route.from?.id !== route.dest.id) window.scrollTo(0, 0);
};

shell = mountShell({
  app: 'pocket',
  stage,
  intercept,
  capabilities: caps(),
  onRoute,
  onHelp: () => shell.go('appearance'),   // "?": the page that lists the shortcuts and holds their switch
  // each capture's own stop in Needs you, from whichever page is open (PRESENCE_ARCHITECTURE §6.3 row 2): the field
  // session's #stop (mobile.js), the voice panel's microphone switch and the voice check's own (voice/web/voice-ui.mjs
  // window.__nsfVoice, the console's words), dictation's (research-ui.mjs)
  stops: { sensing: { label: 'Stop sensing', run: stopping(() => $('stop').click()) },
    'mark-voice': { label: 'Stop sensing', run: stopping(() => $('stop').click()) },
    voice: { label: 'Turn the microphone off', run: stopping(() => window.__nsfVoice?.client?.micOff()) },
    'voice-check': { label: 'Turn the microphone off', run: stopping(() => window.__nsfVoice?.check?.micOff()) },
    dictation: { label: 'Stop', run: stopping(() => document.dispatchEvent(new CustomEvent('pocketstopdictation'))) } },
  reducedMotion: () => motionReduced(),   // this device's setting or the person's choice (theme.mjs, ADR-154)
});
// A new answer: the menu follows it. Research open when the pairing ends closes to Presence (the shell keeps a page
// whose answer is not known); one asked for before pairing opens now that it is allowed.
function recheck() {
  const now = caps();
  shell.setCapabilities(now);
  if (open?.id === 'research' && now.research === null) shell.go('presence', { replace: true });
  else if (pendingResearch && now.research !== null) { pendingResearch = false; if (now.research) shell.go('research', { replace: true }); }
}
document.addEventListener('pocketcaps', recheck);
document.addEventListener('pocketpair', (e) => {
  channel.stop(); channel.start();
  // a pairing made or restored: no refusal of an earlier answer stays under the composer
  if (e.detail?.paired && $('researchnote').textContent === NOT_ALLOWED) $('researchnote').textContent = '';
  recheck();
});
// The ask box's own ways to another page (research-ui.mjs): its microphone's first use opens Voice, "Open" Research
document.addEventListener('pocketgo', (e) => { if (['voice', 'research'].includes(e.detail)) shell.go(e.detail); });
// "Type instead" on the Voice page (voice/web/pocket-voice.mjs, after its own stop of the microphone): the page the
// person came from opens (Presence when that page has no ask box), with the focus in the field
document.addEventListener('pockettypeinstead', () => {
  asking = true;   // onRoute focuses the field once the shell has focused the page's heading
  shell.go(['presence', 'research'].includes(cameFrom) && caps()[cameFrom] !== false ? cameFrom : 'presence');
});

// A tap on a research notice while Pocket is open (sw.js notificationclick): Research opens here, without a reload
navigator.serviceWorker?.addEventListener('message', (e) => { if (e.data?.type === 'pocket-open') shell.go('research'); });

// the small status indicator in the menu's Research entry: the same engine and frame loop, body and eyes only
const slot = shell.slot('research');
if (slot) presence.addIndicator(slot);

// Chip row 6: the link state, when it says something is wrong (mobile.js linkText writes the words and data-ok);
// row 7: an observation waiting for review (mobile.js review writes #draft and data-waiting).
const link = $('linkstate');
const review = $('draft');
const signal = () => {
  shell.signals.link({ ok: link.dataset.ok !== 'no', text: link.textContent });
  shell.signals.review(review.dataset.waiting === 'yes' ? 1 : 0);
};
for (const node of [link, review]) {
  new MutationObserver(signal).observe(node, { childList: true, characterData: true, subtree: true, attributes: true,
    attributeFilter: ['data-ok', 'data-waiting'] });
}
signal();

// The single-key shortcuts' switch on Appearance (WCAG 2.1.4), kept by the shell
const single = $('singleKeys');
if (single) {
  single.checked = shell.singleKeys.get();
  single.addEventListener('change', () => shell.singleKeys.set(single.checked));
}

// A question sent from Presence opens Research once the Spark has queued it: research-ui.mjs shows the task in
// #researchview and focuses it; on another page the address moves there (the anchor rule focuses and shows it).
const view = $('researchview');
new MutationObserver(() => {
  if (!view.hidden && open?.id !== 'research') location.hash = '#researchview';
}).observe(view, { attributes: true, attributeFilter: ['hidden'] });

// The line under the entity on Presence (owner decision O3): the console's rule (presence/web/line.mjs), never
// reaching the ask box (style.css, --line-fits). The ask box writes its own height (--ask-h, ask.mjs).
const askForm = $('researchform');
readingStage(presence);
const fitLine = lineUnder(presence, $('presenceLine'), askForm);
if (askForm) new ResizeObserver(() => fitLine()).observe(askForm);
// The field's room under the entity's word follows the word's box (it wraps as what the individual is doing changes),
// in the frame after (a size written inside the callback raises "ResizeObserver loop"); as the console's askWords
new ResizeObserver(() => requestAnimationFrame(() => window.pocketAsk?.ask.fit())).observe(presence.word);

// The entity's panel opens under the figure (RESPONSIVE_SPEC §5.1); the page brings it into view when it opens, at
// once under reduced motion.
new MutationObserver(() => {
  if (presence.panel.hidden) return;
  const smooth = !motionReduced();
  requestAnimationFrame(() => presence.panel.scrollIntoView({ block: 'nearest', behavior: smooth ? 'smooth' : 'auto' }));
}).observe(presence.panel, { attributes: true, attributeFilter: ['hidden'] });
