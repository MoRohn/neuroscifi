// Reduce Motion's budget and the calm presence for heavy words (ADR-154). Run by tests/presence/test_motion_budget.py.
// 1. The budget: two modes only (no still one), a change at once, Full motion unchanged, and the living body's own time
//    running at the budget's pace whatever part moves.
// 2. Words about danger or grief, or the fixed words said to someone in danger: no thing is made, no figure taken, no
//    colour lit, and nothing more is sent to be read, related or drawn.
import assert from 'node:assert/strict';
import { MotionEngine, MOTION } from '../../src/neuroscifi/presence/web/motion.mjs';
import { Living } from '../../src/neuroscifi/presence/web/living.mjs';
import { between } from '../../src/neuroscifi/presence/web/shared.mjs';
import { talked } from '../../src/neuroscifi/presence/web/bubble.mjs';

let checks = 0;
const ok = (c, m) => { assert.ok(c, m); checks++; };
const flush = () => new Promise((r) => setImmediate(r));

// ---- 1. the budget ----------------------------------------------------------------------------------------------------
ok(JSON.stringify(Object.keys(MOTION)) === '["full","reduce"]', 'two budgets: Full motion and Reduce Motion, no still one');
ok(MOTION.reduce.pace > 0 && MOTION.reduce.reach > 0 && MOTION.reduce.speed > 0, 'Reduce Motion still moves');
const e = new MotionEngine();
ok(e.budget === MOTION.full && !e.calmed, 'an engine starts with Full motion');
e.setMotion('still'); ok(e.budget === MOTION.full, 'an unknown mode is Full motion, never a still one');
e.setMotion('reduce'); ok(e.calmed && e.budget === MOTION.reduce, 'Reduce Motion at once');
e.setMotion('full'); ok(!e.calmed, 'and back');
// the living body's own time runs at the budget's pace: every part that moves in it (organism, pose, stage, things)
const age = (mode) => { const m = new MotionEngine(); m.setMotion(mode); const l = new Living(m, { name: 'n' }); const t0 = l.body.t; for (let i = 0; i < 120; i++) { m.step(1 / 60, i / 60); l.frame(1 / 60); } return l.body.t - t0; };
const full = age('full'), calm = age('reduce');
ok(Math.abs(full - 2) < 0.05, `Full motion: two seconds of the body's time in two seconds (${full.toFixed(3)})`);
ok(Math.abs(calm - 2 * MOTION.reduce.pace) < 0.05, `Reduce Motion: the body's time at the budget's pace (${calm.toFixed(3)})`);
// the engine's own clock: a scene's animations follow the slower time, and a slower clock never runs backwards
const k = new MotionEngine(); k.setMotion('reduce'); k.step(1 / 60, 10); for (let i = 1; i <= 60; i++) k.step(1 / 60, 10 + i / 60);
ok(Math.abs(k.lag - 0.5) < 0.02, `the engine's own time falls behind by what it was slowed (${k.lag.toFixed(3)} s in 1 s)`);
// the pose rig's reach: a gesture goes less far
const reach = (mode) => { const m = new MotionEngine(); m.setMotion(mode); m.scene = { slots: {} }; m.pose({ shiftX: 8 }); return m.rig.shiftX.target; };
ok(reach('full') === 8 && Math.abs(reach('reduce') - 8 * MOTION.reduce.reach) < 1e-9, 'a gesture goes the budget\'s reach');

// ---- 2. heavy words --------------------------------------------------------------------------------------------------
const DRAWN = { dog: 'body wide box, head small ball beside, leg tiny rod under', house: 'wall big box, roof big cone on' };
async function talk({ calmReply = false, serverCalm = false } = {}) {
  const asked = [];
  const meaning = async (q) => { asked.push(q); if (serverCalm && (q.texts || q.text)) return { status: 'calm' }; return q.idea && DRAWN[q.idea] ? { status: 'ok', line: DRAWN[q.idea] } : q.texts ? { status: 'ok', readings: q.texts.map(() => null), source: 'model' } : null; };
  const m = new MotionEngine(), l = new Living(m, { name: 'n', meaning });
  const run = async (s) => { for (let i = 0; i < s * 60; i++) { m.step(1 / 60, i / 60); l.frame(1 / 60); if (i % 6 === 0) await flush(); } };
  l.hear({ type: 'said', turn: 4, text: 'My dog died this morning and the house is so empty.', final: true });
  await run(0.5);
  l.hear({ type: 'reply', turn: 4, text: 'I am so sorry about your dog. The house will feel empty for a while.', from: 0, ...(calmReply ? { calm: true } : {}) });
  const after = asked.length;
  await run(9);
  const lit = (m.skin?.things ?? []).some((t) => t.role);
  return { things: l.stage?.things.length ?? 0, figure: l.scene?.kind === 'figure' || !!l.body.figure?.live, kind: l.scene?.kind ?? 'still', lit, ideas: l.talk?.ctx.present.length ?? 0, askedAfter: asked.length - after, moved: l.body.speed > 0 };
}
const plain = await talk();
ok(plain.things > 0 || plain.figure || plain.ideas > 0, `the same words without the mark take form as ever (things ${plain.things}, ideas ${plain.ideas}, ${plain.kind})`);
for (const [how, opts] of [['the reply is marked heavy', { calmReply: true }], ['the server answers calm', { serverCalm: true }]]) {
  const r = await talk(opts);
  ok(r.things === 0, `${how}: no thing is made (${r.things})`);
  ok(!r.figure && r.kind === 'still', `${how}: no figure is taken (${r.kind})`);
  ok(!r.lit, `${how}: no colour is lit`);
  ok(r.ideas === 0, `${how}: nothing of the words is kept (${r.ideas} ideas)`);
  if (opts.calmReply) ok(r.askedAfter === 0, `${how}: nothing more is sent to be read, related or drawn (${r.askedAfter})`);
  ok(r.moved, `${how}: it goes on moving, calmly`);
}
// the mark comes from the reply (dialogue/turn.py situation "heavy") through the bubble to the shared events
const state = { turn: { seq: 4, typed: true, taskId: null, you: { text: 'x', final: true }, spoken: [], response: null }, earlier: [] };
const told = talked(state, { said: 'Help is near.', turn: 4, heavy: true });
const ev = between(state, told).find((x) => x.type === 'reply');
ok(ev?.calm === true, 'a heavy reply is shared with calm: true');
ok(between(state, talked(state, { said: 'Fine.', turn: 4 })).find((x) => x.type === 'reply')?.calm === undefined, 'any other reply without it');

console.log(`calm checks passed: ${checks}`);
