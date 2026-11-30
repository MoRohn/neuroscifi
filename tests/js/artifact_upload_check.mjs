// The console's upload from the "Made and kept" page (src/neuroscifi/console/web/artifacts.mjs, sendFile): a chunk
// answered 503 is sent once more after Retry-After (bounded), a finish answered "another file is being kept" (409) or
// 503 is sent again (bounded: FINISH_TRIES in all, FINISH_PAUSE apart; the server keeps the upload), and an upload
// that fails is cancelled at once, so the server lets go of it instead of holding it, and a place among its two
// unfinished uploads, for ten minutes. Every upload in flight is tracked, so overlapping picks are each cancelled when
// the page is left.
import assert from "node:assert/strict";
import { sendFile, RETRY_MAX, FINISH_TRIES, FINISH_PAUSE, uploadsInFlight } from "../../src/neuroscifi/console/web/artifacts.mjs";

class ApiError extends Error { constructor(status, message) { super(message); this.status = status; } }

const file = (bytes) => ({ name: "rain.csv", size: bytes.length,
  slice: (a, b) => ({ arrayBuffer: async () => bytes.slice(a, b).buffer }) });
const reply = (status, { retryAfter = null, error = null } = {}) => ({ status, ok: status >= 200 && status < 300,
  statusText: `status ${status}`, headers: { get: (k) => (k === "Retry-After" ? retryAfter : null) },
  json: async () => (error ? { error } : {}) });

// A fake console: the JSON routes (start, finish, cancel) through `api`, the chunks through `send`, all recorded.
// `finish`: the finish's answer every time, or a list of answers in turn (then kept); an Error is thrown.
const KEPT = { kept: true, artifact: { what: "a table" } };
function fake(chunkReplies, { finish = KEPT, id = "a" } = {}) {
  const calls = [], waits = [], progress = [];
  const api = async (method, path, body) => {
    calls.push(["api", path]);
    if (path === "/api/artifacts/uploads") return { upload: id.repeat(32), chunk_bytes: 4 };
    if (path.endsWith("/finish")) {
      const answer = Array.isArray(finish) ? (finish.shift() ?? KEPT) : finish;
      if (answer instanceof Error) throw answer;
      return answer;
    }
    if (path.endsWith("/cancel")) return { cancelled: true };
    throw new Error(`unexpected ${path}`);
  };
  const send = async (path, chunk) => { calls.push(["chunk", path, chunk.byteLength]); return chunkReplies.shift() ?? reply(200); };
  const options = { send, wait: async (s) => { waits.push(s); }, progress: (n) => progress.push(n) };
  return { c: { api, ApiError }, options, calls, waits, progress };
}
const route = `/api/artifacts/uploads/${"a".repeat(32)}`;
const data = new TextEncoder().encode("month,rain\n");   // 11 bytes: chunks of 4, 4, 3

// All goes well: start, three chunks in order, finish; nothing is cancelled and nothing waits.
{
  const f = fake([]);
  const out = await sendFile(file(data), f.c, f.options);
  assert.equal(out.kept, true);
  assert.deepEqual(f.calls, [["api", "/api/artifacts/uploads"], ["chunk", `${route}/chunk?offset=0`, 4],
    ["chunk", `${route}/chunk?offset=4`, 4], ["chunk", `${route}/chunk?offset=8`, 3], ["api", `${route}/finish`]]);
  assert.deepEqual(f.waits, []);
  assert.deepEqual(f.progress, [4, 8, 11]);
}

// "Instance busy" (503 with Retry-After: 2): the same chunk is sent once more after 2 seconds, and the upload goes on.
{
  const f = fake([reply(200), reply(503, { retryAfter: "2", error: "instance busy; retry" })]);
  const out = await sendFile(file(data), f.c, f.options);
  assert.equal(out.kept, true);
  assert.deepEqual(f.waits, [2]);
  assert.deepEqual(f.calls.filter((c) => c[0] === "chunk").map((c) => c[1]),
    [`${route}/chunk?offset=0`, `${route}/chunk?offset=4`, `${route}/chunk?offset=4`, `${route}/chunk?offset=8`]);
  assert.equal(f.calls.some((c) => c[1].endsWith("/cancel")), false);
}

// Retry-After is bounded (a huge or missing value waits RETRY_MAX or 1 second), and there is one retry only: a second
// 503 fails the upload, which is then cancelled.
{
  const f = fake([reply(503, { retryAfter: "86400" }), reply(503, { retryAfter: "1", error: "instance busy; retry" })]);
  await assert.rejects(sendFile(file(data), f.c, f.options), (e) => e instanceof ApiError && e.status === 503);
  assert.deepEqual(f.waits, [RETRY_MAX]);
  assert.ok(RETRY_MAX > 0 && RETRY_MAX <= 10);
  assert.equal(f.calls.filter((c) => c[0] === "chunk").length, 2);
  assert.deepEqual(f.calls.at(-1), ["api", `${route}/cancel`]);
  const g = fake([reply(503)]);
  await sendFile(file(data), g.c, g.options);
  assert.deepEqual(g.waits, [1]);
}

// A chunk refused (any other failure): no retry, the server's words are kept, and the upload is cancelled at once.
{
  const f = fake([reply(400, { error: "chunks come in order: the next starts at 0" })]);
  await assert.rejects(sendFile(file(data), f.c, f.options),
    (e) => e instanceof ApiError && e.status === 400 && e.message === "chunks come in order: the next starts at 0");
  assert.deepEqual(f.waits, []);
  assert.deepEqual(f.calls.map((c) => c[1]), ["/api/artifacts/uploads", `${route}/chunk?offset=0`, `${route}/cancel`]);
}

// The finish answered "another file is being kept" (409; the server keeps the upload) or "instance busy" (503): it is
// sent again FINISH_PAUSE seconds later, and the file's chunks are not sent again; nothing is cancelled.
{
  assert.ok(FINISH_TRIES >= 2 && FINISH_TRIES <= 5 && FINISH_PAUSE > 0 && FINISH_PAUSE <= 10);
  const kept = new ApiError(409, "another file is being kept; try again in a moment");
  const f = fake([], { finish: [kept, new ApiError(503, "instance busy; retry")] });
  assert.equal((await sendFile(file(data), f.c, f.options)).kept, true);
  assert.deepEqual(f.calls.filter((c) => c[1].endsWith("/finish")).length, 3);
  assert.equal(f.calls.filter((c) => c[0] === "chunk").length, 3);
  assert.deepEqual(f.waits, [FINISH_PAUSE, FINISH_PAUSE]);
  assert.equal(f.calls.some((c) => c[1].endsWith("/cancel")), false);
}

// Bounded: still busy after FINISH_TRIES finishes, the upload fails with the server's words and is cancelled.
{
  const busy = new ApiError(409, "another file is being kept; try again in a moment");
  const f = fake([], { finish: busy });
  await assert.rejects(sendFile(file(data), f.c, f.options), (e) => e === busy);
  assert.equal(f.calls.filter((c) => c[1].endsWith("/finish")).length, FINISH_TRIES);
  assert.equal(f.waits.length, FINISH_TRIES - 1);
  assert.deepEqual(f.calls.at(-1), ["api", `${route}/cancel`]);
}

// Any other failed finish (another 409, a 500): no retry, the upload is cancelled. The network gone while cancelling
// does not hide the first error.
{
  for (const failure of [new ApiError(409, "this file is being kept now"), new ApiError(500, "internal error")]) {
    const f = fake([], { finish: failure });
    await assert.rejects(sendFile(file(data), f.c, f.options), (e) => e === failure);
    assert.equal(f.calls.filter((c) => c[1].endsWith("/finish")).length, 1);
    assert.deepEqual(f.waits, []);
    assert.deepEqual(f.calls.at(-1), ["api", `${route}/cancel`]);
  }
  const g = fake([reply(500)]);
  const api = g.c.api;
  g.c.api = async (method, path, body) => { if (path.endsWith("/cancel")) throw new Error("offline"); return api(method, path, body); };
  await assert.rejects(sendFile(file(data), g.c, g.options), (e) => e instanceof ApiError && e.status === 500);
}

// A file the store refused is an answer, not a failure: finish already let it go, so nothing is cancelled.
{
  const f = fake([], { finish: { kept: false, why: "it declares an entity" } });
  assert.deepEqual(await sendFile(file(data), f.c, f.options), { kept: false, why: "it declares an entity" });
  assert.equal(f.calls.some((c) => c[1].endsWith("/cancel")), false);
}

// Two picks or drops overlapping: each upload in flight is tracked (for the cancels sent when the page is left), and
// the end of one does not forget the other.
{
  const hold = (f) => {
    let release;
    const held = new Promise((r) => { release = r; });
    const api = f.c.api;
    f.c.api = async (method, path, body) => { if (path.endsWith("/finish")) await held; return api(method, path, body); };
    return release;
  };
  const f = fake([]), g = fake([], { id: "b" });
  const releaseFirst = hold(f), releaseSecond = hold(g);
  const first = sendFile(file(data), f.c, f.options);
  const second = sendFile(file(data), g.c, g.options);
  await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(uploadsInFlight().sort(), [route, `/api/artifacts/uploads/${"b".repeat(32)}`]);
  releaseFirst();
  await first;
  assert.deepEqual(uploadsInFlight(), [`/api/artifacts/uploads/${"b".repeat(32)}`]);
  releaseSecond();
  await second;
  assert.deepEqual(uploadsInFlight(), []);
  const h = fake([reply(400)]);
  await assert.rejects(sendFile(file(data), h.c, h.options));
  assert.deepEqual(uploadsInFlight(), []);
}

console.log("artifact upload: retry after 503 (bounded, once), finish retried while busy (bounded), cancel on failure, every upload in flight tracked, ok");
