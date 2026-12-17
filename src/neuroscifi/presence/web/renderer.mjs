// Presence renderer (docs/presence/PRESENCE_CORTEX_ARCHITECTURE.md): a fixed pool of SVG paths (one per slot, never
// re-created), colours by class (theme.css custom properties), one requestAnimationFrame chain at most, paused while
// the page is hidden or the element is off screen, and capped at LIFE.ambientFps while only the life layer moves.
import { SLOTS } from './contracts.mjs';
import { toPath } from './geometry.mjs';
import { LIFE } from './motion.mjs';
import { MOST_PATHS } from './stage.mjs';

const NS = 'http://www.w3.org/2000/svg';

export function createSvg(doc = document) {
  const svg = doc.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', '-6 -6 112 112');
  svg.setAttribute('class', 'pc-svg');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  return svg;
}

// A Renderer draws one SVG. A page may attach extra renderers to the same engine and frame loop (Player.add), e.g.
// the small status indicator: `keep` limits it to some slots (detail simplification) and `crop` frames the viewBox
// on them, following the moving geometry smoothly so the tiny figure stays legible without a hard cut.
// `halo`: the light of the entity on an interaction stage, a soft radial glow behind the figure whose strength and
// reach follow engine.glow() (the activity, the voice, real stage changes); theme.css shows it only on a stage.
const SPARKS = Object.freeze(['m2', 'm3', 'a2']), SKIN = new Set(['body', 'eyeL', 'eyeR', 'm4', ...SPARKS]);
// The five colours of the individual in their present shares, mixed in OKLab (so a mix stays clean) to one plain
// colour. Mixed here and not by CSS: a custom property that changes on every frame fills the browser's style cache.
const linear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4), coded = (c) => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);
export function labOf(hex) {
  const m = /^#([0-9a-f]{6})$/i.exec(String(hex ?? '').trim());
  if (!m) return null;
  const n = parseInt(m[1], 16), [r, g, b] = [n >> 16, (n >> 8) & 255, n & 255].map((v) => linear(v / 255));
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b), k = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b), s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [0.2104542553 * l + 0.793617785 * k - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * k + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * k - 0.808675766 * s];
}
// palette: { colour: its lab } (labOf of the theme's own values); null when the theme's values are not plain colours
export function mixOf(accent, palette) {
  let sum = 0; const o = [0, 0, 0];
  for (const a of Object.keys(accent)) { const w = Math.max(0, accent[a]); if (w < 0.01) continue; if (!palette?.[a]) return null; sum += w; for (let i = 0; i < 3; i++) o[i] += w * palette[a][i]; }
  if (!sum) return null;
  const [L, A, B] = o.map((v) => v / sum), l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3, k = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3, s = (L - 0.0894841775 * A - 1.291485548 * B) ** 3;
  return '#' + [4.0767416621 * l - 3.3077115913 * k + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * k - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * k + 1.707614701 * s]
    .map((v) => Math.round(255 * Math.min(1, Math.max(0, coded(Math.max(0, v))))).toString(16).padStart(2, '0')).join('');
}
const COLOURS = Object.freeze(['purple', 'blue', 'mint', 'yellow', 'pink']);
let haloId = 0;
export class Renderer {
  constructor(svg, { keep = null, keepWithoutEyes = keep, crop = false, halo = false } = {}) {
    this.svg = svg;
    this.keep = keep ? new Set(keep) : null;
    this.keepWithoutEyes = keepWithoutEyes ? new Set(keepWithoutEyes) : null;
    this.crop = crop;
    this.vb = null;
    this.halo = null; this.drawn = {}; this.faint = {}; this.palette = null;      // what the living body last wrote
    if (halo) {
      const doc = svg.ownerDocument, id = `pc-halo-${++haloId}`;
      const defs = doc.createElementNS(NS, 'defs'), grad = doc.createElementNS(NS, 'radialGradient');
      grad.setAttribute('id', id);
      for (const [offset, cls] of [['0', 'pc-halo-0'], ['0.55', 'pc-halo-1'], ['1', 'pc-halo-2']]) {
        const stop = doc.createElementNS(NS, 'stop');
        stop.setAttribute('offset', offset);
        stop.setAttribute('class', cls);
        grad.append(stop);
      }
      defs.append(grad);
      this.halo = doc.createElementNS(NS, 'circle');
      this.halo.setAttribute('class', 'pc-halo');
      this.halo.setAttribute('cx', '50');
      this.halo.setAttribute('cy', '50');
      this.halo.setAttribute('r', '56');
      this.halo.setAttribute('fill', `url(#${id})`);
      this.haloAt = -1;
      svg.append(defs, this.halo);
    }
    this.figure = svg.ownerDocument.createElementNS(NS, 'g');
    this.figure.setAttribute('class', 'pc-figure');
    this.paths = new Map();
    this.cls = new Map();
    for (const name of SLOTS) {
      const path = svg.ownerDocument.createElementNS(NS, 'path');
      path.setAttribute('data-slot', name);
      path.setAttribute('class', 'pc-off');
      this.figure.append(path);
      this.paths.set(name, path);
      this.cls.set(name, 'pc-off');
    }
    svg.append(this.figure);
    // the things it makes: a fixed pool too, in front of the body; a view that keeps only some slots has none
    this.things = [];
    if (!keep) {
      const group = svg.ownerDocument.createElementNS(NS, 'g');
      group.setAttribute('class', 'pc-things');
      for (let i = 0; i < MOST_PATHS; i++) { const path = svg.ownerDocument.createElementNS(NS, 'path'); path.setAttribute('class', 'pc-off'); group.append(path); this.things.push({ path, cls: 'pc-off', d: '', o: '' }); }
      svg.append(group);
    }
  }

  // What stage.mjs says is there this moment, back to front: form, colour by class, and how far it has come in.
  show(list) {
    this.things.forEach((q, i) => {
      const t = list?.[i], cls = t && t.alpha > 0.02 ? `pc-thing${t.line ? ' pc-line' : ''}${t.hollow ? ' pc-hollow' : ''}${t.full ? ' pc-full' : ''}${t.quiet ? ' pc-quiet' : ''}${t.role ? ` pc-lit pc-e-${t.role}` : ''}` : 'pc-off';
      if (q.cls !== cls) { q.cls = cls; q.path.setAttribute('class', cls); }
      if (cls === 'pc-off') return;
      if (q.d !== t.d) { q.d = t.d; q.path.setAttribute('d', t.d); }
      const o = t.alpha < 0.995 ? t.alpha.toFixed(2) : ''; if (q.o !== o) { q.o = o; if (o) q.path.setAttribute('opacity', o); else q.path.removeAttribute('opacity'); }
    });
  }

  // The slots a view limited by `keep` draws: the scene's indicator marks when it names them (an activity scene: its
  // object, as the indicator has always drawn it), else body and eyes, or a scene without eyes its first marks.
  keeping(scene) {
    if (!this.keep) return null;
    const ind = scene?.indicator;
    if (Array.isArray(ind) && ind.length) {
      if (this.indFor !== ind) { this.indFor = ind; this.indSet = new Set(ind); }
      return this.indSet;
    }
    return scene?.slots?.eyeL || !scene ? this.keep : this.keepWithoutEyes;
  }
  // A cropped view of a scene's indicator marks draws them at today's size (1 / indicatorScale; the crop frames them),
  // so the stroke keeps today's proportion to the object.
  zoom(scene) {
    const k = this.crop && Array.isArray(scene?.indicator) && scene.indicator.length ? scene.indicatorScale : null;
    return Number.isFinite(k) && k > 0 ? 1 / k : 1;
  }

  mark(name, cls) { if (this.cls.get(name) !== cls) { this.paths.get(name).setAttribute('class', cls); this.cls.set(name, cls); } }

  // The living body (organism.mjs draw): the same pool of paths, its outline in the body's slot, the eyes in theirs,
  // the fine line of denser matter in m4 and the three strokes of colour in m2, m3 and a2.
  wear(skin) {
    const put = (name, cls, d, opacity = 1) => {
      const path = this.paths.get(name), show = !!d && opacity > 0.02;
      this.mark(name, show ? cls : 'pc-off');
      if (!show) return;
      if (this.drawn[name] !== d) { this.drawn[name] = d; path.setAttribute('d', d); }
      if (path.hasAttribute('opacity')) path.removeAttribute('opacity');
      const o = opacity < 0.995 ? opacity.toFixed(2) : '';      // the line's own, which needs no layer to paint
      if ((this.faint[name] ?? '') !== o) { this.faint[name] = o; if (o) path.setAttribute('stroke-opacity', o); else path.removeAttribute('stroke-opacity'); }
    };
    put('body', `pc-t-${skin.tone} pc-w-bold pc-matter`, skin.body);
    for (const eye of ['eyeL', 'eyeR']) put(eye, `pc-t-${skin.tone} pc-w-${skin.shut ? 'fine' : 'bold'}`, skin[eye]);
    put('m4', 'pc-t-secondary pc-w-fine', skin.inner, skin.innerShow);
    SPARKS.forEach((name, i) => put(name, 'pc-t-mix pc-w-bold', skin.sparks[i], skin.sparkShow));
    const now = performance.now();
    if (!(now - this.looked < 1000)) {     // the theme may have changed: its own colours, read once a second
      this.looked = now;
      const css = getComputedStyle(this.svg), raw = COLOURS.map((c) => css.getPropertyValue(`--pc-${c}`)), key = raw.join();
      if (key !== this.theme) { this.theme = key; this.worn = null; this.palette = Object.fromEntries(COLOURS.map((c, i) => [c, labOf(raw[i])])); }
    }
    const key = Object.values(skin.accent).map((v) => Math.round(v * 50)).join();
    if (key !== this.worn) { this.worn = key; const mix = mixOf(skin.accent, this.palette); for (const name of SPARKS) { const p = this.paths.get(name); if (mix) p.setAttribute('stroke', mix); else p.removeAttribute('stroke'); } }
  }
  bare() { this.worn = null; this.drawn = {}; this.faint = {}; for (const name of SKIN) for (const a of ['opacity', 'stroke-opacity', 'stroke']) this.paths.get(name).removeAttribute(a); }

  // Draw engine positions (or, for a static scene, its resampled targets).
  draw(engine, { snap = true } = {}) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    const keep = this.keeping(engine.scene), f = this.zoom(engine.scene), skin = this.keep ? null : engine.skin;
    if (skin) this.wear(skin); else if (this.worn) this.bare();
    if (this.things.length) this.show(skin?.things ?? null);
    for (const [name, s] of engine.slots) {
      const path = this.paths.get(name);
      if (skin && !skin.signs.includes(name)) { if (!SKIN.has(name)) this.mark(name, 'pc-off'); continue; }
      const visible = s.pos && s.opacity > 0.02 && (!keep || keep.has(name));
      const v = visible ? engine.view(s) : null, p = v && f !== 1 ? v.map((c) => c * f) : v;
      if (visible && this.crop) {
        for (let i = 0; i < p.length; i += 2) {
          const x = p[i], y = p[i + 1];
          if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
        }
      }
      const cls = visible ? `pc-t-${s.tone} pc-w-${s.width}${s.fill ? ' pc-fill' : ''}${s.dash ? ' pc-dash' : ''}` : 'pc-off';
      this.mark(name, cls);
      if (!visible) continue;
      path.setAttribute('d', toPath(p, s.closed));
      if (s.opacity < 0.995) path.setAttribute('opacity', s.opacity.toFixed(3));
      else if (path.hasAttribute('opacity')) path.removeAttribute('opacity');
    }
    if (this.crop && x1 > x0) {
      const side = Math.max(x1 - x0, y1 - y0) + 8, want = [(x0 + x1) / 2 - side / 2, (y0 + y1) / 2 - side / 2, side];
      this.vb = !this.vb || snap ? want : this.vb.map((v, i) => v + (want[i] - v) * 0.18);
      this.svg.setAttribute('viewBox', `${this.vb[0].toFixed(2)} ${this.vb[1].toFixed(2)} ${this.vb[2].toFixed(2)} ${this.vb[2].toFixed(2)}`);
    }
    if (this.halo) {
      const g = Math.round(engine.glow() * 400) / 400;
      if (g !== this.haloAt) {
        this.haloAt = g;
        // by style, not by attribute: nothing is laid out again for a light that breathes
        this.halo.style.transform = `scale(${((46 + 10 * g) / 56).toFixed(4)})`;   // radius <= 56: inside the viewBox
        this.halo.style.opacity = (0.35 + 0.65 * g).toFixed(3);
      }
    }
  }
}

// The frame loop. stats are read by the e2e tests and PERFORMANCE_RESULTS.md (frame pacing, scripting per frame).
export class Player {
  constructor(engine, renderer, { fpsCap = 0 } = {}) {
    this.engine = engine;
    this.renderer = renderer;
    this.renderers = [renderer];   // one frame loop draws every view of the presence on the page
    this.raf = 0;
    this.visible = true;
    this.onscreen = true;
    this.fpsCap = fpsCap;
    this.living = null;      // the living body (living.mjs), advanced by this loop before every drawing
    this.lastTs = null;
    this.lastDraw = 0;
    this.mode = 'physics';   // what moved last frame: physics (display rate), responsive (60 fps cap), ambient (30)
    this.stats = { frames: 0, ambientFrames: 0, loopStarts: 0, running: false, settled: false, intervals: [], scriptMs: [],
      maxConcurrentLoops: 0 };
    this.tick = this.tick.bind(this);
  }

  get active() { return this.visible && this.onscreen; }

  start() {
    if (this.raf || !this.active) return;
    if (this.engine.reduced) { this.renderOnce(); return; }
    this.engine.rest?.();   // impulses that arrived while the loop was paused belong to a moment nobody saw
    this.mode = 'physics';
    this.lastTs = null;
    this.stats.loopStarts++;
    this.stats.running = true;
    this.stats.maxConcurrentLoops = Math.max(this.stats.maxConcurrentLoops, 1);
    this.raf = requestAnimationFrame(this.tick);
  }

  stop() {
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
    this.stats.running = false;
  }

  add(renderer) { this.renderers.push(renderer); renderer.draw(this.engine); }

  draw(snap) { for (const r of this.renderers) r.draw(this.engine, { snap }); }

  renderOnce() {
    this.engine.skin = null;   // without motion the drawn scenes carry the state (reduced motion)
    this.engine.step(1, performance.now() / 1000);
    this.draw(true);
  }

  tick(ts) {
    this.raf = 0;
    if (!this.active) { this.stats.running = false; return; }
    const lim = this.mode === 'ambient' ? (this.engine.skin && !this.living?.slow ? LIFE.responsiveFps : LIFE.ambientFps) : this.mode === 'responsive' ? LIFE.responsiveFps : 0;
    const cap = lim ? Math.min(this.fpsCap || lim, lim) : this.fpsCap;
    if (cap && this.lastTs !== null && ts - this.lastDraw < 1000 / cap - 1) {
      this.raf = requestAnimationFrame(this.tick);
      return;
    }
    const t0 = performance.now();
    const dt = this.lastTs === null ? 1 / 60 : Math.min(0.05, (ts - this.lastTs) / 1000);
    if (this.lastTs !== null) push(this.stats.intervals, ts - this.lastTs);
    this.lastTs = ts;
    this.lastDraw = ts;
    const settling = this.engine.step(dt, ts / 1000), skin = this.living?.on === true;
    // while the body is worn, the drawn scene under it needs no frames of its own, unless a sign is being drawn
    const lively = skin && this.living.frame(dt), moving = settling && !(skin && !this.engine.skin?.signs.length);
    this.draw(false);
    this.stats.frames++;
    if (this.mode === 'ambient') this.stats.ambientFrames++;
    push(this.stats.scriptMs, performance.now() - t0);
    this.mode = moving ? 'physics' : this.engine.excited || lively ? 'responsive' : 'ambient';
    this.stats.settled = !moving;
    if (moving || this.engine.alive) this.raf = requestAnimationFrame(this.tick);
    else this.stats.running = false;
  }

  setVisible(visible, onscreen = this.onscreen) {
    this.visible = visible;
    this.onscreen = onscreen;
    if (this.active) this.start(); else this.stop();
  }
}

function push(list, value) { list.push(value); if (list.length > 600) list.shift(); }
