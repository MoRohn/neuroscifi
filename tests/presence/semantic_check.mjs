// The shared context and the form it gives the body (docs/presence/SEMANTIC_FORM.md), without a browser or a model.
// Run by tests/presence/test_semantic_js.py.
import assert from 'node:assert/strict';
const W = new URL('../../src/neuroscifi/presence/web/', import.meta.url), at = (f) => import(new URL(f, W));
const D = await at('discourse.mjs'), { Context } = await at('context.mjs'), { Form } = await at('form.mjs'), C = await at('converse.mjs'), { between } = await at('shared.mjs'), B = await at('bubble.mjs');
const X = await at('expression.mjs'), { Organism } = await at('organism.mjs'), { Nerve } = await at('nerve.mjs'), { MotionEngine } = await at('motion.mjs'), { Living } = await at('living.mjs');
let n = 0; const test = async (name, fn) => { try { await fn(); n++; } catch (e) { e.message = `${name}: ${e.message}`; throw e; } };
const rel = (t) => D.read(t).flatMap((c) => c.relations.map((r) => `${c.ideas[r.a].key ?? 'it'} ${r.kind} ${c.ideas[r.b].key ?? 'it'}`));
const talk = (...turns) => { const c = new Context(); for (const t of turns) { const who = t.startsWith('>') ? 'neuro' : 'you'; for (const x of D.read(t)) { c.take(x, { who }); for (let i = 0; i < 20; i++) c.tick(0.1); } } return c; };
const link = (c, kind) => c.links.filter((l) => l.kind === kind).sort((a, b) => b.s - a.s)[0];
const form = (c, s = 8, seed = 1) => { const f = new Form(seed); for (let i = 0; i < s * 60; i++) { if (i % 15 === 0) f.aim(c); f.tick(1 / 60); } return f; };
const part = (f, k) => f.parts.find((p) => p.key === k);

await test('a clause says which idea stands how to which, whatever the order of its words', () => {
  assert.deepEqual(rel('The nucleus sits inside the cell.'), ['nucleus in cell']); assert.deepEqual(rel('The cell contains the nucleus.'), ['nucleus in cell']);
  assert.deepEqual(rel('The tree began as a small seed.'), ['seed then tree']); assert.deepEqual(rel('The orchestra follows its conductor.'), ['conductor over orchestra']);
  assert.deepEqual(rel('Freedom and security pull against each other.'), ['freedom against security']); assert.deepEqual(rel('My job and my family never fit together.'), ['job apart family']);
});
await test('empty, huge and foreign text are harmless', () => {
  for (const t of ['', null, undefined, '???', 'a', '🙂🙂', 'x '.repeat(9000), 'Der Fluss fließt durch die Stadt.', '```code```', '((((']) assert.ok(Array.isArray(D.read(t)));
  assert.ok(D.read('One thing is here. '.repeat(500)).length <= 40);
});
await test('a pronoun keeps to the idea in focus', () => { const c = talk('The seed lies in the ground.', 'It becomes a tree.'); assert.equal(link(c, 'then').a, 'seed'); });
await test('a correction replaces what held, and the turn is noticed', () => {
  const c = talk('Memory depends on sleep.', 'No, the other way round: sleep depends on memory.'), l = link(c, 'needs'); assert.deepEqual([l.a, l.b], ['sleep', 'memory']); assert.ok(c.change.revise > 0.15);
  assert.ok(!c.links.some((x) => x.kind === 'needs' && x.a === 'memory' && x.s > 0.3));
});
await test('the same words after another talk do not mean the same', () => {
  const a = talk('Freedom and security pull against each other.', '>They are the same thing in the end.'), b = talk('The king rules the country.', '>They are the same thing in the end.');
  assert.ok(link(a, 'like').a === 'freedom' && link(b, 'like').a === 'country');
});
await test('an old subject recedes when the talk turns, and everything goes in silence', () => {
  const c = talk('Yeast makes the bread rise in the oven.', 'Never mind. The king rules the country.'); assert.ok(!c.present.some((i) => i.key === 'yeast')); assert.ok(c.present.some((i) => i.key === 'king'));
  for (let i = 0; i < 6000; i++) c.tick(0.1); assert.equal(c.ideas.size, 0); assert.equal(c.reading(), null);
});
await test('the lists stay bounded', () => { const c = new Context(); for (let i = 0; i < 400; i++) for (const x of D.read(`The thing${i}a fights the thing${i}b in house${i}c.`)) c.take(x, {}); assert.ok(c.ideas.size <= 12 && c.links.length <= 16); });
await test('relations have their meaning in space', () => {
  for (const seed of [1, 2, 3]) {
    const needs = form(talk('The roof needs the wall.'), 9, seed); assert.ok(part(needs, 'roof').y < part(needs, 'wall').y - 8, 'what needs stands on what it needs'); assert.ok(part(needs, 'wall').n > part(needs, 'roof').n);
    const over = form(talk('The king rules the country.'), 9, seed); assert.ok(part(over, 'king').y < part(over, 'country').y - 8); assert.ok(part(over, 'king').n > part(over, 'country').n);
    const held = form(talk('The nucleus sits inside the cell.'), 9, seed), d = Math.hypot(part(held, 'nucleus').x - part(held, 'cell').x, part(held, 'nucleus').y - part(held, 'cell').y); assert.ok(d < 4 && part(held, 'cell').open > 0.8);
    const gap = (f) => { const [a, b] = f.parts; return Math.hypot(a.x - b.x, a.y - b.y) - a.r - b.r; };
    assert.ok(gap(form(talk('The bees work together with the orchard.'), 9, seed)) < 0); assert.ok(gap(form(talk('The moon has nothing to do with the orchard.'), 9, seed)) > 8);
  }
});
await test('the same meaning has more than one shape', () => { const at2 = (s) => { const f = form(talk('Freedom and security pull against each other.'), 9, s); return Math.atan2(f.parts[1].y - f.parts[0].y, f.parts[1].x - f.parts[0].x); }; assert.ok(new Set([1, 2, 3, 4, 5].map((s) => at2(s).toFixed(1))).size >= 3); });
await test('an opened body never has its hole under its eyes: two marks over a curve would be a face', async () => {
  let opened = 0, faces = 0;
  for (let seed = 0; seed < 24; seed++) for (const words of [['The nucleus sits inside the cell.'], ['The river feeds the valley.', 'And the valley shelters the village.']]) {
    const l = new Living(new MotionEngine(), { without: ["stage"], name: `n${seed}` }); l.feel({ activity: 'responding', concept: 'responding', priority: 'communication', intensity: 0.4, condition: [], others: [] });
    for (const [i, text] of words.entries()) { l.hear({ type: 'said', turn: i, text, final: true }); for (let f = 0; f < 600; f++) { l.frame(1 / 60); if (f % 6) continue;
      const s = l.engine.skin, hole = s.loops.filter((q) => q.area > 25).map(({ pts }) => [Math.min(...pts.map((p) => p[0])), Math.max(...pts.map((p) => p[0])), Math.min(...pts.map((p) => p[1]))]);
      if (hole.length) { opened++; if (hole.some(([x0, x1, y0]) => y0 > s.face[1] + 1 && (x0 + x1) / 2 > s.face[0] - 8 && (x0 + x1) / 2 < s.face[0] + 8)) faces++; } } }
  }
  assert.ok(opened > 1000, `opened ${opened}`); assert.ok(faces / opened < 0.005, `a face in ${faces} of ${opened}`);
});
await test('no news changes nothing, and no meaning means no form', () => {
  const c = talk('The king rules the country.'), f = form(c); assert.equal(f.aim(c), 'keep'); assert.equal(f.aim(c), 'keep');
  const none = form(new Context()); assert.equal(none.hold, 0); assert.ok(!none.live);
});
await test('without a talk the body is the old body, number for number', () => {
  const run = (withForm) => { const b = new Organism(), v = new Nerve(), e = new MotionEngine(); if (withForm) { b.form = new Form('neuro'); } v.feel({ activity: 'reasoning', concept: 'reasoning', priority: 'foreground', intensity: 0.5, condition: [], others: [] }); for (let i = 0; i < 1200; i++) b.advance(1 / 60, v, e); return Array.from(b.p); };
  assert.deepEqual(run(true), run(false));
});
await test('what is new in the bubble is told once, and what is taken back is', () => {
  let s = B.start(); const all = [], step = (next) => { const e = between(s, next); all.push(...e.map((x) => x.type)); s = next; return e; };
  step(B.heard(s, { utterance: 'u1', text: 'the king', final: false })); const e = step(B.heard(s, { utterance: 'u1', text: 'The king rules.', final: true })); assert.ok(e[0].final);
  step(B.spoken(s, { turn: 'v1', n: 0, text: 'Yes.', utterance: 'u1' })); const two = step(B.spoken(s, { turn: 'v1', n: 1, text: 'He does.', utterance: 'u1' })); assert.equal(two[0].text.slice(two[0].from).trim(), 'He does.');
  assert.deepEqual(between(s, s), []); step(B.heard(s, { utterance: 'u2', text: 'noise', final: false })); assert.equal(step(B.heard(s, { utterance: 'u2', text: '', final: true }))[0].type, 'unsaid');
  let t = B.sent(B.start(), 'hello there'); const t2 = B.talked(t, { said: 'Hi.', turn: 'x' }); assert.equal(between(t, t2)[0].type, 'reply'); assert.deepEqual(between(t2, B.forgot(t2, 'x')).map((x) => x.type), ['forget']); assert.deepEqual(between(t2, B.start()).map((x) => x.type), ['forget']);
});
const flush = async () => { for (let i = 0; i < 8; i++) await 0; };
await test('a question interrupts what was still being told; words taken back leave nothing', async () => {
  const c = new C.Converse(); c.hear({ type: 'reply', turn: 1, text: 'The seed becomes a tree. The tree shelters the bird. The bird carries the seed. The wind feeds the fire.', from: 0 }); for (let i = 0; i < 20; i++) c.tick(0.1);
  assert.ok(c.queue.length); c.hear({ type: 'said', turn: 2, text: 'What about the river and the sea?', final: true }); assert.ok(c.queue.every((q) => q.who === 'you'));
  const d = new C.Converse(), before = JSON.stringify(d.ctx.save()); d.hear({ type: 'said', turn: 1, text: 'The king rules the country, and', final: false }); assert.ok(d.ctx.ideas.size); d.hear({ type: 'unsaid', turn: 1 }); assert.equal(JSON.stringify(d.ctx.save()), before);
});
await test('a draft is never sent, and forgetting empties everything', async () => {
  const asked = [], c = new C.Converse({ ask: async (b) => { asked.push(b); return null; } }); c.hear({ type: 'draft', text: 'The secret lies inside the drawer, and the key' }); for (let i = 0; i < 40; i++) c.tick(0.1); await flush(); assert.equal(asked.length, 0); assert.ok(c.ctx.ideas.size);
  c.hear({ type: 'forget' }); assert.equal(c.ctx.ideas.size + c.queue.length + c.form.memory.size, 0); assert.equal(c.said, ''); assert.ok(!JSON.stringify([c.ctx, c.queue, c.form.parts.filter((p) => p.want > 0)]).includes('secret'));
});
await test('late, broken and missing replies of the server change nothing but the source', async () => {
  for (const ask of [null, async () => null, async () => ({ status: 'ok', readings: 'x' }), async () => ({ status: 'ok', source: 'meaning', readings: [{ axes: { a: NaN }, latent: [], sketch: [] }] }), async () => { throw new Error('down'); }, () => new Promise(() => {})]) {
    const c = new C.Converse({ ask }); c.hear({ type: 'said', turn: 1, text: 'The king rules the country.', final: true }); for (let i = 0; i < 40; i++) { c.tick(0.1); await flush(); } assert.equal(link(c.ctx, 'over')?.a, 'king');
  }
  const c = new C.Converse({ ask: async (b) => (b.ideas ? { status: 'ok', links: [{ a: 'nobody', kind: 'in', b: 'king' }, { a: 'king', kind: 'against', b: 'country' }, { a: 'king', kind: '<b>', b: 'country' }] } : null) });
  c.hear({ type: 'reply', turn: 1, text: 'The king rules the country.', from: 0 }); for (let i = 0; i < 80; i++) { c.tick(0.1); await flush(); } assert.equal(link(c.ctx, 'against')?.a, 'country'); assert.ok(!c.ctx.ideas.has('nobody'));
});
const run = async (c, seconds) => { for (let i = 0; i < seconds * 10; i++) { c.tick(0.1); await flush(); } };
await test('writing while a reply is being told does not lose the reply', async () => {
  const reply = { type: 'reply', turn: 1, text: 'The river feeds the valley. The valley shelters the village. The harbour needs the ocean.', from: 0 };
  const plain = new C.Converse(), c = new C.Converse(); plain.hear(reply); c.hear(reply); await run(plain, 1); await run(c, 1);
  c.hear({ type: 'draft', text: 'What about the mountain,' }); await run(c, 6); await run(plain, 6); assert.ok(c.ctx.ideas.has('mountain') && c.ctx.ideas.has('harbour'));
  c.hear({ type: 'draft', text: 'What about the mountain, and the glacier,' }); assert.ok(c.ctx.ideas.has('harbour') && c.ctx.ideas.has('glacier'));
  c.hear({ type: 'draft', text: '' }); assert.deepEqual([...c.ctx.ideas.keys()].sort(), [...plain.ctx.ideas.keys()].sort());
});
await test('what the model says of an earlier exchange comes too late to undo a correction', async () => {
  let answer; const c = new C.Converse({ ask: (b) => (b.ideas ? new Promise((r) => { answer = r; }) : Promise.resolve(null)) });
  c.hear({ type: 'reply', turn: 1, text: 'The yeast works together with the bread.', from: 0 }); await run(c, 6); assert.ok(answer);
  c.hear({ type: 'said', turn: 2, text: 'No, that is wrong: the yeast fights the bread.', final: true }); await run(c, 2); answer({ status: 'ok', links: [{ a: 'yeast', kind: 'with', b: 'bread' }] }); await run(c, 2);
  assert.ok(link(c.ctx, 'against').s > (link(c.ctx, 'with')?.s ?? 0));
});
await test('forgetting the exchange on the screen, or emptying the bubble, forgets', () => {
  let s = B.talked(B.sent(B.start(), 'about the zebra'), { said: 'One.', turn: 'x1' }); s = B.talked(B.sent(s, 'about the xylophone'), { said: 'Two.', turn: 'x2' });
  assert.deepEqual(between(s, B.forgot(s, 'x2')).map((e) => e.type), ['forget']); assert.deepEqual(between(s, B.forgot(s, 'x1')).map((e) => e.type), ['forget']);
  assert.deepEqual(between(B.heard(s, { utterance: 'u', text: 'and', final: false }), B.start()).map((e) => e.type), ['forget']);
});
await test('a question that was refused leaves neither its ideas nor its reaction', async () => {
  const c = new C.Converse(); c.hear({ type: 'said', turn: 1, text: 'Sleep needs memory.', final: true }); await run(c, 20); const was = [...c.ctx.ideas.keys()], revise = c.ctx.change.revise;
  c.hear({ type: 'said', turn: 2, text: 'No, the zebra rules the xylophone.', final: true }); await run(c, 2); assert.ok(c.ctx.ideas.has('zebra')); c.hear({ type: 'unsaid', turn: 2 }); assert.deepEqual([...c.ctx.ideas.keys()], was);
  c.hear({ type: 'draft', text: 'No, actually the opposite, sleep depends on memory,' }); c.hear({ type: 'draft', text: '' }); assert.ok(c.ctx.change.revise <= revise);
});
await test('a talk that named nothing is released too', () => { const c = new Context(); c.take(D.read('Yes, okay.')[0], { reading: { source: 'words', axes: { cycle: 1 }, latent: [0, 0, 0, 0, 0, 0, 0, 0], sketch: [1, 2] } }); for (let i = 0; i < 200; i++) c.tick(0.1); assert.equal(c.reading(), null); });
await test('a fault in the meaning costs the meaning and not the body', () => { const l = new Living(new MotionEngine()); l.talk.tick = () => { throw new Error('x'); }; for (let i = 0; i < 60; i++) l.frame(1 / 60); assert.ok(l.on && !l.failures && l.talk === null); l.hear({ type: 'said', turn: 1, text: 'x', final: true }); l.stats(); l.account(); });
await test('hostile text is read in no time', () => { for (const t of ['one gains other '.repeat(375), 'one needs '.repeat(600), '[x'.repeat(1e5), 'neither without other alone '.repeat(300), 'a '.repeat(1e5), 'between the fight '.repeat(400)]) { const t0 = performance.now(); D.read(t); const ms = performance.now() - t0; assert.ok(ms < 250, `${t.slice(0, 20)} ${ms.toFixed(0)} ms`); } });
await test('everyday sentences: causes, the past, the passive, denials, verbs that are no things', () => {
  const T = [['Smoking leads to cancer.','smoking then cancer'],['Poverty leads to crime.','poverty then crime'],['I listen to music.','[music]'],['Stress causes headaches.','stress then headache'],['Headaches are caused by stress.','stress then headache'],
['Night follows day.','day then night'],['The orchestra follows its conductor.','conductor over orchestra'],['Rain turns the soil into mud.','soil then mud'],['No kite flies without wind.','kite needs wind'],['Plants cannot grow without light.','plant needs light'],
['Kids like candy.',''],['The book on the table belongs to my brother.','book in brother'],['There is no conflict between science and religion.',''],['There is no difference between science and religion.','science like religion'],["Cats don't fight dogs.",''],
['The manager reports to the director.','director over manager'],['Prices rise.','[price]'],['Plants die.','[plant]'],['The climate suffers.','[climate]'],['The plant needed water.','plant needs water'],['The village depended on the river.','village needs river'],
['The king controlled the army.','king over army'],['The army was controlled by the king.','king over army'],['The box contained a letter.','letter in box'],['The sky is blue.','[sky]'],
['The heart needs blood to work.','heart needs blood'],['The law is a kind of promise.','law like promise'],['The bridge connects the island to the coast.','bridge with island'],['The moon has nothing to do with the orchard.','moon apart orchard'],['The virus attacks the cell.','virus against cell']];

  for (const [t, want] of T) { const [c] = D.read(t), got = c.relations.map((r) => `${c.ideas[r.a].key ?? 'it'} ${r.kind} ${c.ideas[r.b].key ?? 'it'}`), ids = `[${c.ideas.map((i) => i.key)}]`; assert.ok(want === '' ? !got.length : want.startsWith('[') ? ids === want : got.includes(want), `${t} gave ${got} ${ids}`); }
  for (const w of ['virus viruses', 'movie movies', 'headache headaches', 'gas gases', 'tomato tomatoes', 'house houses', 'church churches', 'box boxes', 'city cities', 'bias biases', 'shoe shoes', 'bus buses', 'nurse nurses']) { const [a, b] = w.split(' '); assert.equal(D.keyOf(a), D.keyOf(b)); }
  for (const [t, w] of [['So how does the heart pump blood?', 'ask'], ['Right, but why does it matter?', 'ask'], ['Wait, what does the nucleus do?', 'ask'], ['No one knows the answer.', 'say'], ['Sorry, I do not understand this.', 'say'], ['No, the cell is smaller.', 'correct'], ['So the heart needs blood.', 'conclude']]) assert.equal(D.read(t)[0].move, w, t);
});
await test('a withdrawal does not tell the exchange before it again', () => {
  const one = B.talked(B.sent(B.start(), 'about the zebra'), { said: 'One.', turn: 'x1' }); const s = B.heard(one, { utterance: 'u2', text: 'and the', final: false });
  assert.deepEqual(between(s, B.heard(s, { utterance: 'u2', text: '', final: true })).map((e) => e.type), ['unsaid']);
});
await test('a reading of the server reaches the context', async () => {
  const axes = Object.fromEntries(X.AXES.map((a) => [a, 0.2])), c = new C.Converse({ ask: async (b) => (b.texts ? { status: 'ok', source: 'meaning', readings: b.texts.map(() => ({ axes, latent: Array(8).fill(0.1), sketch: Array(48).fill(3) })) } : null) });
  c.hear({ type: 'said', turn: 1, text: 'The king rules the country.', final: true }); await run(c, 3); assert.equal(c.ctx.reading()?.source, 'meaning');
});
await test('what is being written keeps nothing from fading, on a page in view or hidden', async () => {
  const c = new C.Converse(); let wall = 0; c.clock = () => wall; const go = async (s) => { for (let i = 0; i < s * 10; i++) { wall += 100; c.tick(0.1); } await flush(); };
  c.hear({ type: 'said', turn: 1, text: 'The king fights the country.', final: true }); await go(3); c.hear({ type: 'said', turn: 2, text: 'No, the king rules the country.', final: true }); await go(2); c.hear({ type: 'draft', text: 'And the queen,' }); const was = c.ctx.change.revise;
  for (let i = 0; i < 10; i++) { await go(3); c.hear({ type: 'draft', text: `And the queen, word ${i},` }); } assert.ok(was > 0.1 && c.ctx.change.revise < 0.05);
  wall += 3600e3; c.tick(0.1); c.hear({ type: 'draft', text: '' }); c.tick(3); assert.equal(c.ctx.ideas.size, 0);
  const d = new C.Converse(); wall = 0; d.clock = () => wall; d.hear({ type: 'reply', turn: 1, text: 'The river feeds the valley. The valley shelters the village. The harbour needs the ocean.', from: 0 }); d.tick(0.1); wall += 50e3; d.tick(0.1); assert.ok(d.ctx.ideas.has('harbour') && !d.queue.length);
  // coming back reads a draft again once, not once for each clause that waited
  const e = new C.Converse(); let commits = 0; wall = 0; e.clock = () => wall; const was2 = e.commit.bind(e); e.commit = (f) => { commits++; was2(f); };
  e.hear({ type: 'reply', turn: 1, text: 'The river feeds the valley. The valley shelters the village. The harbour needs the ocean.', from: 0 }); e.tick(0.1); e.hear({ type: 'draft', text: 'And the queen,' }); const waiting = e.queue.length; commits = 0; wall += 50e3; e.tick(0.1); assert.ok(waiting > 1 && commits === 1 && e.ctx.ideas.has('harbour'), `${waiting} ${commits}`);
});
await test('a fault in the form costs the form and not the body', () => { const l = new Living(new MotionEngine()); l.talk.form.tick = () => { throw new Error('x'); }; for (let i = 0; i < 60; i++) l.frame(1 / 60); assert.ok(l.on && !l.failures && !l.body.form); });
await test('sentences a reviewer made up', () => { for (const [t, want] of [['Whales are mammals.', 'whale like mammal'], ['Birds eat seeds.', '[bird,seed]'], ['The cellar lies beneath the kitchen.', 'kitchen over cellar'], ['The lawyer opposed the judge.', 'lawyer against judge'], ['Rome competed with Carthage.', 'rome against carthage'], ['The cabin is far from the town.', 'cabin apart town'], ['Cats and mice are enemies.', 'cat against mice'], ['Children like ice cream.', ''], ['Oil does not mix with vinegar.', '']]) { const [c] = D.read(t), got = c.relations.map((r) => `${c.ideas[r.a].key} ${r.kind} ${c.ideas[r.b].key}`), ids = `[${c.ideas.map((i) => i.key)}]`; assert.ok(want === '' ? !got.length : want.startsWith('[') ? ids === want : got.includes(want), `${t} gave ${got} ${ids}`); } });
await test('requests stay small', async () => { const sizes = [], c = new C.Converse({ ask: async (b) => { sizes.push(new TextEncoder().encode(JSON.stringify(b)).length); return null; } }); c.hear({ type: 'reply', turn: 1, text: 'Die größte Änderung überhaupt läßt sich hier schön erklären, und das Öl fließt über den Fluß. '.repeat(40), from: 0 }); for (let i = 0; i < 600; i++) { c.tick(0.1); await flush(); } assert.ok(sizes.length && Math.max(...sizes) <= 1024, String(Math.max(...sizes))); });
await test('nothing of a talk is kept for the next page', () => { const box = new Map(), l = new Living(new MotionEngine(), { store: { getItem: (k) => box.get(k) ?? null, setItem: (k, v) => box.set(k, v), removeItem: (k) => box.delete(k) } }); l.hear({ type: 'said', turn: 1, text: 'The zebra rules the xylophone.', final: true }); for (let i = 0; i < 300; i++) l.frame(1 / 60); assert.ok(l.talk.ctx.ideas.has('zebra')); l.keep(); assert.ok(!/zebra|xylophone/.test([...box.values()].join())); assert.ok(!/zebra|xylophone/.test(JSON.stringify([l.stats(), l.account()]))); });
await test('an hour of contradictory talk: sound, bounded and still the same body', async () => {
  const l = new Living(new MotionEngine()), v = ['rules', 'fights', 'is inside', 'needs', 'becomes', 'is like', 'has nothing to do with'], w = ['river', 'king', 'bread', 'engine', 'storm', 'letter', 'garden']; let least = 9e9, most = 0;
  l.feel({ activity: 'responding', concept: 'responding', priority: 'communication', intensity: 0.4, condition: [], others: [] });
  for (let s = 0; s < 1200; s++) { if (s % 3 === 0) l.hear({ type: s % 2 ? 'said' : 'reply', turn: s, text: `The ${w[s * 5 % 7]} ${v[s * 3 % 7]} the ${w[(s * 5 + 3) % 7]}.`, final: true, from: 0 }); for (let f = 0; f < 20; f++) l.frame(1 / 20); await 0; const a = Math.abs(l.engine.skin.loops.reduce((t, q) => t + q.area, 0)) / (l.body.room?.k ?? 1) ** 2; least = Math.min(least, a); most = Math.max(most, a); }
  assert.ok(l.on && !l.failures, l.fault); assert.ok(least > 1300 && most < 4200, `area ${least} to ${most}`);
});
console.log(`semantic_check: ok (${n})`);
