"""The idle census of Project PRESENCE (plan AD-10): how busy a view is, counted in the visible viewport.

`census(page)` counts, outside the entity (`.nsf-presence`), visually hidden text (`.pc-vh`, `.vh`) and anything under
`[aria-hidden=true]`, only what is rendered and intersects the viewport:

  a_navigation   links and buttons (and other controls) inside `nav` or `header`
  b_controls     every other visible control: links, buttons, fields, selects, summaries, focusable roles
  c_containers   `article`, `section`, or any element with a computed border of at least 1 px and a background
                 (controls and headings are not counted again here)
  d_headings     `h1`-`h6` and `[role=heading]`
  e_words        visible words: runs of non-space characters holding a letter or a digit, each word's own box on screen
  f_coloured     elements whose computed text colour (when they hold text themselves), background, border (when at
                 least 1 px wide), or SVG fill or stroke (gradient stops resolved) has an RGB spread (max - min of the
                 red, green and blue channels) above 16

`sum_abcd` is a + b + c + d. Colours are resolved through a 1 x 1 canvas, so any CSS colour syntax is read as sRGB
bytes. Elements of 1 x 1 px or less are treated as visually hidden. This module holds no tests; the capture script
(scripts/ui/presence_capture.py) and later checks import it.
"""

CENSUS_JS = r"""() => {
  const W = innerWidth, H = innerHeight;
  const SKIP = '.nsf-presence, .pc-vh, .vh, [aria-hidden="true"]';
  const CONTROL = 'a[href], button, input:not([type="hidden"]), select, textarea, summary, [role="button"], ' +
    '[role="link"], [role="tab"], [role="switch"], [role="checkbox"], [role="radio"], [role="menuitem"], ' +
    '[role="option"], [tabindex]:not([tabindex="-1"])';
  const SIDES = ['Top', 'Right', 'Bottom', 'Left'];
  const onScreen = r => r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < H && r.right > 0 && r.left < W;
  const rendered = e => {
    if (e.closest(SKIP)) return false;
    if (e.checkVisibility && !e.checkVisibility({visibilityProperty: true, opacityProperty: true})) return false;
    const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 ? r : false;
  };
  const shown = e => { const r = rendered(e); return !!r && onScreen(r); };

  // any CSS colour -> [r, g, b, a] in sRGB bytes (a in 0..1), through a 1 x 1 canvas
  const pad = document.createElement('canvas'); pad.width = pad.height = 1;
  const ink = pad.getContext('2d', {willReadFrequently: true}), memo = new Map();
  const rgba = s => {
    if (memo.has(s)) return memo.get(s);
    ink.clearRect(0, 0, 1, 1); ink.fillStyle = 'rgba(0, 0, 0, 0)'; ink.fillStyle = s; ink.fillRect(0, 0, 1, 1);
    const d = Array.from(ink.getImageData(0, 0, 1, 1).data); d[3] /= 255;
    memo.set(s, d); return d;
  };
  const hued = s => { if (!s || s === 'none') return false; const [r, g, b, a] = rgba(s);
    return a > 0 && Math.max(r, g, b) - Math.min(r, g, b) > 16; };
  const inline = s => (s.match(/(?:rgba?|hsla?|oklch|oklab|lab|lch|color)\([^()]*\)|#[0-9a-fA-F]{3,8}\b/g) || []);
  const paint = s => {   // an SVG fill or stroke: a colour, or a gradient whose stops are read
    if (!s || s === 'none') return false;
    const ref = /url\(["']?#([^"')]+)["']?\)/.exec(s);
    if (!ref) return hued(s);
    const grad = document.getElementById(ref[1]);
    return !!grad && [...grad.querySelectorAll('stop')].some(st => hued(getComputedStyle(st).stopColor));
  };
  const ownText = e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
  const border = cs => Math.max(...SIDES.map(s => /^(none|hidden)$/.test(cs['border' + s + 'Style']) ? 0
    : parseFloat(cs['border' + s + 'Width']) || 0));
  const background = cs => cs.backgroundImage !== 'none' || rgba(cs.backgroundColor)[3] > 0;
  const colourOf = (e, cs) => {
    if (ownText(e) && hued(cs.color)) return 'color';
    if (hued(cs.backgroundColor) || inline(cs.backgroundImage).some(hued)) return 'background';
    if (SIDES.some(s => !/^(none|hidden)$/.test(cs['border' + s + 'Style']) &&
        parseFloat(cs['border' + s + 'Width']) >= 1 && hued(cs['border' + s + 'Color']))) return 'border';
    if (e instanceof SVGElement && (paint(cs.fill) || paint(cs.stroke))) return 'svg paint';
    return '';
  };
  const label = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') +
    (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/)[0] : '');

  const out = {a_navigation: 0, b_controls: 0, c_containers: 0, d_headings: 0, e_words: 0, f_coloured: 0};
  const examples = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (!shown(e)) continue;
    const cs = getComputedStyle(e);
    if (e.matches(CONTROL)) out[e.closest('nav, header') ? 'a_navigation' : 'b_controls']++;
    else if (/^H[1-6]$/.test(e.tagName) || e.getAttribute('role') === 'heading') out.d_headings++;
    else if (e.tagName === 'ARTICLE' || e.tagName === 'SECTION' || (border(cs) >= 1 && background(cs))) out.c_containers++;
    const why = colourOf(e, cs);
    if (why) { out.f_coloured++; if (examples.length < 12) examples.push(label(e) + ' (' + why + ')'); }
  }
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), range = document.createRange();
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const p = n.parentElement;
    if (!p || p.closest('script, style, noscript, template') || !rendered(p)) continue;
    for (const m of n.textContent.matchAll(/\S+/g)) {
      if (!/[\p{L}\p{N}]/u.test(m[0])) continue;
      range.setStart(n, m.index); range.setEnd(n, m.index + m[0].length);
      if (onScreen(range.getBoundingClientRect())) out.e_words++;
    }
  }
  out.sum_abcd = out.a_navigation + out.b_controls + out.c_containers + out.d_headings;
  out.colour_examples = examples;
  return out;
}"""


def census(page) -> dict:
    """The idle census of what `page` shows now (see the module docstring for what each count means)."""
    return page.evaluate(CENSUS_JS)
