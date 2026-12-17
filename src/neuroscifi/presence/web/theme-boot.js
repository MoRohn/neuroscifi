// NeuroSciFi app theme, applied before first paint (classic script, no inline code: CSP script-src 'self').
// One preference for the console and Pocket: localStorage "nsf.theme" = "light" | "dark" | "system" (default).
// theme.mjs owns changes after load; this file only avoids a flash of the wrong theme (and a first frame of the
// wrong amount of motion).
(function () {
  var pref = null;
  try { pref = localStorage.getItem('nsf.theme'); } catch (e) { pref = null; }
  if (pref !== 'light' && pref !== 'dark') pref = 'system';
  var dark = pref === 'dark' || (pref === 'system' && !!window.matchMedia &&
    window.matchMedia('(prefers-color-scheme: dark)').matches);
  var root = document.documentElement;
  root.setAttribute('data-theme-pref', pref);
  root.setAttribute('data-theme', dark ? 'dark' : 'light');
  // the browser's own chrome (scrollbars, form controls, the Android/iOS address and status bar) follows the same theme
  var set = function (name, value) { var m = document.querySelector('meta[name="' + name + '"]'); if (m) m.setAttribute('content', value); };
  set('color-scheme', dark ? 'dark' : 'light');
  set('theme-color', dark ? '#121011' : '#F6F4F3');
  // Reduce Motion (ADR-154): localStorage "nsf.motion" = "device" (default) | "reduce" | "full"; theme.mjs owns changes after load
  var motion = null;
  try { motion = localStorage.getItem('nsf.motion'); } catch (e) { motion = null; }
  if (motion !== 'reduce' && motion !== 'full') motion = 'device';
  var reduce = motion === 'reduce' || (motion === 'device' && !!window.matchMedia &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  root.setAttribute('data-motion-pref', motion);
  root.setAttribute('data-motion', reduce ? 'reduce' : 'full');
}());
