// Theme adapter: the ONE app theme system shared by the console and Pocket (docs/presence/THEME_INTEGRATION.md).
// Preference light | dark | system, persisted in localStorage "nsf.theme", applied as <html data-theme> (resolved)
// and data-theme-pref. Colours live in theme.css as CSS custom properties, so a switch changes only variables:
// no element is re-created, no animation restarts and the presence state is untouched.

export const THEME_KEY = 'nsf.theme';
export const THEME_PREFS = Object.freeze(['system', 'light', 'dark']);

// The palette (spec), the same values as theme.css: ink and secondary carry meaning; the five accents are the
// entity's minor multicoloured flairs (sparks, rays, small props), the one touch of colour on the grayscale UI (owner
// direction, 2026-11-23). Dark accents are contrast-adjusted (slightly lighter, no neon).
export const TOKENS = Object.freeze({
  light: Object.freeze({ bg: '#FFFFFF', ink: '#101010', secondary: '#666666', purple: '#B45CFF', blue: '#4A9CFF',
    mint: '#3DDDB2', yellow: '#FFC928', pink: '#F45CA7' }),
  dark: Object.freeze({ bg: '#050505', ink: '#F7F7F7', secondary: '#A8A8A8', purple: '#C27DFF', blue: '#6BAFFF',
    mint: '#52E3BE', yellow: '#FFD24A', pink: '#F77DB9' }),
});

const media = typeof matchMedia === 'function' ? matchMedia('(prefers-color-scheme: dark)') : null;
const listeners = new Set();

function read() {
  try {
    const value = localStorage.getItem(THEME_KEY);
    return THEME_PREFS.includes(value) ? value : 'system';
  } catch { return 'system'; }
}

export function themePref() { return document.documentElement.getAttribute('data-theme-pref') || read(); }
export function resolve(pref = themePref()) {
  return pref === 'dark' || (pref === 'system' && media?.matches) ? 'dark' : 'light';
}
export function currentTheme() { return document.documentElement.getAttribute('data-theme') || resolve(); }

function apply(pref) {
  const root = document.documentElement;
  const theme = resolve(pref);
  const changed = root.getAttribute('data-theme') !== theme || root.getAttribute('data-theme-pref') !== pref;
  root.setAttribute('data-theme-pref', pref);
  root.setAttribute('data-theme', theme);
  chrome(theme);
  if (changed) for (const fn of listeners) fn(theme, pref);
}

// The browser chrome follows the app theme (same values as theme-boot.js and ui.css --bg).
export const CHROME = Object.freeze({ light: '#F7F7F7', dark: '#101010' });
function chrome(theme) {
  document.querySelector('meta[name="color-scheme"]')?.setAttribute('content', theme);
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', CHROME[theme]);
}

export function setThemePref(pref) {
  if (!THEME_PREFS.includes(pref)) throw new Error('theme must be system, light or dark');
  try { localStorage.setItem(THEME_KEY, pref); } catch { /* private mode: still applied for this page */ }
  apply(pref);
}

export function onThemeChange(fn) { listeners.add(fn); return () => listeners.delete(fn); }

let wired = false;
export function initTheme() {
  if (wired) return;
  wired = true;
  apply(read());
  media?.addEventListener?.('change', () => apply(themePref()));
  addEventListener('storage', (event) => { if (event.key === THEME_KEY) apply(read()); });  // other tabs
}

// Reduce Motion (ADR-154): the person's choice for this device, persisted in localStorage "nsf.motion": "device"
// (follow this device's own setting, the default), "reduce" or "full". There is no still choice: the figure always moves.
// Applied as <html data-motion> (resolved: "reduce" | "full", which the stylesheets and the figure follow) and
// data-motion-pref. theme-boot.js sets both before the first paint; a change applies at once, in every tab.
export const MOTION_KEY = 'nsf.motion';
export const MOTION_PREFS = Object.freeze(['device', 'reduce', 'full']);
const quiet = typeof matchMedia === 'function' ? matchMedia('(prefers-reduced-motion: reduce)') : null;
const movers = new Set();
function readMotion() {
  try { const value = localStorage.getItem(MOTION_KEY); return MOTION_PREFS.includes(value) ? value : 'device'; } catch { return 'device'; }
}
export function motionPref() { const v = document.documentElement.getAttribute('data-motion-pref'); return MOTION_PREFS.includes(v) ? v : readMotion(); }
// true when the figure and the pages move less: the person chose it, or this device asks for it and they left it to the device
export function motionReduced(pref = motionPref()) { return pref === 'reduce' || (pref === 'device' && quiet?.matches === true); }
function applyMotion(pref) {
  const root = document.documentElement, motion = motionReduced(pref) ? 'reduce' : 'full';
  const changed = root.getAttribute('data-motion') !== motion || root.getAttribute('data-motion-pref') !== pref;
  root.setAttribute('data-motion-pref', pref);
  root.setAttribute('data-motion', motion);
  if (changed) for (const fn of movers) fn(motion === 'reduce', pref);
}
export function setMotionPref(pref) {
  if (!MOTION_PREFS.includes(pref)) throw new Error('motion must be device, reduce or full');
  try { localStorage.setItem(MOTION_KEY, pref); } catch { /* private mode: still applied for this page */ }
  applyMotion(pref);
}
// fn(reduced, pref) on every change: the person's choice, this device's setting, another tab
export function onMotionChange(fn) { movers.add(fn); return () => movers.delete(fn); }
let wiredMotion = false;
export function initMotion() {
  if (wiredMotion) return;
  wiredMotion = true;
  applyMotion(readMotion());
  quiet?.addEventListener?.('change', () => applyMotion(motionPref()));
  addEventListener('storage', (event) => { if (event.key === MOTION_KEY) applyMotion(readMotion()); });
}

// WCAG relative luminance and contrast ratio, used by the geometry validator's contrast rule.
function channel(c) { const v = c / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }
export function luminance(hex) {
  const n = parseInt(hex.slice(1), 16);
  return 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
}
export function contrast(a, b) {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}
