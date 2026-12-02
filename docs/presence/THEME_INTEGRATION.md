# Theme integration

There is one app theme system for the console and Pocket. Before this release neither app had a dark theme, so no
competing setting is involved.

| Part | File | Role |
|---|---|---|
| Preference | localStorage `nsf.theme` = `system` (default) \| `light` \| `dark` | persisted per app origin |
| Boot | `presence/web/theme-boot.js` (classic script in `<head>`, CSP `script-src 'self'`) | sets `<html data-theme>` and `data-theme-pref` before first paint, so the wrong theme never flashes |
| Adapter | `presence/web/theme.mjs` | `setThemePref`, `onThemeChange`, follows `prefers-color-scheme` when on system, syncs other tabs (`storage` event), WCAG contrast helpers |
| Styles | `presence/web/ui.css` (design system), `presence/web/theme.css` (presence) | every app colour is a token in `ui.css` with a light and a dark set (docs/ui/DESIGN_SYSTEM.md); presence tokens (`--pc-*`) for `[data-theme]`, its panel mapped to the UI tokens |
| Browser chrome | `theme-boot.js`, `theme.mjs` | `<meta name="color-scheme">` and `<meta name="theme-color">` follow the resolved theme |
| Control | the presence panel → *Theme* (Follow system / Light / Dark) | the only theme control in either app. As redesigned on branch `presence`, not yet built: it moves to System › Appearance, and the panel keeps a link to it (plan 6.2); still the only theme control |

Both `index.html` files load `ui.css`, `theme-boot.js` and `theme.css` and carry `data-app`. Nothing else in the apps
changes.

## Why a switch never resets the presence

Every stroke and fill colour is a CSS class (`pc-t-ink`, `pc-t-purple`, `pc-fill`) that resolves to a custom
property. A switch changes only `data-theme` on `<html>`, so no path is re-created, the scene is not re-planned and
the frame loop is not restarted. `tests/e2e/test_presence.py::test_theme_toggle_mid_animation_keeps_state_and_motion`
checks all of this during a real research task in its *reading* stage:

- the body stroke is `rgb(16,16,16)` in light and `rgb(247,247,247)` in dark;
- the page background changes (to `--bg`, `#121011`);
- the transition count and `loopStarts` stay the same while frames keep increasing;
- the concept stays *reading*;
- the body path coordinates stay within 6 units across the switch (the motion continues);
- after a reload the page starts dark, with no flash.

## Contrast

There is no green and no other hue in the interface's colours. The interface is grayscale (owner direction,
2026-11-23): primary actions are the ink itself, `#1D191B` with white text in light (17.4:1) and `#EEE9EA` with
`#141213` text in dark (15.5:1) (`presence/web/ui.css:23-25`, `:58-60`). Hue appears only for warning and danger
(`--warn*`, `--danger*`), for the entity's own flairs (`--pc-purple`, `--pc-blue`, `--pc-mint`, `--pc-yellow`,
`--pc-pink`) and inside the brand (the wordmark's tints `--wm-*`; as redesigned on branch `presence`, not yet built,
also the header emblem's `--em-*`). `tests/console/test_palette_rule.py` enforces this. Links, muted text and
warnings use the lighter tones of `ui.css`'s dark set. Every text pair of both themes, with and without more
contrast, is computed in `docs/ui/RESPONSIVE_SPEC.md` §7.1; none is below 4.5:1. axe-core finds 0 serious or
critical issues in either theme on the console (every view, dark) and on Pocket (`test_presence_axe[light|dark]`).
