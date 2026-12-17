// Accessibility adapter (docs/presence/ACCESSIBILITY.md): live-region announcements. The entity always moves (owner
// decision 2026-12-15, ADR-148): the system's reduced-motion setting does not stop it, so nothing here decides that.
// Polite for ordinary changes; assertive only for a new question to the person (urgency). Announcements are coalesced (the
// latest wins) and rate-limited so rapid state changes never flood a screen reader.

// Whether a change of the entity's words interrupts a screen reader (DAY1-A03): only a new question to the person does.
// The same question with another "Also: …" (a research step beside it), and every other change, are said politely.
// last: the key of the question said last (or null); returns { assertive, key } (key: the question now, or null).
export function urgency(intent, last = null) {
  const asking = intent?.priority === 'user_critical';
  const key = asking ? JSON.stringify([intent.concept ?? null, intent.label ?? null, intent.detail ?? null]) : null;
  return { assertive: asking && key !== last, key };
}

export class Announcer {
  constructor(polite, assertive, { minGapMs = 1500 } = {}) {
    this.polite = polite;
    this.assertive = assertive;
    this.minGap = minGapMs;
    this.last = 0;
    this.lastText = '';
    this.timer = 0;
    this.pending = null;
  }

  say(text, { assertive = false } = {}) {
    if (text === this.lastText && !this.pending) return;
    // a new question waiting for its turn keeps its interruption when a later change of the words takes its place
    this.pending = { text, assertive: assertive || !!this.pending?.assertive };
    if (this.timer) return;
    const wait = Math.max(0, this.last + this.minGap - Date.now());
    this.timer = setTimeout(() => this.flush(), wait);
  }

  flush() {
    this.timer = 0;
    const p = this.pending;
    this.pending = null;
    if (!p || p.text === this.lastText) return;
    this.last = Date.now();
    this.lastText = p.text;
    (p.assertive ? this.assertive : this.polite).textContent = p.text;
    (p.assertive ? this.polite : this.assertive).textContent = '';
  }

  dispose() { clearTimeout(this.timer); this.timer = 0; }
}
