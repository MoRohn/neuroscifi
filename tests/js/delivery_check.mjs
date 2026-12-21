import assert from 'node:assert/strict';
import { Living } from '../../src/neuroscifi/presence/web/living.mjs';
import { MotionEngine } from '../../src/neuroscifi/presence/web/motion.mjs';
import { between } from '../../src/neuroscifi/presence/web/shared.mjs';
import * as B from '../../src/neuroscifi/presence/web/bubble.mjs';
import { VoiceClient } from '../../src/neuroscifi/voice/web/voice-client.mjs';

const plan = { v: 1, turn: 'dt_a', intent: 'celebrate', motion: .8, pace: 1, energy: .8, tone: 'bright' };
const sent = B.sent(B.start(), 'I finally finished my painting!');
const stream = B.talked(sent, { said: 'Lovely!' });
const final = B.talked(stream, { said: 'Lovely!', turn: plan.turn, delivery: plan });
const [event] = between(stream, final);
assert.equal(event.delivery.turn, plan.turn);
assert.equal(between(final, final).length, 0);
assert.equal(between(stream, B.talked(stream, { said: 'Lovely!', turn: 'other', delivery: plan })).length, 0);

function render(motion, reduce = false) {
  const engine = new MotionEngine();
  if (reduce) engine.setMotion('reduce');
  const life = new Living(engine);
  life.hear({ ...event, delivery: { ...plan, motion } });
  for (let i = 0; i < 24; i++) life.frame(1 / 60);
  assert.equal(life.failures, 0);
  return life;
}
const lively = render(.8), quiet = render(.15);
assert.ok(lively.nerve.now.growth > quiet.nerve.now.growth);
assert.notEqual(lively.engine.skin.body, quiet.engine.skin.body);
assert.equal(render(.8, true).stats().delivery, null);
lively.hear({ type: 'said', turn: 2, final: false, text: 'wait' });
lively.hear(event);
assert.equal(lively.stats().delivery, null);
quiet.events([{ type: 'speech.interrupted' }]);
quiet.hear(event);
assert.equal(quiet.stats().delivery, null);
const once = render(.8);
for (let i = 0; i < 120; i++) once.frame(1 / 60);
once.hear(event);
assert.equal(once.stats().delivery, null);

// A stop while WebAudio is resuming must also cancel the as-yet unscheduled sound.
let resume, fetched = 0;
const client = new VoiceClient({ kind: 'console', speech() { fetched++; } }, { deviceId: 'turn-check' });
client._ensureContext = () => ({ resume: () => new Promise((resolve) => { resume = resolve; }) });
client.emit = () => {};
const pending = client._play({ id: 'old', sentences: 1 }, null, {}, null, plan);
client.stopSpeaking('stop');
resume();
await pending;
assert.equal(fetched, 0);

// A background activity must never shadow the calm handling method.
const calm = render(.8);
calm.feel({ activity: 'responding', priority: 'background', intensity: .1 });
calm.hear({ type: 'reply', turn: 3, text: 'Quiet', calm: true });
assert.equal(calm.stats().delivery, null);

// A late tool event may still be displayed but cannot replace an active answer.
// A failed first fetch has neither a spoken word nor a remaining playback.
const events = [];
client.emit = (kind) => events.push(kind);
client.playback = { conversation: true, turn: 'current' };
await client._play({ id: 'late', sentences: 1 }, null, {}, 'task');
assert.equal(client.playback.turn, 'current');
client._ensureContext = () => ({ resume: async () => {} });
client.t.speech = async () => { throw new Error('provider unavailable'); };
await client._play({ id: 'failed', sentences: 1 }, null, {}, null, plan);
assert.deepEqual(events, ['notice']);
assert.equal(client.playback.turn, null);
const hidden = new Living(new MotionEngine());
hidden.background = true;
hidden.hear(event);
hidden.background = false;
hidden.hear(event);
assert.equal(hidden.stats().delivery, null);
