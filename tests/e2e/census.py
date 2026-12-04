"""The idle census of Project PRESENCE (plan AD-10; PRESENCE_ARCHITECTURE.md §11, ADR-103): how busy a view is.

`census(page)` is the first count of package 1B, kept exactly as it was measured (method 1). It counts, outside the
entity (`.nsf-presence`), visually hidden text (`.pc-vh`, `.vh`) and anything under `[aria-hidden=true]`, only what is
rendered and intersects the visible viewport:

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
bytes. Elements of 1 x 1 px or less are treated as visually hidden.

`census_two(page, rows, landing)` is method 2 (package 1D). It counts the same six categories two ways:
`first_screen` (count (i): what the viewport shows without scrolling) and `document` (count (ii): everything a person
can reach on the landing view by scrolling, without activating anything). Its rules differ from method 1 so that hiding
things cannot lower a count:

  - containers (c) by role and visible boundary, not by tag: an element whose role (explicit, or implicit from HTML)
    is article, region, group, complementary, form, banner, contentinfo, main, navigation, search or separator; or a
    non-inline element with a border of at least 1 px, a box shadow, a background image, or a background colour that
    differs from what is behind it;
  - visually hidden content is detected, not looked up by class: words under `.vh`/`.pc-vh`, at opacity 0, clipped to
    1 px or less (`clip`, `clip-path: inset()`, overflow of an ancestor), outside the scrollable document, or drawn in
    a transparent colour or the colour of their own background are not counted in (a)-(f) but in (g);
  - navigation (a) is a control inside `nav`, `header`, `[role=navigation]` or `[role=banner]`.

  g_hidden_words  words visually hidden but not under `aria-hidden` (and not `hidden` or `visibility: hidden`), plus
                  the words of `hidden` elements inside the landing sections (`landing`, a selector list). A visually
                  hidden word is allow-listed only when it is a skip link, a live region, the name of a visible element
                  (inside a visible control, its `label`, or its `aria-labelledby`) or a heading, AND an inventory row
                  of `docs/ui/feature-parity.json` names it (an id of its element, of its control (or the control's
                  nearest ancestor with an id) or of the link's target, in the row's `controls` or `current.section`).
                  A `hidden` element's words are exempt only when such a row
                  has a `shows` that is not "always", and only the words under the id that row names. Everything
                  else is reported by selector and words.
  h_closed_controls  controls behind closed disclosures: a `<details>` that is not open, a region whose
                  `aria-expanded="false"` control is visible (`aria-controls`), a closed dialog, menu or popover inside
                  the landing sections or opened by a visible control, and `hidden` elements inside the landing
                  sections. Each must belong to a row that lists the control (its id in `controls`, or its name in
                  `scripted`) and names the disclosure (the disclosure's id in `controls` or `current.section`, or its
                  summary in the row's `shows`, as "inside the fold '<summary>'"), or whose `current.section` is
                  that of a row naming the disclosure (a disclosure row of the same section). The others are
                  reported.

This module holds no tests (tests/e2e/test_census_counts.py tests it); the capture script
(scripts/ui/presence_capture.py) and later checks import it.
"""
import json
from pathlib import Path

CENSUS_METHOD = 2
INVENTORY = Path(__file__).resolve().parents[2] / "docs" / "ui" / "feature-parity.json"

# Shared by both methods: colours read through a 1 x 1 canvas, borders, backgrounds, the hue rule, element labels and
# what a control is.
_SHARED_JS = r"""
  const SIDES = ['Top', 'Right', 'Bottom', 'Left'];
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
  const CONTROL = 'a[href], button, input:not([type="hidden"]), select, textarea, summary, [role="button"], ' +
    '[role="link"], [role="tab"], [role="switch"], [role="checkbox"], [role="radio"], [role="menuitem"], ' +
    '[role="option"], [tabindex]:not([tabindex="-1"])';
"""

CENSUS_JS = r"""() => {
  const W = innerWidth, H = innerHeight;
  const SKIP = '.nsf-presence, .pc-vh, .vh, [aria-hidden="true"]';
  const onScreen = r => r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < H && r.right > 0 && r.left < W;
  const rendered = e => {
    if (e.closest(SKIP)) return false;
    if (e.checkVisibility && !e.checkVisibility({visibilityProperty: true, opacityProperty: true})) return false;
    const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 ? r : false;
  };
  const shown = e => { const r = rendered(e); return !!r && onScreen(r); };
""" + _SHARED_JS + r"""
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

CENSUS_TWO_JS = r"""(landing) => {
  const W = innerWidth, H = innerHeight, X = scrollX, Y = scrollY, root = document.documentElement;
  const SKIP = '.nsf-presence, [aria-hidden="true"]', VH = '.vh, .pc-vh';
  const NAV = 'nav, header, [role="navigation"], [role="banner"]';
  const NOTEXT = 'script, style, noscript, template, select, option, optgroup, datalist, textarea, title, desc';
  const LIVE = '[aria-live]:not([aria-live="off"]), [role="status"], [role="alert"], [role="log"], [role="marquee"], ' +
    '[role="timer"]';
""" + _SHARED_JS + r"""
  // ---- geometry: rectangles {l, t, r, b} in viewport coordinates ----
  const INF = {l: -Infinity, t: -Infinity, r: Infinity, b: Infinity};
  const meet = (a, b) => ({l: Math.max(a.l, b.l), t: Math.max(a.t, b.t), r: Math.min(a.r, b.r), b: Math.min(a.b, b.b)});
  const box = r => ({l: r.left, t: r.top, r: r.right, b: r.bottom});
  const big = q => q.r - q.l > 1 && q.b - q.t > 1;
  const SCREEN = {l: 0, t: 0, r: W, b: H};
  const firstScreen = q => big(meet(q, SCREEN));
  const page = name => { const s = getComputedStyle(root)[name]; return s !== 'visible' ? s : getComputedStyle(document.body)[name]; };
  const docW = /hidden|clip/.test(page('overflowX')) ? root.clientWidth : Math.max(root.scrollWidth, document.body.scrollWidth);
  const docH = /hidden|clip/.test(page('overflowY')) ? root.clientHeight : Math.max(root.scrollHeight, document.body.scrollHeight);
  const len = (v, whole) => v.endsWith('%') ? parseFloat(v) / 100 * whole : parseFloat(v) || 0;
  const ownClip = (e, cs) => {   // what e's own `clip` and `clip-path` (inset, or a circle or ellipse of 0) leave of it
    if (cs.display === 'contents') return INF;
    const r = e.getBoundingClientRect();
    let q = INF;
    const c = /^rect\(([^)]*)\)/.exec(/absolute|fixed/.test(cs.position) ? cs.clip || '' : '');
    if (c) {
      const [t, rr, bb, l] = c[1].split(/[\s,]+/), at = (v, from, edge) => v === 'auto' ? edge : from + parseFloat(v);
      q = meet(q, {l: at(l, r.left, r.left), t: at(t, r.top, r.top), r: at(rr, r.left, r.right), b: at(bb, r.top, r.bottom)});
    }
    const cp = cs.clipPath || '', ins = /^inset\(([^)]*)\)/.exec(cp);
    if (ins) {
      const [t, rr = t, bb = t, l = rr] = ins[1].split(/\s+round\s+/)[0].trim().split(/\s+/);
      q = meet(q, {l: r.left + len(l, r.width), t: r.top + len(t, r.height), r: r.right - len(rr, r.width),
                   b: r.bottom - len(bb, r.height)});
    } else if (/^(circle|ellipse)\(0(px|%)?[\s)]/.test(cp)) q = {l: 0, t: 0, r: 0, b: 0};
    return q;
  };
  const holder = (e, cs) => {   // the element whose overflow can cut e
    if (!(e instanceof HTMLElement)) return e.parentElement;
    if (cs.position === 'fixed') return null;
    return cs.position === 'absolute' ? e.offsetParent : e.parentElement;
  };
  // mode 0: what scrolling can reach (only hidden or clipped overflow cuts, and a scroller's contents are judged
  // inside the scroller); mode 1: as it stands (scrollers cut too)
  const scrolls = cs => /auto|scroll/.test(cs.overflowX) || /auto|scroll/.test(cs.overflowY);
  const outer = e => e === document.body || e === root || getComputedStyle(e).display === 'contents';
  const memos = [new Map(), new Map()];
  const region = (e, mode) => {   // where e itself can show
    if (memos[mode].has(e)) return memos[mode].get(e);
    const cs = getComputedStyle(e), h = holder(e, cs);
    const q = meet(h && h !== document.body && h !== root ? inner(h, mode) : INF, ownClip(e, cs));
    memos[mode].set(e, q); return q;
  };
  const inner = (e, mode) => {   // where e's contents (its text and children) can show
    if (outer(e)) return region(e, mode);
    const cs = getComputedStyle(e);
    let q = mode === 0 && scrolls(cs) ? INF : region(e, mode);
    const cut = v => /hidden|clip/.test(v) || (mode === 1 && /auto|scroll/.test(v));
    const r = e.getBoundingClientRect(), html = e instanceof HTMLElement;
    const l = r.left + (html ? e.clientLeft : 0), t = r.top + (html ? e.clientTop : 0);
    if (cut(cs.overflowX)) q = meet(q, {l, t: -Infinity, r: l + (html ? e.clientWidth : r.width), b: Infinity});
    if (cut(cs.overflowY)) q = meet(q, {l: -Infinity, t, r: Infinity, b: t + (html ? e.clientHeight : r.height)});
    return q;
  };
  const scrollerOf = (e, own) => {   // the nearest scroller e (or, with own, e's contents) can be scrolled into view in
    for (let h = own ? e : holder(e, getComputedStyle(e)); h && h !== document.body && h !== root;
         h = holder(h, getComputedStyle(h)))
      if (!outer(h) && scrolls(getComputedStyle(h))) return h;
    return null;
  };
  const reach = (q, e, own) => {   // q, a part of e (or of e's contents), lies where scrolling can bring it
    if (!big(q)) return false;
    const s = scrollerOf(e, own);
    if (!s) return q.r + X > 0 && q.b + Y > 0 && q.l + X < docW && q.t + Y < docH;
    const r = s.getBoundingClientRect(), x = r.left + s.clientLeft - s.scrollLeft, y = r.top + s.clientTop - s.scrollTop;
    return q.r > x && q.b > y && q.l < x + s.scrollWidth && q.t < y + s.scrollHeight && !look(s);
  };
  const boxOf = e => { while (e && getComputedStyle(e).display === 'contents') e = e.parentElement; return e; };

  // ---- seeing: '' when an element shows and can be reached; otherwise why not ----
  const looks = new Map();
  const look = e => {
    if (looks.has(e)) return looks.get(e);
    let why = '';
    if (e.closest(SKIP)) why = 'excluded';
    else if (!e.checkVisibility() || !e.checkVisibility({visibilityProperty: true})) why = 'hidden';
    else if (!e.checkVisibility({opacityProperty: true})) why = 'opacity 0';
    else if (e.closest(VH)) why = 'visually hidden class';
    else {
      const q = meet(box(e.getBoundingClientRect()), region(e, 0));
      why = !big(q) ? 'clipped to 1 px or less' : !reach(q, e) ? 'off screen' : '';
    }
    looks.set(e, why); return why;
  };
  const backs = new Map();
  const blend = (top, under) => [0, 1, 2].map(i => top[i] * top[3] + under[i] * (1 - top[3])).concat(1);
  const backdrop = e => {   // the opaque colour behind e's contents, or null when an image or gradient is part of it
    if (!e) return matchMedia('(prefers-color-scheme: dark)').matches ? [18, 18, 18, 1] : [255, 255, 255, 1];
    if (backs.has(e)) return backs.get(e);
    const cs = getComputedStyle(e), under = backdrop(e.parentElement), c = rgba(cs.backgroundColor);
    const v = cs.backgroundImage !== 'none' ? null : c[3] === 0 ? under : under && blend(c, under);
    backs.set(e, v); return v;
  };
  const lum = c => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
  const lin = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const faint = p => {   // why p's own text cannot be seen against what is behind it, or ''
    const cs = getComputedStyle(p);
    let s = cs.webkitTextFillColor || cs.color;
    if (p instanceof SVGElement) { if (/^url/.test(cs.fill)) return ''; s = cs.fill; }
    const c = rgba(s);
    if (c[3] === 0) {
      for (let a = p; a; a = a.parentElement) if (getComputedStyle(a).backgroundClip === 'text') return '';
      return parseFloat(cs.webkitTextStrokeWidth) > 0 ? '' : 'transparent text';
    }
    const bg = backdrop(p);
    return bg && ratio(blend(c, bg), bg) < 1.1 ? 'same colour as its background' : '';
  };

  // ---- (c) containers by role and visible boundary ----
  const named = e => ['aria-label', 'aria-labelledby', 'title'].some(a => (e.getAttribute(a) || '').trim());
  const SECTIONING = 'article, aside, main, nav, section, [role="article"], [role="complementary"], [role="main"], ' +
    '[role="navigation"], [role="region"]';
  const roleOf = e => {
    const own = (e.getAttribute('role') || '').trim().split(/\s+/)[0];
    if (own) return own;
    switch (e.tagName) {
      case 'ARTICLE': return 'article';
      case 'ASIDE': return 'complementary';
      case 'NAV': return 'navigation';
      case 'MAIN': return 'main';
      case 'SEARCH': return 'search';
      case 'FIELDSET': case 'DETAILS': case 'OPTGROUP': case 'ADDRESS': return 'group';
      case 'HR': return 'separator';
      case 'SECTION': return named(e) ? 'region' : '';
      case 'FORM': return named(e) ? 'form' : '';
      case 'HEADER': return e.parentElement.closest(SECTIONING) ? '' : 'banner';
      case 'FOOTER': return e.parentElement.closest(SECTIONING) ? '' : 'contentinfo';
    }
    return '';
  };
  const GROUPING = /^(article|region|group|complementary|form|banner|contentinfo|main|navigation|search|separator)$/;
  const edge = cs => SIDES.some(s => !/^(none|hidden)$/.test(cs['border' + s + 'Style']) &&
    parseFloat(cs['border' + s + 'Width']) >= 1 && rgba(cs['border' + s + 'Color'])[3] > 0);
  const container = (e, cs) => {
    if (GROUPING.test(roleOf(e))) return true;
    if (/^(inline|contents)$/.test(cs.display)) return false;
    if (edge(cs) || cs.boxShadow !== 'none' || cs.backgroundImage !== 'none') return true;
    const c = rgba(cs.backgroundColor);
    if (c[3] === 0) return false;
    const under = backdrop(e.parentElement);
    return !under || blend(c, under).some((v, i) => Math.abs(v - under[i]) >= 2);
  };

  // ---- (a)-(f), counted (i) on the first screen and (ii) over the whole idle document ----
  const tally = () => ({a_navigation: 0, b_controls: 0, c_containers: 0, d_headings: 0, e_words: 0, f_coloured: 0});
  const one = tally(), all = tally();
  const add = (key, q) => { all[key]++; if (firstScreen(q)) one[key]++; };
  for (const e of document.body.querySelectorAll('*')) {
    if (look(e)) continue;
    const cs = getComputedStyle(e), q = meet(box(e.getBoundingClientRect()), region(e, 1));
    if (e.matches(CONTROL)) add(e.closest(NAV) ? 'a_navigation' : 'b_controls', q);
    else if (/^H[1-6]$/.test(e.tagName) || e.getAttribute('role') === 'heading') add('d_headings', q);
    else if (container(e, cs)) add('c_containers', q);
    if (colourOf(e, cs)) add('f_coloured', q);
  }

  // ---- (e) and (g): every word, either seen or visually hidden ----
  const words = s => [...s.matchAll(/\S+/g)].filter(m => /[\p{L}\p{N}]/u.test(m[0]));
  const clip = s => { s = s.replace(/\s+/g, ' ').trim(); return s.length > 80 ? s.slice(0, 79) + '…' : s; };
  const where = e => {
    if (e.id) return '#' + e.id;
    const a = e.parentElement && e.parentElement.closest('[id]');
    return (a && a !== document.body ? '#' + a.id + ' ' : '') + label(e);
  };
  const ids = (...es) => [...new Set(es.filter(e => e && e.id).map(e => e.id))];
  const kindOf = e => {   // what a visually hidden text is for, and the ids an inventory row may name it by
    const link = e.closest('a[href^="#"]');
    const target = link && document.getElementById(decodeURIComponent(link.getAttribute('href').slice(1)));
    if (target && target.matches('main, [role="main"]')) return ['skip link', ids(link, target)];
    const live = e.closest(LIVE);
    if (live) return ['live region', ids(live, e)];
    const ctl = e.closest(CONTROL);
    if (ctl && !look(ctl)) return ['name of a visible element', ids(ctl.id ? ctl : ctl.closest('[id]'), e)];
    const lab = e.closest('label');
    const labelled = lab && lab.control;
    if (labelled && !look(labelled)) return ['name of a visible element', ids(labelled.id ? labelled : labelled.closest('[id]'), lab, e)];
    for (let a = e; a && a !== document.body; a = a.parentElement) {
      if (!a.id) continue;
      const user = document.querySelector('[aria-labelledby~="' + CSS.escape(a.id) + '"]');
      if (user && !look(user)) return ['name of a visible element', ids(user, a)];
    }
    const head = e.closest('h1, h2, h3, h4, h5, h6, [role="heading"]');
    if (head) return ['heading', ids(head, e)];
    return ['other', ids(e.closest('[id]'))];
  };
  const hiddenText = new Map(), range = document.createRange();
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const p = n.parentElement, host = p && boxOf(p);
    if (!host || p.closest(NOTEXT) || p.closest(SKIP)) continue;
    const seen = look(host);
    if (seen === 'hidden' || seen === 'excluded') continue;   // hidden from everyone: `hidden` words are counted below
    const why = /^(opacity 0|visually hidden class)$/.test(seen) ? seen : faint(p);
    const q0 = inner(host, 0), q1 = inner(host, 1);
    for (const m of words(n.textContent)) {
      range.setStart(n, m.index); range.setEnd(n, m.index + m[0].length);
      const w = box(range.getBoundingClientRect()), q = meet(w, q0);
      const r = why || (!big(q) ? 'clipped to 1 px or less' : !reach(q, host, true) ? 'off screen' : '');
      if (!r) { all.e_words++; if (firstScreen(meet(w, q1))) one.e_words++; continue; }
      const item = hiddenText.get(p) || {where: where(p), reason: r, words: 0, text: '', node: p};
      item.words++; item.text += ' ' + m[0]; hiddenText.set(p, item);
    }
  }
  const visuallyHidden = [...hiddenText.values()].map(({node, ...item}) => {
    const [kind, keys] = kindOf(node);
    return {...item, text: clip(item.text), kind, keys};
  });

  // ---- `hidden` elements of the landing sections ----
  const scope = [...new Set([...document.querySelectorAll(landing)])].filter(s => !s.closest(SKIP) && s.checkVisibility());
  const inScope = e => scope.some(s => s.contains(e));
  const hiddenEls = [];
  for (const s of scope) for (const e of s.querySelectorAll('[hidden]')) {
    if (hiddenEls.includes(e) || e.closest(SKIP) || e.checkVisibility()) continue;
    const parent = e.parentElement, outer = parent.closest('[hidden]');
    if ((outer && s.contains(outer)) || !parent.checkVisibility()) continue;
    hiddenEls.push(e);
  }
  const hidden = hiddenEls.map(e => {   // its words, in parts by the ids between each text and e (an exemption is per part)
    const parts = new Map(), tw = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    for (let n = tw.nextNode(); n; n = tw.nextNode()) {
      const p = n.parentElement, ws = words(n.textContent).map(m => m[0]);
      if (p.closest(NOTEXT) || p.closest(SKIP) || !ws.length) continue;
      const chain = [];
      for (let a = p; a && a !== e.parentElement; a = a.parentElement) if (a.id) chain.push(a.id);
      const part = parts.get(chain.join(' ')) || {keys: chain, words: 0, text: ''};
      part.words += ws.length; part.text += ' ' + ws.join(' '); parts.set(chain.join(' '), part);
    }
    const all = [...parts.values()].map(part => ({...part, text: clip(part.text)}));
    return {where: where(e), words: all.reduce((t, part) => t + part.words, 0), parts: all};
  }).filter(item => item.words);

  // ---- (h): controls behind closed disclosures ----
  const nameOf = e => clip(e.getAttribute('aria-label') ||
    (e.getAttribute('aria-labelledby') || '').split(/\s+/).map(i => document.getElementById(i)?.textContent || '').join(' ') ||
    (e.labels && e.labels[0] ? e.labels[0].textContent : '') || e.textContent || e.value || e.title || '');
  const shut = new Map();
  for (const d of document.body.querySelectorAll('details:not([open])'))
    if (!d.closest(SKIP) && d.checkVisibility()) {
      const s = d.querySelector(':scope > summary');
      shut.set(d, {kind: 'details', where: where(d), name: s ? clip(s.textContent) : '', keys: ids(d, s)});
    }
  const opened = new Map();
  for (const c of document.body.querySelectorAll('[aria-controls], [popovertarget], [commandfor]')) {
    if (look(c)) continue;
    const refs = [c.getAttribute('aria-controls'), c.getAttribute('popovertarget'), c.getAttribute('commandfor')];
    for (const i of refs.join(' ').split(/\s+/).filter(Boolean)) opened.set(i, c);
  }
  for (const c of document.body.querySelectorAll('[aria-expanded="false"][aria-controls]')) {
    if (look(c)) continue;
    for (const i of c.getAttribute('aria-controls').split(/\s+/)) {
      const t = document.getElementById(i);
      if (t && !t.checkVisibility() && !shut.has(t))
        shut.set(t, {kind: 'collapsed', where: where(t), name: nameOf(c), keys: ids(t, c)});
    }
  }
  const POP = 'dialog, [role="dialog"], [role="alertdialog"], [role="menu"], [popover]';
  for (const t of document.body.querySelectorAll(POP)) {
    if (shut.has(t) || t.closest(SKIP) || t.checkVisibility() || !(inScope(t) || opened.has(t.id))) continue;
    const kind = t.matches('[role="menu"]') ? 'menu' : t.matches('[popover]') ? 'popover' : 'dialog';
    shut.set(t, {kind, where: where(t), name: nameOf(t), keys: ids(t, opened.get(t.id))});
  }
  for (const e of hiddenEls) if (!shut.has(e)) shut.set(e, {kind: 'hidden', where: where(e), name: '', keys: ids(e)});
  const closed = [];
  for (const c of document.body.querySelectorAll(CONTROL)) {
    if (c.closest(SKIP) || c.checkVisibility()) continue;
    const held = [...shut].filter(([d]) => d.contains(c)).map(([, info]) => info);
    if (held.length) closed.push({where: where(c), id: c.id, name: nameOf(c), in: held});
  }
  const sum = t => ({...t, sum_abcd: t.a_navigation + t.b_controls + t.c_containers + t.d_headings});
  return {first_screen: sum(one), document: sum(all), visually_hidden: visuallyHidden, hidden, closed};
}"""


def census(page) -> dict:
    """The idle census of what `page` shows now, method 1 (see the module docstring for what each count means)."""
    return page.evaluate(CENSUS_JS)


def inventory_rows(app: str, path: Path = INVENTORY) -> list:
    """The rows of the feature-parity inventory for one app (`console` or `pocket`)."""
    return [row for row in json.loads(Path(path).read_text())["destinations"] if row["app"] == app]


def _names(row) -> set:
    return set(row["controls"]) | ({row["current"]["section"]} if row["current"].get("section") else set())


def judge(raw: dict, rows) -> dict:
    """Method 2's counts from what CENSUS_TWO_JS found and the inventory rows of the page's app (see the docstring)."""
    rows = [(row, _names(row)) for row in rows]

    def allowed(item):
        if item["kind"] == "other":
            return None
        return next((row["id"] for row, names in rows if names & set(item["keys"])), None)

    conditional = [(row, names) for row, names in rows if row.get("shows") and row["shows"] != "always"]

    def exempt(part):
        return next((row["id"] for row, names in conditional if names & set(part["keys"])), None)

    def names_fold(row, names, control):
        return any(names & set(d["keys"]) or (d["name"] and f"'{d['name']}'" in (row.get("shows") or ""))
                   for d in control["in"])

    def holder(control):   # the row that lists the control and names its fold, itself or by a row of its section
        for row, names in rows:
            listed = control["id"] in row["controls"] if control["id"] else any(
                s.get("name") == control["name"] for s in row["scripted"])
            if listed and any(names_fold(other, other_names, control) for other, other_names in rows
                              if other is row or (row["current"].get("section") and
                                                  other["current"].get("section") == row["current"]["section"])):
                return row["id"]
        return None

    seen, listed_seen = [], []   # allowed and matched items are listed briefly: where, what, and the row
    for item in raw["visually_hidden"]:
        row = allowed(item)
        if row:
            listed_seen.append({"where": item["where"], "kind": item["kind"], "words": item["words"], "row": row})
        else:
            seen.append(item)
    in_hidden, shown_later = [], []
    for item in raw["hidden"]:   # a part's words are exempt when a row with a conditional `shows` names an id over them
        free = [(part, exempt(part)) for part in item["parts"]]
        later = [(part, row) for part, row in free if row]
        rest = [part for part, row in free if not row]
        if later:
            shown_later.append({"where": item["where"], "words": sum(p["words"] for p, _ in later),
                                "rows": sorted({row for _, row in later})})
        if rest:
            in_hidden.append({"where": item["where"], "words": sum(p["words"] for p in rest),
                              "text": " | ".join(p["text"] for p in rest)})
    matched, unmatched = [], []
    for control in raw["closed"]:
        row = holder(control)
        if row:
            matched.append({"where": control["where"], "id": control["id"], "row": row})
        else:
            unmatched.append(control)
    words = (lambda items: sum(i["words"] for i in items))
    g = {
        "words": words(raw["visually_hidden"]) + words(in_hidden),
        "allowed": words(listed_seen),
        "not_allowed": words(seen) + words(in_hidden),
        "visually_hidden": words(raw["visually_hidden"]),
        "in_hidden_elements": words(in_hidden),
        "exempt_by_shows": words(shown_later),
        "reported": seen + in_hidden,
        "allowed_items": listed_seen,
        "exempt_items": shown_later,
    }
    h = {"controls": len(raw["closed"]), "matched": len(matched), "unmatched": len(unmatched),
         "unmatched_items": unmatched, "matched_items": matched}
    return {"first_screen": raw["first_screen"], "document": raw["document"], "g_hidden_words": g,
            "h_closed_controls": h}


def census_two(page, rows=(), landing: str = "body") -> dict:
    """Method 2 of the census on what `page` shows now: counts (i) and (ii), (g) and (h), judged against `rows` (the
    inventory rows of the page's app); `landing` is a selector list of the landing view's sections."""
    return judge(page.evaluate(CENSUS_TWO_JS, landing), rows)
