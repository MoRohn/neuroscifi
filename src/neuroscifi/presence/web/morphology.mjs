// Geometry of the living body (docs/presence/MORPHOGENESIS.md §Geometry): seeded noise, a divergence-free flow, an
// implicit surface made of soft cells, and its outline as closed loops. A pure module: no clock, no DOM, no
// Math.random; the same inputs give the same numbers, which is what makes a recorded sequence replay exactly.

export const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
export const lerp = (a, b, t) => a + (b - a) * t;
export const finite = (v, fallback = 0) => (Number.isFinite(v) ? v : fallback);
// the share of a gap closed in dt seconds at `rate` per second, the same over one step or many
export const ease = (dt, rate) => 1 - Math.exp(-dt * rate);
export const smooth = (t) => { const u = clamp(t, 0, 1); return u * u * (3 - 2 * u); };

// ---- seeded numbers ------------------------------------------------------------------------------------------------
export function hash(text) {   // FNV-1a, 32 bits
  let h = 0x811c9dc5;
  for (const ch of String(text)) { h ^= ch.codePointAt(0); h = Math.imul(h, 0x01000193); }
  return h >>> 0;
}
export function rng(seed) {    // mulberry32; its whole state is one integer, so it can be kept and restored
  let s = seed >>> 0;
  const next = () => { s = (s + 0x6d2b79f5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  return Object.assign(next, { state: () => s });
}

// Value noise in three dimensions with quintic fades (smooth second derivative), in -1..1.
const corner = (x, y, z, seed) => {
  let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(z, 1440662683) ^ seed;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 2147483648 - 1;
};
const fade = (t) => t * t * t * (t * (t * 6 - 15) + 10);
export function noise(x, y, z, seed = 0) {
  const x0 = Math.floor(x), y0 = Math.floor(y), z0 = Math.floor(z), u = fade(x - x0), v = fade(y - y0), w = fade(z - z0);
  const c = (i, j, k) => corner(x0 + i, y0 + j, z0 + k, seed);
  const plane = (k) => lerp(lerp(c(0, 0, k), c(1, 0, k), u), lerp(c(0, 1, k), c(1, 1, k), u), v);
  return lerp(plane(0), plane(1), w);
}
// Two octaves: a slow one that steers and a faster one that keeps it from being recognised.
export const drift = (t, channel, seed) => 0.72 * noise(t, channel * 7.31, 0.5, seed) + 0.28 * noise(t * 2.17 + 40, channel * 7.31, 9.5, seed);

// The curl of a moving potential: a flow without sources or sinks, so it stirs the body and never gathers it.
export function curl(x, y, t, scale, seed, out) {
  const e = 0.08, px = x / scale, py = y / scale;
  out[0] = (noise(px, py + e, t, seed) - noise(px, py - e, t, seed)) / (2 * e);
  out[1] = -(noise(px + e, py, t, seed) - noise(px - e, py, t, seed)) / (2 * e);
  return out;
}

// ---- the implicit surface ------------------------------------------------------------------------------------------
// Each cell is a soft bump of finite reach (REACH radii); the body is where the sum is above ISO. One cell alone is
// drawn at its own radius, two that come near each other grow a neck and become one, and a neck stretched too far
// pinches: merging and separating are not events anyone starts, they follow from where the matter is.
export const REACH = 2.55;
export const ISO = (1 - 1 / (REACH * REACH)) ** 3;
// cells: Float64Array of [x, y, r] per cell, n of them.
export function fieldAt(cells, n, x, y) {
  let f = 0;
  for (let i = 0; i < n; i++) {
    const r = cells[3 * i + 2], R2 = r * r * REACH * REACH, dx = x - cells[3 * i], dy = y - cells[3 * i + 1], d2 = dx * dx + dy * dy;
    if (d2 < R2) { const q = 1 - d2 / R2; f += q * q * q; }
  }
  return f;
}
// A limb (stage.mjs): matter drawn out along a line, [x, y, r] for each of its points. Its field is that of the nearest
// place on the line, so it keeps its own thickness however its points lie, and runs into the body without a seam.
export function limbAt(l, x, y) {
  let best = 0;
  for (let i = 0; i + 5 < l.length; i += 3) {
    const ax = l[i], ay = l[i + 1], bx = l[i + 3] - ax, by = l[i + 4] - ay, m = bx * bx + by * by, t = m > 1e-9 ? clamp(((x - ax) * bx + (y - ay) * by) / m, 0, 1) : 0;
    const r = lerp(l[i + 2], l[i + 5], t), R2 = r * r * REACH * REACH, dx = x - ax - t * bx, dy = y - ay - t * by, q = 1 - (dx * dx + dy * dy) / (R2 || 1e-9);
    if (q > best) best = q;
  }
  return best * best * best;
}
// Field and gradient: out = [f, gx, gy].
export function gradAt(cells, n, x, y, out) {
  let f = 0, gx = 0, gy = 0;
  for (let i = 0; i < n; i++) {
    const r = cells[3 * i + 2], R2 = r * r * REACH * REACH, dx = x - cells[3 * i], dy = y - cells[3 * i + 1], d2 = dx * dx + dy * dy;
    if (d2 < R2) { const q = 1 - d2 / R2; f += q * q * q; const g = (-6 * q * q) / R2; gx += g * dx; gy += g * dy; }
  }
  out[0] = f; out[1] = gx; out[2] = gy;
  return out;
}

// The area of the body, by counting a coarse grid with a soft edge (so it changes smoothly as the body moves).
export function areaOf(cells, n, step = 4) {
  const b = bounds(cells, n);
  let a = 0;
  for (let y = b[1]; y <= b[3]; y += step) for (let x = b[0]; x <= b[2]; x += step) a += clamp((fieldAt(cells, n, x, y) - ISO) * 2.2 + 0.5, 0, 1);
  return a * step * step;
}
export function bounds(cells, n) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i < n; i++) {
    const r = cells[3 * i + 2] * 1.7, x = cells[3 * i], y = cells[3 * i + 1];
    if (x - r < x0) x0 = x - r; if (x + r > x1) x1 = x + r; if (y - r < y0) y0 = y - r; if (y + r > y1) y1 = y + r;
  }
  return [x0, y0, x1, y1];
}

// Marching squares over a cached grid, each crossing put on the surface by one secant step, linked into closed loops.
// `level` is the field value drawn; `mask(x, y)` is a share of the field, 0..1 (the inner line keeps clear of the eyes).
// Its buffers are kept from frame to frame, so drawing leaves next to nothing behind for the browser to clean up.
const MAX_SIDE = 96, NODES = (MAX_SIDE + 1) ** 2;
export class Contour {
  constructor() {
    this.grid = new Float64Array(NODES); this.at = new Float64Array(4 * NODES);   // per edge: its crossing's x and y
    this.seen = new Int32Array(2 * NODES); this.next = new Int32Array(2 * NODES).fill(-1); this.order = new Int32Array(2 * NODES); this.turn = 0;
  }

  loops(cells, n, { step = 2.4, level = ISO, mask = null, least = 10, limbs = null } = {}) {
    if (!n) return [];
    const b = bounds(cells, n);
    if (limbs) for (const l of limbs) for (let i = 0; i < l.length; i += 3) { const r = l[i + 2] * 1.7; b[0] = Math.min(b[0], l[i] - r); b[1] = Math.min(b[1], l[i + 1] - r); b[2] = Math.max(b[2], l[i] + r); b[3] = Math.max(b[3], l[i + 1] + r); }
    if (!b.every(Number.isFinite)) return [];
    const h = Math.max(step, (b[2] - b[0]) / (MAX_SIDE - 3), (b[3] - b[1]) / (MAX_SIDE - 3));
    // the grid stays put in space, so a moving body is sampled by a still ruler and its edge does not shimmer
    const ox = Math.floor(b[0] / h) * h - h, oy = Math.floor(b[1] / h) * h - h;
    const w = Math.min(MAX_SIDE, Math.ceil((b[2] - ox) / h) + 1), H = Math.min(MAX_SIDE, Math.ceil((b[3] - oy) / h) + 1), W = w + 1, g = this.grid;
    const whole = limbs?.length ? (x, y) => limbs.reduce((f, l) => f + limbAt(l, x, y), fieldAt(cells, n, x, y)) : (x, y) => fieldAt(cells, n, x, y);
    const at = mask ? (x, y) => whole(x, y) * mask(x, y) : whole;
    // every cell adds itself to the nodes it reaches, and only to those
    g.fill(0, 0, W * (H + 1));
    for (let c = 0; c < n; c++) {
      const cx = cells[3 * c], cy = cells[3 * c + 1], reach = Math.abs(cells[3 * c + 2]) * REACH, R2 = cells[3 * c + 2] * cells[3 * c + 2] * REACH * REACH;
      const i0 = Math.max(1, Math.floor((cx - reach - ox) / h)), i1 = Math.min(w - 1, Math.ceil((cx + reach - ox) / h)), j1 = Math.min(H - 1, Math.ceil((cy + reach - oy) / h));
      for (let j = Math.max(1, Math.floor((cy - reach - oy) / h)); j <= j1; j++) {
        const dy = oy + j * h - cy, dy2 = dy * dy;
        for (let i = i0; i <= i1; i++) { const dx = ox + i * h - cx, d2 = dx * dx + dy2; if (d2 < R2) { const q = 1 - d2 / R2; g[j * W + i] += q * q * q; } }
      }
    }
    if (limbs) for (const l of limbs) {
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (let i = 0; i < l.length; i += 3) { const r = l[i + 2] * REACH; x0 = Math.min(x0, l[i] - r); y0 = Math.min(y0, l[i + 1] - r); x1 = Math.max(x1, l[i] + r); y1 = Math.max(y1, l[i + 1] + r); }
      for (let j = Math.max(1, Math.floor((y0 - oy) / h)); j <= Math.min(H - 1, Math.ceil((y1 - oy) / h)); j++) for (let i = Math.max(1, Math.floor((x0 - ox) / h)); i <= Math.min(w - 1, Math.ceil((x1 - ox) / h)); i++) g[j * W + i] += limbAt(l, ox + i * h, oy + j * h);
    }
    for (let j = 0; j <= H; j++) for (let i = 0; i <= w; i++) {
      const k = j * W + i;
      g[k] = (i === 0 || j === 0 || i === w || j === H) ? -level : (mask && g[k] > 0 ? g[k] * mask(ox + i * h, oy + j * h) : g[k]) - level;
    }
    // an edge is named by its lower-left node and its direction (even: along x, odd: along y); next links edges
    const P = this.at, seen = this.seen, next = this.next, order = this.order;
    let links = 0;
    if (++this.turn > 2e9) { this.turn = 1; seen.fill(0); }
    const turn = this.turn;
    const cross = (key, i, j, di, dj) => {
      if (seen[key] === turn) return key;
      const a = g[j * W + i], c = g[(j + dj) * W + i + di];
      let t = a / (a - c);
      if (a > -level && c > -level) {   // one secant step on the true field
        const m = at(ox + (i + di * t) * h, oy + (j + dj * t) * h) - level;
        const t2 = (m > 0) === (a > 0) ? t + ((1 - t) * m) / (m - c) : t * (a / (a - m));
        if (Number.isFinite(t2)) t = clamp(t2, 0, 1);
      }
      seen[key] = turn; P[2 * key] = ox + (i + di * t) * h; P[2 * key + 1] = oy + (j + dj * t) * h;
      return key;
    };
    const link = (p, q) => { if (next[p] < 0) order[links++] = p; next[p] = q; };   // the inside is kept on one side, so every loop runs one way
    for (let j = 0; j < H; j++) for (let i = 0; i < w; i++) {
      const a = g[j * W + i] > 0, bb = g[j * W + i + 1] > 0, c = g[(j + 1) * W + i + 1] > 0, d = g[(j + 1) * W + i] > 0;
      const k = (a ? 1 : 0) | (bb ? 2 : 0) | (c ? 4 : 0) | (d ? 8 : 0);
      if (k === 0 || k === 15) continue;
      const T = () => cross(2 * (j * W + i), i, j, 1, 0), B = () => cross(2 * ((j + 1) * W + i), i, j + 1, 1, 0);
      const L = () => cross(2 * (j * W + i) + 1, i, j, 0, 1), R = () => cross(2 * (j * W + i + 1) + 1, i + 1, j, 0, 1);
      switch (k) {
        case 1: link(L(), T()); break; case 2: link(T(), R()); break; case 3: link(L(), R()); break;
        case 4: link(R(), B()); break; case 6: link(T(), B()); break; case 7: link(L(), B()); break;
        case 8: link(B(), L()); break; case 9: link(B(), T()); break; case 11: link(B(), R()); break;
        case 12: link(R(), L()); break; case 13: link(R(), T()); break; case 14: link(T(), L()); break;
        default: {   // two opposite corners: the middle says whether they are joined
          const joined = at(ox + (i + 0.5) * h, oy + (j + 0.5) * h) > level;
          if (k === 5) { if (joined) { link(L(), B()); link(R(), T()); } else { link(L(), T()); link(R(), B()); } }
          else if (joined) { link(T(), L()); link(B(), R()); } else { link(T(), R()); link(B(), L()); }
        }
      }
    }
    const out = [];
    for (let k = 0; k < links; k++) {
      if (next[order[k]] < 0) continue;
      const pts = [];
      for (let e = order[k]; next[e] >= 0;) { const to = next[e]; next[e] = -1; pts.push([P[2 * e], P[2 * e + 1]]); e = to; }
      if (pts.length < 4) continue;
      const area = signedArea(pts);
      if (Math.abs(area) >= least) out.push({ pts: even(pts, h * 0.95), area });
    }
    return out.sort((p, q) => Math.abs(q.area) - Math.abs(p.area));
  }
}
export function signedArea(pts) {
  let a = 0;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) a += pts[j][0] * pts[i][1] - pts[i][0] * pts[j][1];
  return a / 2;
}
// The loop walked at even steps: the crossings of a grid come in bunches, which a smooth pen would draw as dents.
export function even(pts, step) {
  const n = pts.length;
  let len = 0;
  for (let i = 0; i < n; i++) { const p = pts[i], q = pts[(i + 1) % n]; len += Math.hypot(q[0] - p[0], q[1] - p[1]); }
  const m = Math.max(8, Math.round(len / step)), d = len / m, out = [];
  let i = 0, at = 0, seg = Math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]);
  for (let k = 0; k < m; k++) {
    const want = k * d;
    while (at + seg < want && i < n - 1) { at += seg; i++; const p = pts[i], q = pts[(i + 1) % n]; seg = Math.hypot(q[0] - p[0], q[1] - p[1]); }
    const t = seg ? (want - at) / seg : 0, p = pts[i], q = pts[(i + 1) % n];
    out.push([p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t]);
  }
  return out;
}
// Loops as one smooth closed path (each point a control point, the pen passing the middles).
export function loopsPath(loops) {
  let d = '';
  for (const { pts } of loops) {
    const n = pts.length, mid = (i) => { const p = pts[(i + n) % n], q = pts[(i + 1) % n]; return `${((p[0] + q[0]) / 2).toFixed(2)} ${((p[1] + q[1]) / 2).toFixed(2)}`; };
    d += `M${mid(-1)}`;
    for (let i = 0; i < n; i++) d += `Q${pts[i][0].toFixed(2)} ${pts[i][1].toFixed(2)} ${mid(i)}`;
    d += 'Z';
  }
  return d;
}
