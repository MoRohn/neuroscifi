// Use the app's pre-paint preference, persistence and system / other-tab listeners on every page.
import { initTheme, setThemePref, themePref } from './app/theme.mjs';

initTheme();
const picker = document.querySelector('.theme-picker');
const select = document.getElementById('theme-pref');
picker.innerHTML = `
  <label title="Light">
    <input type="radio" name="appearance" value="light" aria-label="Light">
    <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></svg>
  </label>
  <label title="Dark">
    <input type="radio" name="appearance" value="dark" aria-label="Dark">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 13A9 9 0 1 1 11 3a7.5 7.5 0 0 0 10 10Z"/></svg>
  </label>
  <label title="Follow system">
    <input type="radio" name="appearance" value="system" aria-label="Follow system">
    <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2" y="4" width="20" height="13" rx="2"/><path d="M12 17v3m-4 0h8"/></svg>
  </label>`;

function sync() {
  const preference = themePref();
  for (const radio of picker.querySelectorAll('input')) radio.checked = radio.value === preference;
  if (select) {
    select.value = preference;
    select.closest('.foot-theme').hidden = false;
  }
  const color = getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();
  document.querySelector('meta[name="theme-color"]').content = color;
}

picker.addEventListener('change', event => setThemePref(event.target.value));
select?.addEventListener('change', () => setThemePref(select.value));
// The adapter also refreshes the browser chrome when a system change leaves an override in effect.
new MutationObserver(sync).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
sync();
