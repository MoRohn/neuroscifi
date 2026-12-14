// Pocket: show the Voice panel to a paired device when its Spark offers voice (the bridge has the individual's
// database). The microphone needs a secure context: Pocket over the LAN is HTTPS only (the bridge refuses LAN
// without a certificate); on plain http the panel explains that capture is unavailable and text still works.
import { mountPocket } from "./voice-ui.mjs";

const section = document.getElementById("voice");
let mounted = null;

async function available() {
  const token = window.pocketToken?.();
  if (!token) return false;
  const res = await fetch("/api/voice_status", { method: "POST", cache: "no-store", credentials: "omit",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
    body: JSON.stringify({ probe: false }) }).catch(() => null);
  // unreachable: tell the pairing (mobile.js re-checks with backoff and re-announces the pairing when it answers)
  if (!res) { if (window.pocketToken?.() === token) window.pocketReach?.(false); return false; }
  if (!res.ok) return false;
  const body = await res.json().catch(() => ({}));
  return body.voice !== false;
}

document.addEventListener("pocketpair", async (e) => {
  if (!section) return;
  const on = e.detail.paired && await available();
  section.hidden = !on;
  // the menu's Voice entry (#navvoice, built by the shell from destinations.mjs) follows the same answer
  window.pocketCaps = { ...window.pocketCaps, voice: !!on };
  document.dispatchEvent(new CustomEvent("pocketcaps"));
  if (!on) {
    if (mounted) { await mounted.client.stop().catch(() => {}); mounted.stop(); mounted = null; }
    return;
  }
  if (!mounted) {
    mounted = mountPocket(document.getElementById("voicemount"), () => window.pocketToken?.() || "",
      { openReport: (id) => window.pocketOpenReport?.(id) });   // research-ui.mjs (V1 P-d)
    if (!window.isSecureContext) {
      document.getElementById("voicehelp").textContent =
        "This page is not on HTTPS, so the browser does not allow the microphone. Typing works.";
    }
    typeInstead();
  }
});

// "Type instead": back to the ask box (package ASK-B, as the console's typeInstead, ASK-A D4 and fix round 1 R5). On a
// dock at the bottom of the Voice page, with its words: the panel's own stop turns the microphone off first, then the
// page the person came from opens (Presence when that page has no ask box) with the focus in the field
// (presence/pocket-boot.mjs). A plain change of page starts or stops nothing.
const KEYBOARD_PATH = "M3 6h18v12H3zM7 10h.01M11 10h.01M15 10h.01M7 14h10";
function typeInstead() {
  if (document.getElementById("typeInstead") || !section) return;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, v] of [["viewBox", "0 0 24 24"], ["width", "20"], ["height", "20"], ["aria-hidden", "true"], ["focusable", "false"],
    ["fill", "none"], ["stroke", "currentColor"], ["stroke-width", "2"], ["stroke-linecap", "round"], ["stroke-linejoin", "round"]]) svg.setAttribute(k, v);
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", KEYBOARD_PATH);
  svg.append(path);
  const words = document.createElement("span");
  words.textContent = "Type instead";
  const button = document.createElement("button");
  button.type = "button"; button.id = "typeInstead"; button.className = "nsfv-btn";
  button.append(svg, words);
  button.addEventListener("click", async () => {
    const panel = mounted;
    const s = panel?.client.snapshot();
    if (s && (s.micOn || s.starting)) await panel.stopMic();
    document.dispatchEvent(new CustomEvent("pockettypeinstead"));
  });
  const row = document.createElement("div");
  row.className = "voice-dock-row";
  row.append(button);
  const dock = document.createElement("div");
  dock.id = "voiceDock"; dock.className = "voice-dock";
  dock.append(row);
  section.after(dock);   // beside the Voice page only (style.css), fixed at the bottom of the screen
  // the page's end clears the dock by its real height (style.css --voice-dock-h)
  new ResizeObserver(() => document.documentElement.style.setProperty("--voice-dock-h",
    `${dock.getBoundingClientRect().height}px`)).observe(dock, { box: "border-box" });
}
