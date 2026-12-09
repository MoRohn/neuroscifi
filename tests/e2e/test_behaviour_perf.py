"""The behaviour engine in a real Chromium (docs/presence/MOTION_ENGINE.md §Behaviour engine): the frame time while
gestures play, and the heap over 2000 scene transitions.

The gestures are real ones: each is caused by the ask box's own record (nsf:ask sent, then accepted with a task id),
so each plays a nod; one every 1.3 s (the nod's 600 ms and the director's 600 ms pause). The heap is read from heap
snapshots after forced collections, before and after 2000 commits through the whole pipeline, once 200 have warmed
the page: the page's own objects may not grow.
"""
import json

import pytest
from playwright.sync_api import expect

from test_presence import TOKEN, Spark
from test_presence_perf import DEVTOOLS_NUMBERS, pct

NODS = """async ([n, gap, tag]) => {
  for (let i = 0; i < n; i++) {
    dispatchEvent(new CustomEvent('nsf:ask', { detail: { kind: 'sent' } }));
    dispatchEvent(new CustomEvent('nsf:ask', { detail: { kind: 'accepted', taskId: `perf-${tag}-${i}` } }));
    await new Promise((r) => setTimeout(r, gap));
  }
}"""
# n scene commits through Presence.commit (the whole fact layer and the behaviour step each time), cycling through
# activities that draw, rest, read and ask; a frame every five commits
COMMITS = """async (n) => {
  const g = window.__presenceGallery, p = g.presence;
  const names = ['idle', 'reading', 'searching', 'resting', 'listening', 'generating', 'analyzing', 'verifying',
    'executing', 'reasoning', 'waiting', 'recovering'];
  for (let i = 0; i < n; i++) {
    g.set(names[i % names.length], { intensity: (i % 10) / 10 });
    p.commit();
    if (i % 5 === 4) await new Promise((r) => requestAnimationFrame(r));
  }
}"""


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)
    yield s
    s.close()


def gallery(page, spark):
    page.goto(spark.base + "/presence/gallery#token=" + TOKEN)
    expect(page.locator("#gcontent")).to_be_visible()
    page.locator("#live").scroll_into_view_if_needed()   # off screen the loop is paused (IntersectionObserver)
    page.evaluate("window.__presenceGallery.set('idle')")
    page.wait_for_timeout(1500)


@pytest.mark.chromium_only(DEVTOOLS_NUMBERS)
def test_frame_time_while_gestures_play(spark, new_page):
    page = new_page(1280, 900)
    gallery(page, spark)
    cdp = page.context.new_cdp_session(page)
    out = {}
    for rate in (1, 4):
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": rate})
        played0 = len(page.evaluate("window.__nsfPresence.behaviour()")["played"])
        f0 = page.evaluate("window.__presenceGallery.stats().frames")
        page.evaluate(NODS, [10, 1300, f"x{rate}"])
        f1 = page.evaluate("window.__presenceGallery.stats().frames")
        samples = page.evaluate("window.__nsfPresence.frames()")
        n = f1 - f0
        intervals, script = samples["intervals"][-n:], samples["scriptMs"][-n:]
        played = page.evaluate("window.__nsfPresence.behaviour()")["played"]
        out[f"x{rate}"] = {"nods": sum(1 for g in played[-10:] if g["name"] == "nod"), "frames": n,
                           "raf_interval_ms_p50": pct(intervals, 50), "raf_interval_ms_p95": pct(intervals, 95),
                           "frames_over_33ms": sum(1 for v in intervals if v > 33.4),
                           "renderer_script_ms_p50": pct(script, 50), "renderer_script_ms_p95": pct(script, 95)}
        assert len(played) >= min(20, played0 + 10), played
    cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
    print("GESTURE_PERF " + json.dumps(out))
    for rate, r in out.items():
        assert r["nods"] == 10 and r["frames"] > 300, r                  # ten real nods, the loop running throughout
        assert r["raf_interval_ms_p95"] < 25 and r["renderer_script_ms_p95"] < 8, r
    assert page.problems == []


def heap_by_kind(cdp):
    """A heap snapshot after forced collections, its self sizes summed: the page's own JavaScript objects (objects,
    arrays, closures, strings, numbers), the engine's compiled code, and everything else (the renderer's own)."""
    chunks = []
    cdp.on("HeapProfiler.addHeapSnapshotChunk", lambda e: chunks.append(e["chunk"]))
    for _ in range(3):
        cdp.send("HeapProfiler.collectGarbage")
    cdp.send("HeapProfiler.takeHeapSnapshot", {"reportProgress": False})
    snap = json.loads("".join(chunks))
    meta = snap["snapshot"]["meta"]
    fields, types = meta["node_fields"], meta["node_types"][0]
    ti, si, n = fields.index("type"), fields.index("self_size"), len(fields)
    own = {"object", "array", "closure", "string", "concatenated string", "sliced string", "number", "regexp", "bigint"}
    out = {"own": 0, "code": 0, "other": 0}
    nodes = snap["nodes"]
    for i in range(0, len(nodes), n):
        t = types[nodes[i + ti]]
        out["own" if t in own else "code" if t == "code" else "other"] += nodes[i + si]
    return out


@pytest.mark.chromium_only(DEVTOOLS_NUMBERS)
def test_no_heap_growth_over_2000_transitions(spark, new_page):
    """Measured 2026-12-09: over 2000 commits after 200 to warm, the used heap rose about 400 KB and levelled off.
    Measured by kind in the snapshots (and printed): about 330 KB is V8's compiled code (InstructionStream and its
    deoptimisation data, tiered up as the new modules got hot: once), about 70 KB is "other", the renderer's own
    objects; the page's own objects stayed flat. What the 70 KB is, this check does not measure: a one-off diff by
    constructor showed layout-shift entries (LayoutShift, its attributions and their rectangles: 37 KB of it), a
    buffer Chromium bounds; nothing asserts that. So the check is on the page's own objects only."""
    page = new_page(1280, 900)
    gallery(page, spark)
    cdp = page.context.new_cdp_session(page)
    cdp.send("Performance.enable")
    cdp.send("HeapProfiler.enable")

    def used_kb():
        cdp.send("HeapProfiler.collectGarbage")
        return {m["name"]: m["value"] for m in cdp.send("Performance.getMetrics")["metrics"]}["JSHeapUsedSize"] / 1024

    s0 = page.evaluate("window.__nsfPresence.stats()")
    page.evaluate(COMMITS, 200)                           # warm: code compiled, the bounded lists filled
    page.wait_for_timeout(10_500)                         # the frame samples (600 of each) filled
    a = heap_by_kind(cdp)
    series = [used_kb()]
    for _ in range(10):
        page.evaluate(COMMITS, 200)
        page.wait_for_timeout(300)
        series.append(used_kb())
    page.wait_for_timeout(10_500)
    b = heap_by_kind(cdp)
    stats = page.evaluate("window.__nsfPresence.stats()")
    report = {"transitions": stats["transitions"] - s0["transitions"],
              "growth_kb": {k: round((b[k] - a[k]) / 1024, 1) for k in a},
              "used_heap_kb_every_200": [round(v, 1) for v in series]}
    print("HEAP_2000 " + json.dumps(report))
    assert report["transitions"] >= 2000, report
    # a leak of one small object (a reading, an event) per commit would be 100 KB or more over 2000
    assert report["growth_kb"]["own"] < 32, report
    behaviour = page.evaluate("window.__nsfPresence.behaviour()")
    assert len(behaviour["played"]) <= 20, behaviour["played"]
    assert page.problems == []
