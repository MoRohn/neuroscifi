// Visual metaphor planner (docs/presence/DOODLE_GRAMMAR.md): intent -> one validated scene.
// Tier A canonical (or system) composition when one exists; else Tier B (semantic template or seeded constellation);
// Tier C (a model-proposed spec) only when the caller passes one. Every Tier B/C scene is validated; any failure falls
// back to the nearest canonical composition. Overlays: one background activity as an orbiting dot, one non-primary
// condition as a small shape. Detail is simplified for small sizes (SIZES[].slots).
// Blends (docs/presence/COGNITIVE_STATE_MAPPING.md §Blends): the partner's accent mark goes into the first free slot.
// Every scene names the role of each mark it draws (held, standing, spark) and, for an activity scene, the marks the
// indicator keeps (its object) and the size that object is drawn at against today's drawing of it.
// The planner and the cue are pure: the same intent (or state) gives the same plan; no clock, no randomness, no DOM.
import { SLOTS, SIZES, HOLDABLE, pointsFor } from './contracts.mjs';
import { composition, CANONICAL, SYSTEM, OVERLAY, ACCENT } from './canonical.mjs';
import { composeSpec, specToComposition } from './composer.mjs';
import { validateScene, validateSpec } from './validator.mjs';
import { resample, centroid } from './geometry.mjs';
import { blendOf, readState } from './interpreter.mjs';

// Nearest canonical for any concept (mirrors presence/scene_spec.py NEAREST).
export const NEAREST = [[/read|document|paper|book|article/, 'reading'], [/comput|code|analy|data|calculat/, 'computing'],
  [/search|research|investigat|look|scan|find/, 'researching'], [/launch|start|discover/, 'discovery'],
  [/idea|predict|insight|hypothes/, 'ideation'], [/experiment|test|simulat|trial/, 'experiment'],
  [/map|explor|plan|route|navigat/, 'exploration'], [/build|construct|assembl|consolidat|organi/, 'construction'],
  [/execut|run|process|tool|gear|operat/, 'execution'], [/listen|audio|sound|voice|hear/, 'listening'],
  [/learn|grow|feedback|improv/, 'growth'], [/finish|done|achiev|complet|goal/, 'achievement'],
  [/think|reason|consider|evaluat|compar|verif/, 'thinking'], [/respond|answer|reply|speak/, 'responding'],
  [/rest|sleep|idle|wait/, 'resting']];
export function nearest(concept) {
  const text = String(concept ?? '').toLowerCase();
  for (const [re, name] of NEAREST) if (re.test(text)) return name;
  return 'present';
}

// The role of a mark the composition does not name (Tier B and C scenes, which name none): held when it is listed as
// held, a spark in an accent slot (a0-a3), otherwise a standing object.
const defaultRole = (name, held) => (held.includes(name) ? 'held' : name[0] === 'a' ? 'spark' : 'standing');

// Resample a composition into the fixed slot pool; hidden slots stay in the pool (collapsed, opacity 0).
// The indicator size keeps the composition's indicator marks when it names them (its object), else body and eyes.
export function finalize(comp, sizeName = 'normal') {
  const size = SIZES[sizeName];
  const indicator = Array.isArray(comp.indicator) && comp.indicator.length ? comp.indicator : null;
  const keep = sizeName === 'indicator' && indicator ? indicator : size?.objectSlots && !comp.slots.eyeL ? size.objectSlots : size?.slots;
  const slots = {};
  for (const name of SLOTS) {
    const s = comp.slots[name];
    if (!s) continue;
    const pts = resample(s.shape, pointsFor(name));
    const [cx, cy] = centroid(pts);
    slots[name] = { pts, closed: s.shape.closed, tone: s.tone, width: s.width, fill: s.fill, dash: s.dash,
      anims: s.anims, cx, cy, visible: !keep || keep.includes(name) };
  }
  // held: the object slots that move with the body (motion.mjs), only those the scene draws; roles: every mark's
  const held = (Array.isArray(comp.held) ? comp.held : []).filter((name) => slots[name]);
  const named = comp.roles && typeof comp.roles === 'object' ? comp.roles : {};
  const roles = Object.fromEntries(HOLDABLE.filter((name) => slots[name]).map((name) => [name,
    held.includes(name) ? 'held' : Object.hasOwn(named, name) && named[name] !== 'held' ? named[name] : defaultRole(name, held)]));
  return { id: comp.id, tier: comp.tier, breathe: comp.breathe, slots, held, roles,
    indicator: indicator ? indicator.filter((name) => slots[name]) : null, indicatorScale: indicator ? (comp.indicatorScale ?? 1) : null,
    focus: Array.isArray(comp.focus) ? [...comp.focus] : null, template: comp.template ?? null, blend: comp.blend ?? null, sign: comp.sign ?? null };
}

// Slots a blend accent may take, in order: m3 and a1 stay visible at the compact size; m5 and a3 are the overlays'.
export const ACCENT_SLOTS = Object.freeze(['m3', 'a1', 'm4', 'a2', 'm2']);

function withOverlays(comp, intent) {
  const slots = { ...comp.slots };
  const conds = Array.isArray(intent.condition) ? intent.condition : [];
  const blend = blendOf(intent);
  const roles = { ...(comp.roles ?? {}) };
  let accent = null;
  if (blend) {
    const free = ACCENT_SLOTS.find((k) => !slots[k]);
    if (free) { slots[free] = ACCENT[blend.accent](); accent = free; roles[free] = free[0] === 'a' ? 'spark' : 'standing'; }
  }
  // the orbit stands for background work beside the lead; a partner already drawn as an accent is not drawn twice
  const others = (Array.isArray(intent.others) ? intent.others : []).filter((o) => !accent || o !== blend.partner);
  let overlay = null, sign = null;   // sign: what the overlay says, for the living body (living.mjs signsOf)
  if (intent.concept !== 'asking' && conds.includes('awaiting_permission')) [overlay, sign] = [OVERLAY.question(), 'question'];
  else if (intent.concept !== 'error' && conds.includes('error')) [overlay, sign] = [OVERLAY.alert(), 'alert'];
  else if (conds.includes('network_degraded') || conds.includes('resource_constrained')) [overlay, sign] = [OVERLAY.degraded(), 'degraded'];
  else if (intent.subtle || (others.some((o) => o?.priority === 'background') && intent.priority !== 'background')) {
    overlay = OVERLAY.orbit();
  }
  // m5 and a3 belong to the overlay whenever one is due: a composition's own mark there gives way, so a question
  // mark, a "!" or a broken ring is always whole, and background work always shows its dot
  if (overlay) Object.assign(slots, overlay);
  // a slot the overlay took is the overlay's mark, no longer one the body holds: a condition mark stands (m5), the
  // orbiting dot and the mark's second half are sparks (a3)
  if (overlay) for (const name of Object.keys(overlay)) roles[name] = name[0] === 'a' ? 'spark' : 'standing';
  const held = (Array.isArray(comp.held) ? comp.held : []).filter((name) => !overlay || !(name in overlay));
  return { ...comp, slots, held, roles, blend: accent ? blend.id : null, sign };
}

const conceptOf = (intent) => (typeof intent.concept === 'string' && intent.concept ? intent.concept : 'present');

// Everything plan() and withOverlays() read, as one string: equal keys give equal plans, so the controller re-plans
// exactly when the key changes (presence.mjs commit). The others count by priority and by which one is the blend's
// partner (the partner is drawn as the accent, not as the orbit); their kinds count through the blend.
export function planKey(intent, size = 'normal', spec = null) {
  if (intent === null || typeof intent !== 'object') intent = { concept: 'present', unknown: true };
  const blend = blendOf(intent);
  const others = Array.isArray(intent.others) ? intent.others : [];
  return JSON.stringify([conceptOf(intent), size, spec ?? null, Array.isArray(intent.condition) ? intent.condition : [],
    !!intent.subtle, intent.priority ?? null, blend?.id ?? null, others.map((o) => [o?.priority ?? null, o === blend?.partner]),
    ...(intent.retrying === true ? ['retrying'] : [])]);
}

export function plan(intent, { size = 'normal', spec = null } = {}) {
  if (intent === null || typeof intent !== 'object') intent = { concept: 'present', unknown: true };
  const concept = conceptOf(intent);
  let comp = null, fallbackReason = null;
  if (spec) {
    const errors = validateSpec(spec);
    if (errors.length) fallbackReason = `model spec rejected: ${errors[0]}`;
    else comp = specToComposition(spec, { tier: 'C' });
  }
  if (!comp && (CANONICAL[concept] || SYSTEM[concept])) comp = composition(concept, { retrying: intent.retrying === true });
  if (!comp) {
    const { spec: sp, template } = composeSpec(concept);
    const errors = validateSpec(sp);
    if (errors.length) fallbackReason = `procedural spec rejected: ${errors[0]}`;
    else comp = { ...specToComposition(sp, { tier: 'B' }), id: concept, template };
  }
  if (comp) {
    const scene = finalize(withOverlays(comp, intent), size);
    const errors = validateScene(scene);
    if (!errors.length) return { ...scene, concept, fallbackReason };
    fallbackReason = `scene rejected: ${errors[0]}`;
  }
  const near = nearest(concept);
  let scene = finalize(withOverlays(composition(near), intent), size);
  // the fallback is validated too; should its marks ever fail, the nearest composition is drawn without them
  if (validateScene(scene).length) scene = finalize(composition(near), size);
  return { ...scene, tier: 'fallback', concept, fallbackReason, fallbackTo: near };
}

// The anticipative cue (directive §10; docs/ui/PRESENCE_ARCHITECTURE.md §9): the one line under the entity that
// says something real is waiting. Raised only by an open question (condition awaiting_permission) or by a research
// task that has just finished (the aggregator's 'achievement' candidate, shown for its FINISHED_WINDOW); never by
// idleness, time or anything else. A pure function of the channel's state and the cues dismissed in this page.
// Keys: 'task:<id>'; 'question:<t>' with t the newest open question's creation time (the channel carries no question
// ids; the fresh 'asking' candidate's `since` is that time, so two questions created in the same second share a key),
// or 'question:open' when only older questions wait.
// `shown`: the key of the last question cue this page showed (a task cue does not replace it). `connection`: the
// channel's status; anything but 'ok' (connecting, disconnected, locked) raises nothing, so a state held from before
// cannot keep a cue up. The page also clears the line while it is hidden.
const questionTime = (key) => (key.startsWith('question:') ? Number(key.slice(9)) : NaN);
function questionDismissed(key, dismissed, shown) {
  // older questions only: dismissed only if the last question cue this page showed was dismissed
  if (key === 'question:open') return typeof shown === 'string' && shown.startsWith('question:') && dismissed.has(shown);
  const t = questionTime(key);
  for (const d of dismissed) {
    const td = questionTime(d);
    if (Number.isFinite(td) && td >= t) return true;         // no question newer than the one dismissed
  }
  return false;
}
const ASKED = Object.freeze(['owner', 'pocket']);   // aggregator.py _origin_class: a person asked for it

export function cue(server, dismissed, shown, connection) {
  if (connection !== 'ok') return null;
  const state = readState(server);
  if (!state) return null;
  const gone = new Set(Array.from(dismissed ?? [], String));
  if (state.condition.includes('awaiting_permission')) {
    const asking = state.activities.filter((c) => c.concept === 'asking' && Number.isFinite(c.since))
      .sort((a, b) => b.since - a.since)[0];
    const key = asking ? `question:${asking.since}` : 'question:open';
    if (!questionDismissed(key, gone, shown)) {
      const n = Number.isInteger(state.signals.open_questions) ? state.signals.open_questions : 1;
      return { key, kind: 'question', words: n > 1 ? `${n} questions wait for your answer` : 'A question waits for your answer' };
    }
  }
  const done = state.activities.filter((c) => c.concept === 'achievement' && c.activity === 'responding' && typeof c.task_id === 'string' && c.task_id)
    .sort((a, b) => (b.since ?? 0) - (a.since ?? 0));
  for (const c of done) {
    const key = `task:${c.task_id}`;
    if (gone.has(key)) continue;
    const whose = ASKED.includes(c.origin) ? 'Your research' : c.origin === 'autonomous' || c.origin === 'monitor' ? 'Background research' : 'Research';
    const what = c.label ? `${whose} on “${c.label}” is ready` : `${whose} is ready`;
    return { key, kind: 'task', words: /partial/.test(c.detail ?? '') ? `${what}, as a partial report` : what };
  }
  return null;
}

// The dismissed cues after dismissing `shown`: a new set (the caller keeps it in the page's memory only, ADR-102).
export function dismissCue(dismissed, shown) {
  const next = new Set(Array.from(dismissed ?? [], String));
  if (shown?.key) next.add(String(shown.key));
  return next;
}
