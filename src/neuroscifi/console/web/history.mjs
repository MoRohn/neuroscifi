// Research history as a quiet list (LIVING S3b, ADR-120; the owner's answer 3: "History becomes a quiet list."). What
// one item of the list says, in words, without the page: tests/js/history_check.mjs walks it. console.js draws it
// (renderTaskList) and adds the item's buttons (taskActions, unchanged). Every fact the table's six columns showed stays
// visible on the item: line 1 the question; line 2 the status word, "no worker yet" when it applies, when it was asked
// (exact UTC time), where it came from and the kind of research; then the buttons.

export const TASK_LABELS = { queued: 'Queued', discovering: 'Discovering', reading: 'Reading', evaluating: 'Evaluating',
                             synthesizing: 'Synthesizing', acting: 'Acting', completed: 'Completed', partial: 'Partial', failed: 'Failed', cancelled: 'Cancelled' };
export const TERMINAL = ['completed', 'partial', 'failed', 'cancelled'];
export const isActive = (t) => !TERMINAL.includes(t.status) && !t.proposed;

// the server returns the newest 100 (loadTaskList asks for ?limit=100); a full list says so under it
export const HISTORY_LIMIT = 100;
export const HISTORY_NAME = 'Research tasks, newest first';
// the list's attributes: role="list" keeps its semantics in Safari with VoiceOver, which drops them for a list drawn
// without markers (list-style: none)
export const HISTORY_LIST = { class: 'history', role: 'list', 'aria-label': HISTORY_NAME };
export const HISTORY_FULL = 'The newest 100 are shown.';
export const NO_WORKER = 'no worker yet';

export function taskLabel(t) {
  if (t.proposed) return 'Proposed (awaiting your approval)';
  const label = TASK_LABELS[t.status] ?? t.status;
  return t.cancel_requested && isActive(t) ? `${label} · cancelling` : label;
}

export function taskTone(t) {
  if (t.status === 'completed') return 'ok';
  if (t.status === 'partial' || t.status === 'failed') return 'warn';
  if (t.status === 'cancelled' || t.status === 'queued' || t.proposed) return 'neutral';
  return 'info';
}

export function originLabel(t) {
  if (t.origin_label) return t.origin_label;   // the backend's own wording when it provides one
  const o = t.origin ?? '';
  if (t.family || o.startsWith('pocket')) return 'Pocket device';
  if (o.startsWith('monitor:')) return `Monitor #${o.slice(8)}`;
  if (o.startsWith('refresh:')) return `Refresh of knowledge #${o.slice(8)}`;
  if (o.startsWith('refresh-owner:')) return `Refresh of knowledge #${o.slice(14)}`;
  return { console: 'Owner console', cli: 'Command line', mcp: 'MCP client', curiosity: 'Curiosity (autonomous)' }[o] ?? o;
}

// One item: `time` and `kind` are the console's own formatters (fmtTime, modeLabel); `noWorker` its workerMissing(t).
// The tone only shapes the small mark before the status word (grayscale; the warn tone for Partial and Failed).
export function historyItem(t, { noWorker = false, time, kind }) {
  return {
    id: t.id,
    question: t.objective,
    status: taskLabel(t),
    tone: taskTone(t),
    noWorker: Boolean(noWorker),
    facts: [time(t.created_at), originLabel(t), kind(t.mode)],
  };
}

// The sentence under the list, or null: only while the list holds the server's whole answer and that answer is full.
export function historyFoot(shown, listed) {
  return listed >= HISTORY_LIMIT && shown >= HISTORY_LIMIT ? HISTORY_FULL : null;
}
