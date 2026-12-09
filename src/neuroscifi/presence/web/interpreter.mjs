// Semantic interpreter + arbitration (docs/presence/COGNITIVE_STATE_MAPPING.md).
// Input: the backend state (presence/aggregator.py), local real signals (voice events with measured RMS level,
// typing in this page, connection health) and the clock value the caller passes. Output: one intent — what to show
// and the words that describe it. A pure function: no clock of its own, no randomness, no DOM.
// Nothing here invents activity: unknown or malformed -> 'present' with "activity unknown"; disconnected -> no
// activity claimed.
import { RANK, ACTIVITIES, CONDITIONS, INTERACTIONS, SECONDARY, STATE_SCHEMA } from './contracts.mjs';

export const VOICE_FRESH_MS = 8000;      // a voice event older than this (with no newer one) no longer drives motion
export const INTERRUPT_MS = 1500;
export const LOCAL_ACTIVE_MS = 60000;    // user interaction in this page keeps "present" instead of "resting"

// Composition for each activity (Tier A names; Tier B concepts are free text handled by the planner).
export const ACTIVITY_CONCEPT = Object.freeze({
  idle: 'present', listening: 'listening', interpreting: 'thinking', reasoning: 'thinking', planning: 'exploration',
  searching: 'researching', reading: 'reading', analyzing: 'computing', verifying: 'evaluating evidence',
  comparing: 'comparing', learning: 'growth', consolidating: 'construction', predicting: 'ideation',
  simulating: 'experiment', executing: 'execution', generating: 'responding', responding: 'responding',
  waiting: 'waiting', recovering: 'recovering', resting: 'resting',
});

export const ACTIVITY_TEXT = Object.freeze({
  idle: 'Present and ready', listening: 'Listening', interpreting: 'Interpreting your request', reasoning: 'Reasoning',
  planning: 'Planning', searching: 'Searching for sources', reading: 'Reading sources', analyzing: 'Analysing',
  verifying: 'Verifying evidence', comparing: 'Comparing sources', learning: 'Learning', consolidating: 'Consolidating knowledge',
  predicting: 'Predicting', simulating: 'Simulating', executing: 'Executing a task', generating: 'Writing a response',
  responding: 'Responding', waiting: 'Waiting', recovering: 'Recovering', resting: 'Resting',
});
const CONDITION_TEXT = { busy: 'busy', resource_constrained: 'writes paused to protect storage', network_degraded: 'some search providers are failing',
  disconnected: 'connection lost', recovering: 'recovering an interrupted task', awaiting_permission: 'questions are waiting for you', error: 'a task failed' };
const ENGINE_TEXT = { asr: 'speech recognition', tts: 'speech output' };
// resource_constrained has two real causes (aggregator sources): host memory pressure (sources.resources) and paused
// writes (sources.writes). Each is named by its own words; neither known -> a neutral note.
const MEMORY_TEXT = { elevated: 'memory is getting tight', critical: 'memory is nearly full; background research waits' };
function resourceNotes(sources) {
  const notes = [];
  if (MEMORY_TEXT[sources?.resources]) notes.push(MEMORY_TEXT[sources.resources]);
  if (sources?.writes === 'paused') notes.push(CONDITION_TEXT.resource_constrained);
  return notes.length ? notes : ['resources are constrained'];
}
// network_degraded has two real causes (aggregator sources): failing search providers and unreachable speech engines.
function conditionNotes(condition, sources) {
  const notes = [];
  for (const c of condition) {
    if (c === 'resource_constrained') { notes.push(...resourceNotes(sources)); continue; }
    if (c !== 'network_degraded') { if (CONDITION_TEXT[c]) notes.push(CONDITION_TEXT[c]); continue; }
    const speech = sources?.voice === 'engines_unavailable';
    if (speech) {
      const down = String(sources.voice_engines_down ?? '').split(',').map((k) => ENGINE_TEXT[k]).filter(Boolean);
      notes.push(`${down.length ? down.join(' and ') : 'speech services'} unavailable; type instead`);
    }
    if (!speech || sources?.search === 'degraded') notes.push(CONDITION_TEXT.network_degraded);
  }
  return notes;
}
const SECONDARY_TEXT = { web_research: 'web research', background_investigation: 'background research', evidence_verification: 'evidence checks',
  knowledge_consolidation: 'knowledge consolidation', memory_retrieval: 'memory retrieval', audio_streaming: 'audio', tool_execution: 'tool execution', device_sync: 'device sync' };

// The directive's cognitive states (§6.3), each tied to the real signals that mean it. The table in
// docs/presence/COGNITIVE_STATE_MAPPING.md is checked against this list (tests/presence/cognitive_check.mjs).
// `leads`: the rank classes its signals arrive with ('overrides': the connection; 'overlay': a condition mark);
// `shows`: the compositions or overlay it may be drawn as. Unsupported states have no signal and are never returned.
export const COGNITIVE_STATES = Object.freeze([
  { key: 'idle', title: 'Idle equilibrium and presence', status: 'supported', leads: ['idle'], shows: ['present', 'resting'] },
  { key: 'listening', title: 'Listening and sensory attention', status: 'partly', leads: ['communication'], shows: ['listening'] },
  { key: 'reasoning', title: 'Reasoning and planning', status: 'supported', leads: ['communication', 'foreground', 'background'], shows: ['thinking', 'exploration', 'exploring'] },
  { key: 'research', title: 'Research and evidence acquisition', status: 'supported', leads: ['foreground', 'background'], shows: ['researching', 'reading', 'evaluating evidence', 'exploring'] },
  { key: 'data', title: 'Data exploration', status: 'partly', leads: ['foreground'], shows: ['computing'] },
  { key: 'creativity', title: 'Creativity and imagination', status: 'supported', leads: ['background'], shows: ['ideation', 'experiment'] },
  { key: 'artifact', title: 'Artifact construction', status: 'supported', leads: ['foreground'], shows: ['construction'] },
  { key: 'speaking', title: 'Speaking and communication', status: 'supported', leads: ['communication', 'foreground', 'tool', 'background'], shows: ['responding', 'exploring'] },
  { key: 'reflection', title: 'Reflection and metacognitive evaluation', status: 'unsupported', leads: [], shows: [] },
  { key: 'learning', title: 'Learning and memory integration', status: 'partly', leads: ['background'], shows: ['discovery'] },
  { key: 'consolidation', title: 'Consolidation and stabilization', status: 'partly', leads: ['foreground', 'background'], shows: ['construction', 'exploring'] },
  { key: 'self_evaluation', title: 'Self-evaluation and improvement', status: 'unsupported', leads: [], shows: [] },
  { key: 'uncertainty', title: 'Uncertainty', status: 'partly', leads: ['foreground', 'background'], shows: ['comparing', 'exploring'] },
  { key: 'degraded', title: 'Degraded operation', status: 'supported', leads: ['overlay'], shows: ['overlay:degraded'] },
  { key: 'owner', title: 'Required owner intervention', status: 'supported', leads: ['user_critical', 'overlay'], shows: ['asking', 'overlay:question'] },
  { key: 'disconnection', title: 'Disconnection and recovery', status: 'supported', leads: ['overrides', 'foreground', 'background'], shows: ['disconnected', 'recovering'] },
]);
// executing, waiting (queued, a service loading, a cancel), a finished task and a failed task are real states the
// entity already shows; none of them is one of the sixteen, so they map to no key.
const ACTIVITY_STATE = Object.freeze({ idle: 'idle', resting: 'idle', listening: 'listening', interpreting: 'reasoning',
  reasoning: 'reasoning', planning: 'reasoning', searching: 'research', reading: 'research', verifying: 'research',
  analyzing: 'data', predicting: 'creativity', simulating: 'creativity', generating: 'speaking', responding: 'speaking',
  learning: 'learning', consolidating: 'consolidation', comparing: 'uncertainty', recovering: 'disconnection' });
function stateOf(c) {
  if (c.concept === 'asking') return 'owner';
  if (c.concept === 'error' || c.concept === 'achievement') return null;
  if (c.activity === 'generating' && c.subsystem === 'artifacts') return 'artifact';
  return Object.hasOwn(ACTIVITY_STATE, c.activity) ? ACTIVITY_STATE[c.activity] : null;
}
// Every key that holds for an intent, the leading one first: the drawn composition's, then the condition marks in
// the planner's overlay order, then what the other running activities mean. Pure; never a key without a signal.
export function cognitiveStates(intent) {
  if (intent.concept === 'disconnected') return ['disconnection'];
  if (intent.unknown) return [];
  const cond = intent.condition ?? [];
  const keys = [stateOf(intent), cond.includes('awaiting_permission') ? 'owner' : null,
    cond.includes('network_degraded') || cond.includes('resource_constrained') ? 'degraded' : null,
    cond.includes('recovering') ? 'disconnection' : null, ...(intent.others ?? []).map(stateOf)];
  return [...new Set(keys.filter(Boolean))];
}

// Blends (directive §6.3 "controlled compositional blending"): drawn only while two activities really run at once,
// both in the channel's state (intent.others). The leading activity keeps its composition; the partner adds one
// accent mark from its own composition (canonical.mjs ACCENT). Never from timing, a previous state or a guess.
// 'background-beside' is the existing orbit (planner.mjs withOverlays) and needs no accent here.
// verifying is drawn by the magnifier template, which fills every slot an accent could take, so it leads no blend
const RESEARCH = Object.freeze(['searching', 'reading', 'comparing']);
export const BLENDS = Object.freeze([
  { id: 'research+reasoning', leads: RESEARCH, partner: Object.freeze(['reasoning']), accent: 'thinking' },
  { id: 'research+consolidation', leads: RESEARCH, partner: Object.freeze(['consolidating']), accent: 'construction' },
]);
// The blend of an intent, or null: the lead is the primary activity drawn as its own composition (not a background
// activity drawn subtly, not a concept the server set), and the partner is the first other activity that may join it.
export function blendOf(intent) {
  if (!intent || intent.unknown || !Array.isArray(intent.others)) return null;
  if (intent.concept !== ACTIVITY_CONCEPT[intent.activity]) return null;   // also excludes the subtle 'exploring'
  for (const b of BLENDS) {
    if (!b.leads.includes(intent.activity)) continue;
    const partner = intent.others.find((o) => b.partner.includes(o?.activity));
    if (partner) return { id: b.id, accent: b.accent, partner };
  }
  return null;
}

// The channel's state is untrusted input: anything not of the contract's shape is dropped, never drawn.
const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const SERVER_CONCEPTS = Object.freeze(['asking', 'error', 'achievement', 'discovery']);   // aggregator.py: the only ones it sets
const text = (v) => (typeof v === 'string' ? v : null);
function candidate(c) {
  if (!isObj(c) || !ACTIVITIES.includes(c.activity) || typeof c.priority !== 'string' || !Object.hasOwn(RANK, c.priority)) return null;
  const step = isObj(c.step) && Number.isInteger(c.step.index) && Number.isInteger(c.step.of) ? { index: c.step.index, of: c.step.of } : null;
  return { ...c, rank: RANK[c.priority], since: Number.isFinite(c.since) ? c.since : null,
    concept: SERVER_CONCEPTS.includes(c.concept) ? c.concept : null, subsystem: text(c.subsystem), label: text(c.label),
    detail: text(c.detail), step, secondary: Array.isArray(c.secondary) ? c.secondary.filter((s) => SECONDARY.includes(s)) : [],
    audio: null };   // only this page's own voice report (voiceCandidates) drives motion by a measured level
}
const listOf = (v, allowed) => (Array.isArray(v) ? v.filter((x) => allowed.includes(x)) : []);
// The server's state with only what the contract allows, or null when it cannot be read at all.
export function readState(server) {
  if (!isObj(server) || server.schema !== STATE_SCHEMA) return null;
  const primary = candidate(server.primary);
  return { ...server, primary, activities: Array.isArray(server.activities) ? server.activities.map(candidate).filter(Boolean) : [],
    condition: listOf(server.condition, CONDITIONS), interaction: listOf(server.interaction, INTERACTIONS),
    sources: isObj(server.sources) ? server.sources : {}, signals: isObj(server.signals) ? server.signals : {},
    intensity: Number.isFinite(server.intensity) ? Math.max(0, Math.min(1, server.intensity)) : 0 };
}

const cand = (activity, priority, extra = {}) => ({ activity, priority, rank: RANK[priority], since: null, concept: null, secondary: [], detail: null, ...extra });

export function voiceCandidates(voice, now) {
  if (!voice || now - voice.at > VOICE_FRESH_MS && !voice.mic_capturing && !voice.speaking) return [];
  if (voice.mode === 'text_only') return [];
  const out = [];
  if (voice.speaking && !voice.output_muted && voice.mode !== 'voice_in_text_out') {
    out.push(cand('responding', 'communication', { subsystem: 'voice', since: voice.speakingSince ?? voice.at, detail: 'Speaking the answer', secondary: ['audio_streaming'], audio: 'output' }));
  } else if (voice.mic_capturing) {
    out.push(cand('listening', 'communication', { subsystem: 'voice', since: voice.micSince ?? voice.at, detail: 'Listening (microphone on)', secondary: ['audio_streaming'], audio: 'mic' }));
  }
  return out;
}

// Arbitration: highest rank first, then the most recent, then the contract's order of activities (contracts.mjs),
// so the order is total: the same candidates in any order give the same list. Voice from this page (with a
// measured level) replaces the backend's voice candidates, which carry no level.
export function arbitrate(server, local, now) {
  let list = (server?.activities ?? []).map((c) => ({ ...c }));
  const voice = voiceCandidates(local.voice, now);
  if (local.voice) list = list.filter((c) => c.subsystem !== 'voice');
  list = list.concat(voice);
  list.sort((a, b) => (b.rank - a.rank) || ((b.since ?? 0) - (a.since ?? 0))
    || (ACTIVITIES.indexOf(a.activity) - ACTIVITIES.indexOf(b.activity)));
  return list;
}

// `now` is the caller's clock value (milliseconds, as the voice and typing times); without one, no time-bound local
// signal (typing, a recent interaction, an interruption) is claimed.
export function interpret(server, local, now) {
  local = isObj(local) ? { ...local, voice: isObj(local.voice) ? local.voice : null } : {};
  const conn = local.connection ?? 'connecting';
  // retrying: the channel's request after a failure is in flight (channel.mjs); the same dormant figure, its broken
  // ring turning, and the word "Reconnecting…"; between attempts the status is disconnected again
  if (conn === 'disconnected' || conn === 'locked' || conn === 'retrying') {
    return finish({ activity: 'waiting', concept: 'disconnected', priority: 'idle', condition: conn === 'locked' ? [] : ['disconnected'],
      interaction: [], secondary: [], intensity: 0, level: null, others: [], ...(conn === 'retrying' ? { retrying: true } : {}),
      detail: conn === 'locked' ? 'Not signed in or not paired; activity unknown' : 'Connection lost; activity unknown' });
  }
  const read = readState(server);
  const list = read ? arbitrate(read, local, now) : [];
  if (!read || (!read.primary && !list.length)) {
    return finish({ activity: 'idle', concept: 'present', priority: 'idle', condition: [], interaction: [], secondary: [],
      detail: server ? 'Activity unknown; the state could not be read' : 'Connecting…', intensity: 0, level: null, others: [], unknown: true });
  }
  server = read;
  // this page's voice report replaces the hub's, also when the hub's was the server's only (primary) activity
  let primary = list[0] ?? (local.voice && server.primary?.subsystem === 'voice'
    ? cand('idle', 'idle', { subsystem: 'executive', detail: 'Ready; nothing is running' }) : { ...server.primary });
  const interaction = new Set(server.interaction ?? []);
  const voice = local.voice;
  if (voice) {
    // the server's user_interruption stays: it comes from the hub's interrupted_at, set only by a real barge-in/stop
    for (const k of ['user_speaking', 'responding', 'voice_muted', 'text_only']) interaction.delete(k);
    if (voice.mode === 'text_only') interaction.add('text_only');
    else {
      if (voice.output_muted) interaction.add('voice_muted');
      if (voice.speaking && !voice.output_muted) interaction.add('responding');
      if (voice.mic_capturing && !voice.speaking && (voice.level ?? 0) > 0.06) interaction.add('user_speaking');
      if (voice.interruptedAt && now - voice.interruptedAt < INTERRUPT_MS) interaction.add('user_interruption');
    }
  }
  if (local.typingAt && now - local.typingAt < 2500) interaction.add('user_typing');
  if (primary.activity === 'resting' && local.interactedAt && now - local.interactedAt < LOCAL_ACTIVE_MS) {
    primary = { ...primary, activity: 'idle', detail: 'Ready; nothing is running' };
  }
  let level = null;
  if (primary.audio && voice && Number.isFinite(voice.level)) level = Math.max(0, Math.min(1, voice.level));
  const others = list.filter((c) => c !== primary && c.activity !== primary.activity).slice(0, 2);
  return finish({ activity: primary.activity, concept: primary.concept, priority: primary.priority ?? 'idle', taskId: primary.task_id ?? null,
    label: primary.label ?? null, step: primary.step ?? null, detail: primary.detail ?? null, subsystem: primary.subsystem ?? null,
    secondary: primary.secondary ?? [], condition: (server.condition ?? []).filter((c) => c !== 'healthy'), sources: server.sources ?? {},
    interaction: [...interaction].sort(),
    intensity: server.intensity ?? 0, level, others, audio: primary.audio ?? null, since: primary.since ?? null });
}

// Activities that keep their own composition when shown subtly: a prediction or an imagined record just written is
// always background work (aggregator.py), and drawing it as generic exploring would hide which one it was.
const SUBTLE_KEEPS = Object.freeze(['predicting', 'simulating']);

function finish(intent) {
  // Authorised background work nobody is waiting on is shown subtly: a calm exploring entity with an orbiting dot,
  // at half the motion energy, instead of the full foreground composition.
  intent.subtle = intent.priority === 'background' && !intent.concept && !['waiting', 'recovering'].includes(intent.activity);
  // the console's Make (console/artifacts.py, subsystem 'artifacts') builds something: the construction composition
  const own = intent.activity === 'generating' && intent.subsystem === 'artifacts' ? 'construction' : ACTIVITY_CONCEPT[intent.activity];
  intent.concept = intent.concept ?? (intent.subtle && !SUBTLE_KEEPS.includes(intent.activity) ? 'exploring' : own) ?? 'present';
  intent.states = cognitiveStates(intent);
  intent.state = intent.states[0] ?? null;
  intent.blend = blendOf(intent)?.id ?? null;
  const words = describe(intent);
  intent.text = words.text;
  intent.short = words.short;
  intent.assertive = words.assertive;
  return intent;
}

// Accessible description: what is happening, from which real source, never a percentage that is not known.
export function describe(intent) {
  const base = intent.concept === 'disconnected' ? (intent.retrying ? 'Reconnecting…' : 'Not connected') : intent.concept === 'asking' ? 'Waiting for your answer'
    : intent.concept === 'error' ? 'A task failed' : intent.concept === 'achievement' ? 'Finished'
    : intent.unknown ? 'Present'
    : ['idle', 'resting'].includes(intent.activity) && intent.sources?.background === 'quiet' ? 'Quiet'
    : ACTIVITY_TEXT[intent.activity] ?? 'Present';
  const parts = [base];
  if (intent.step) parts[0] += ` (step ${intent.step.index} of ${intent.step.of})`;
  if (intent.label) parts.push(`“${intent.label}”`);
  if (intent.detail && intent.detail !== base) parts.push(intent.detail);
  const also = [...new Set([...intent.others.map((o) => ACTIVITY_TEXT[o.activity]?.toLowerCase()),
    ...intent.secondary.filter((s) => s === 'background_investigation').map((s) => SECONDARY_TEXT[s])])].filter(Boolean);
  if (also.length) parts.push(`Also: ${also.join(', ')}`);
  // The owner's quiet switch (background.py, ADR-050): said once, in plain words, whatever is shown.
  if (intent.sources?.background === 'quiet' && !String(intent.detail ?? '').startsWith('Quiet')) parts.push('Quiet: nothing runs unless you ask');
  const conds = conditionNotes(intent.condition, intent.sources);
  if (conds.length) parts.push(`Note: ${conds.join('; ')}`);
  if (intent.interaction.includes('voice_muted')) parts.push('Voice output muted');
  if (intent.interaction.includes('text_only')) parts.push('Text only');
  const assertive = intent.priority === 'user_critical' || intent.condition.includes('error');
  // a retry in flight changes the word only: the live region keeps "Not connected…", so a screen reader is not told
  // of every attempt (the toggle's name, which carries the word, says "Reconnecting…")
  if (intent.retrying) parts[0] = 'Not connected';
  return { text: parts.join('. ') + '.', short: base, assertive };
}
