// Drawings kept for the owner (LIVING L1, ADR-114 item 5): variants of four activity scenes that are NOT shipped. They
// live here, in the tests, so no page reaches them and Pocket does not precache them; character_check.mjs holds every
// rule of a scene for each of them, and the review pages draw them through the same planner. kept(canonical.KIT)
// gives the drawings; drawVariant(canonical, name, key) draws one in place of the shipped scene, and
// drawVariant(canonical, name) puts the shipped one back. No imports: the caller passes the canonical module, so a
// page and the tests use the one the planner uses.
export function kept({ g, S, roles, creature, lift, floor, BASE, FLOOR }, DOODLES) {
  const peak = (x0, x1, apex) => g.poly([[x0, FLOOR], apex, [x1, FLOOR]]);   // open: the ground is its base
  return {
    achievement: {
      // on the summit by the flag (the owner's words): a flat-topped peak it sits on, the flag beside it, a lower peak
      // behind; its seat raised to the summit (the ground stroke stays where it is: a change of scene morphs the body
      // up onto the summit or down to the ground)
      summit: () => {
        const P = 56;
        return { roles: roles({ standing: 'm0 m1 m2 a0' }), indicator: ['m0', 'm1', 'm2', 'a0'], indicatorScale: 1, focus: ['a0'], seat: 'm0',
          slots: lift({ ...creature(38, P - 2), ground: floor(),
            m0: S(g.poly([[8, FLOOR], [17, P], [69, P], [80, FLOOR]])),
            m1: S(g.poly([[76.9, 76], [88, 50], [99, FLOOR]])),
            m2: S(g.line(64, P, 64, 12)),
            a0: S(g.poly([[64, 12], [81, 15], [75, 19], [81, 24], [64, 24]], true), 'purple', { fill: true, anims: [{ k: 'swing', amp: 5, period: 1.6, ox: 64, oy: 18 }] }) }) };
      },
      // on the ground with the flag planted right beside it, taller than it; a small peak behind it is the place
      planted: () => ({ roles: roles({ standing: 'm0 m1 m2 a0' }), indicator: ['m0', 'm1', 'a0'], indicatorScale: 1, focus: ['a0'],
        slots: lift({ ...creature(24, BASE), ground: floor(),
          m0: S(g.line(53, FLOOR, 53, 22)),
          m1: S(peak(59, 97, [78, 56])),
          m2: S(g.poly([[71.5, 65], [74.5, 69], [78, 65], [81.5, 69], [84.5, 65]]), 'ink', { width: 'fine' }),
          a0: S(g.poly([[53, 22], [72, 25], [65.5, 29.5], [72, 35], [53, 35]], true), 'purple', { fill: true, anims: [{ k: 'swing', amp: 5, period: 1.6, ox: 53, oy: 28.5 }] }) }) }),
      // the shipped scene whose 22 px indicator keeps the flag: the flag a third larger, and named among the marks the
      // indicator keeps (today's indicator, and the shipped one, drop it: a triangle on a stick reads as a tent)
      flagKept: () => {
        const c = DOODLES.achievement(), [x, y] = c.slots.a0.shape.pts[0];
        const a0 = { ...c.slots.a0, shape: g.transform(c.slots.a0.shape, { scale: 1.35, ox: x, oy: y }),
          anims: c.slots.a0.anims.map((an) => ({ ...an, ox: x + (an.ox - x) * 1.35, oy: y + (an.oy - y) * 1.35 })) };
        return { ...c, indicator: [...c.indicator, 'a0'], slots: { ...c.slots, a0 } };
      },
    },
    computing: {
      // a desktop screen on its stand with code on it: a slash between two mint angle brackets
      monitor: () => ({ roles: roles({ standing: 'm0 m1 m2', spark: 'a0 a1' }), indicator: ['m0', 'm1', 'm2', 'a0', 'a1'], indicatorScale: 1, focus: ['m0'],
        slots: lift({ ...creature(22, BASE), ground: floor(),
          m0: S(g.roundRect(50, 38, 44, 31, 4)),
          m1: S(g.poly([[72, 69], [72, 80], [62, 80], [82, 80]])),
          m2: S(g.line(74.5, 47, 69.5, 60), 'ink', { width: 'fine' }),
          a0: S(g.poly([[64, 48.5], [58.5, 53.5], [64, 58.5]]), 'mint', { anims: [{ k: 'twinkle', amp: 0.2, period: 1.6 }] }),
          a1: S(g.poly([[80, 48.5], [85.5, 53.5], [80, 58.5]]), 'mint', { anims: [{ k: 'twinkle', amp: 0.2, period: 1.6, phase: 0.5 }] }) }) }),
    },
    discovery: {
      // today's rocket as drawn today (its size, its place low over the ground, its small quick bob), the creature beside it
      lowRocket: () => {
        const rocket = (s) => g.transform(g.transform(s, { rot: 38, ox: 50, oy: 46 }), { dx: 28, dy: 7 });
        const fly = [{ k: 'bob', amp: 1.8, period: 1.4 }];
        return { roles: roles({ standing: 'm0 m1 m2 m3 a0' }), indicator: ['m0', 'm1', 'm2'], indicatorScale: 1, focus: ['m0'],
          slots: lift({ ...creature(22, BASE), ground: floor(),
            m0: S(rocket(g.smoothClosed([[50, 12], [58, 24], [60, 42], [57, 58], [43, 58], [40, 42], [42, 24]], 8)), 'ink', { anims: fly }),
            m1: S(rocket(g.circle(50, 34, 4.6)), 'ink', { anims: fly }),
            m2: S(rocket(g.poly([[42, 46], [33, 58], [42, 58]]))),
            m3: S(rocket(g.poly([[58, 46], [67, 58], [58, 58]]))),
            a0: S(rocket(g.poly([[45, 60], [50, 72], [55, 60]], true)), 'yellow', { fill: true, anims: [{ k: 'twinkle', amp: 0.3, period: 0.5 }] }) }) };
      },
      // without a rocket: it has found something new on the ground beside it, a cut gem that shines (not a bulb over
      // its head, not a star in the sky, not a map); the yellow glints flicker
      found: () => {
        const glint = (x0, y0, x1, y1, ph) => S(g.line(x0, y0, x1, y1), 'yellow', { anims: [{ k: 'twinkle', amp: 0.35, period: 1.4, phase: ph }] });
        return { roles: roles({ standing: 'm0 m1 m2', spark: 'a0 a1 a2' }), indicator: ['m0', 'm1', 'm2'], indicatorScale: 1, focus: ['m0'],
          slots: lift({ ...creature(22, BASE), ground: floor(),
            m0: S(g.poly([[60, 58], [78, 58], [86, 67], [69, 85], [52, 67]], true)),
            m1: S(g.line(52, 67, 86, 67), 'ink', { width: 'fine' }),
            m2: S(g.poly([[60, 58], [64.5, 67], [69, 85], [73.5, 67], [78, 58]]), 'ink', { width: 'fine' }),
            a0: glint(69, 49, 69, 40, 0), a1: glint(55, 52, 49, 46, 0.33), a2: glint(83, 52, 89, 46, 0.66) }) };
      },
    },
  };
}
export function drawVariant(canonical, name, key = null) {
  const by = kept(canonical.KIT, canonical.DOODLES)[name] ?? {};
  if (!Object.hasOwn(canonical.DOODLES, name) || (key !== null && !Object.hasOwn(by, key))) throw new Error(`no kept variant ${name} ${key}`);
  canonical.CANONICAL[name] = key === null ? canonical.DOODLES[name] : by[key];
}
