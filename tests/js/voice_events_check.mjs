// Review 6 H-1: the voice client's event cursor. A forget can remove events from the hub's buffer before a client
// received them; the client then advanced only to the last event it got, so every poll asked for the removed ones
// again and was answered at once (a loop without a pause). It now advances to the response's `seq` (the server's own
// count), except when a "forgotten" event moved it to a fresh session in the same batch.
import assert from "node:assert/strict";
import { VoiceClient } from "../../src/neuroscifi/voice/web/voice-client.mjs";

function transport(responses) {
  const asked = [];
  return {
    asked,
    kind: "console",
    async get(op, query) {
      assert.equal(op, "events");
      asked.push({ ...query });
      const next = responses.shift();
      if (!next) return { events: [], seq: query.since, active: false };     // ends the loop
      return typeof next === "function" ? next(query) : next;
    },
    async post() { return {}; },
  };
}

{   // a forget removed events 3..5 before this client received them: the server says seq 5 and hands out nothing
  const t = transport([{ events: [], seq: 5, active: true }, { events: [{ seq: 6, type: "notice", text: "x" }], seq: 6,
                                                               active: true }]);
  const c = new VoiceClient(t, { deviceId: "dev-check-1" });
  c.session = "s1"; c.since = 2;
  await c._poll();
  assert.deepEqual(t.asked.map((q) => q.since), [2, 5, 6], "the cursor follows the server's seq, not only the events");
  assert.equal(c.since, 6);
}
{   // a response without a usable seq (an older server) keeps the old rule: the last event received
  const t = transport([{ events: [{ seq: 3, type: "notice", text: "x" }], active: true }]);
  const c = new VoiceClient(t, { deviceId: "dev-check-2" });
  c.session = "s1"; c.since = 2;
  await c._poll();
  assert.deepEqual(t.asked.map((q) => q.since), [2, 3]);
}
{   // a forgotten conversation moves the client to a fresh session at 0: the old session's seq must not follow it
  const t = transport([{ events: [{ seq: 7, type: "forgotten", new_session: "s2" }], seq: 9, active: true },
                       { events: [{ seq: 1, type: "notice", text: "y" }], seq: 1, active: true }]);
  const c = new VoiceClient(t, { deviceId: "dev-check-3" });
  c.session = "s1"; c.since = 6;
  await c._poll();
  assert.deepEqual(t.asked.map((q) => [q.session, q.since]), [["s1", 6], ["s2", 0], ["s2", 1]]);
}
console.log("voice events check ok");
