"""Owner console in a real Chromium under its real CSP (axe injection alone uses bypass_csp, as for Pocket)."""
import json
import re
import threading
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

from conftest import AXE, SHOTS
from nav import destinations, go
from neuroscifi.console.server import ConsoleServer
from neuroscifi.instance import checkpoints, datasets, evidence, executive, governance, graphs, store

TOKEN = "e2e-console-token-" + "k" * 30
VIEWS = ["overview", "teach", "evidence", "questions", "graphs", "checkpoints", "memory"]   # destination ids


class Console:
    def __init__(self, folder):
        self.path = Path(folder) / "owner.sqlite"
        store.create(self.path, time.time()).close()
        self.server = ConsoleServer(self.path, 0, token=TOKEN)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}/"
        self.url = self.server.url

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def console(tmp_path):
    c = Console(tmp_path)
    yield c
    c.close()


@pytest.fixture
def seeded(console):
    """An individual with taught beliefs, a suspected change, an open question, a promoted graph, a checkpoint and a
    second epoch that looks like the first."""
    db = store.open_existing(console.path)
    try:
        now = time.time()
        evidence.start_epoch(db, "bench", now)
        n = 0

        def obs(channel, action, bit, root):
            nonlocal n
            n += 1
            evidence.observe(db, {"id": f"ev-{n:02d}", "epoch": "bench", "channel": channel, "action": action,
                                  "bit": bit, "root": root}, now)
        for _ in range(6):
            obs("camera", 0, 0, "cam1")
            obs("word", 0, 0, "alice")
        for k in range(3):
            obs("reference", 0, 0, f"ref{k}")
        obs("reference", 1, 1, "ref9")
        governance.forget_evidence(db, "ev-16", now)
        governance.promote(db, "ev-01", now)
        executive.decide(db, "bench", now, record=True)
        for _ in range(6):
            obs("camera", 0, 1, "cam1")
            obs("word", 0, 0, "alice")
        executive.decide(db, "bench", now, record=True)
        ids = datasets.simulate(db, "world-a", now, seed=1)
        revision = graphs.learn(db, "world-a", now, train=ids["train"], validation=ids["validation"], holder="test")
        graphs.evaluate(db, revision, now)
        graphs.promote(db, revision, now)
        graphs.learn(db, "world-a", now, train=ids["train"], validation=ids["validation"], holder="test")
        checkpoints.create(db, console.path, checkpoints.default_dir(console.path), now, policy="fast")
        # A later epoch whose readings come from the original mapping looks like "bench" (the match panel).
        evidence.start_epoch(db, "second", now)
        for k in range(4):
            evidence.observe(db, {"id": f"sec-w{k}", "epoch": "second", "channel": "word", "action": 0, "bit": 0,
                                  "root": "alice"}, now)
        for k in range(3):
            evidence.observe(db, {"id": f"sec-r{k}", "epoch": "second", "channel": "reference", "action": 0,
                                  "bit": 0, "root": f"sec-ref{k}"}, now)
    finally:
        db.close()
    return console


def landed(page):
    """The console opens on Presence (PRESENCE_ARCHITECTURE §3.5): the router's mark, the entity and the composer."""
    expect(page.locator("html[data-view='presence'][data-mode='presence']")).to_have_count(1)
    expect(page.locator("#askObjective")).to_be_visible()


def record(page, channel, action, bit, root):
    page.locator("#obsChannel").select_option(channel)
    page.locator(f'#actionGroup input[value="{action}"]').check()
    page.locator(f'#bitGroup input[value="{bit}"]').check()
    page.locator("#obsRoot").fill(root)
    event_id = page.locator("#obsId").input_value()
    assert re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", event_id)
    page.locator("#observeBtn").click()
    expect(page.locator("#observeStatus")).to_contain_text(f"Recorded {event_id} as evidence #")
    return event_id


def open_graph(page, revision=1):
    page.get_by_role("button", name=f"View revision {revision}").click()
    expect(page.locator("#graphDetail")).to_contain_text(f"Revision #{revision}")


def test_owner_journey(console, new_page):
    SHOTS.mkdir(exist_ok=True)
    page = new_page(1280, 900)
    page.goto(console.url)
    # (a) the token is taken from the fragment and removed from the location bar; the console opens on Presence and
    # the instance status (writes allowed) is on Overview (#overview)
    landed(page)
    assert "token" not in page.url and TOKEN not in page.evaluate("location.href")
    go(page, "overview")
    expect(page.locator("#writes")).to_have_text("allowed")
    expect(page.locator("#birth")).to_contain_text("commanded direction A")
    expect(page.locator("#inventory")).to_contain_text("epochs")

    # (b) teach: epoch, 6 camera + 6 word observations and 3 references
    go(page, "teach")
    expect(page.locator("#beliefs")).to_contain_text("No epoch yet")
    expect(page.locator("#actionGroup")).to_contain_text("0 · commanded direction A")
    expect(page.locator("#bitGroup")).to_contain_text("1 · observed as commanded direction B")
    page.locator("#epochName").fill("bench")
    page.locator("#epochStart").click()
    expect(page.locator("#epochStatus")).to_have_text("Started epoch bench.")
    expect(page.locator("#epochSelect")).to_have_value("bench")
    for _ in range(6):
        record(page, "camera", 0, 0, "cam1")
        record(page, "word", 0, 0, "alice")
    mechanism = page.locator('#probs [data-scope="mechanism"]')
    expect(mechanism.locator(".badge")).to_have_text("Unidentifiable")
    expect(page.locator("#unidentifiable")).to_contain_text("joint flip symmetry")
    expect(page.locator("#decisionValue")).to_have_text("test reference")
    references = [record(page, "reference", 0, 0, f"ref{k}") for k in range(3)]
    expect(mechanism.locator(".badge")).to_have_text("Identifiable")
    expect(mechanism).to_contain_text("P(inverted) = 0.0")
    expect(page.locator('#probs [data-scope="camera:cam1"] .badge')).to_have_text("Identifiable")
    expect(page.locator('#probs [data-scope="partner:alice"]')).to_be_visible()
    supporting = page.locator('#explain [data-scope="mechanism"] ul.supporting li')
    expect(supporting).to_have_count(3)
    for event_id in references:
        expect(page.locator(f'#explain [data-scope="mechanism"] ul.supporting li[data-id="{event_id}"]')).to_contain_text("reference")
    expect(page.locator('#explain [data-scope="mechanism"]')).to_contain_text("Remaining uncertainty: 3 reference reading(s)")
    expect(page.locator("#revisions")).to_contain_text(f"new evidence {references[1]}")
    expect(page.locator("#decisionValue")).to_have_text("act")
    page.locator("#recordDecision").click()
    expect(page.locator("#decisionStatus")).to_contain_text("Recorded decision “act” for bench.")

    # (c) the camera silently flips; the partner keeps its convention
    flipped = []
    for _ in range(6):
        flipped.append(record(page, "camera", 0, 1, "cam1"))
        record(page, "word", 0, 0, "alice")
    expect(page.locator("#changeScope")).to_have_text("camera:cam1")
    expect(page.locator("#change")).to_contain_text("Change suspected")
    badge = page.locator('#probs [data-scope="camera:cam1"] .suspect')
    expect(badge).to_contain_text("change suspected since evidence #")   # U-14: the llr sits under Technical detail
    expect(page.locator('#probs [data-scope="camera:cam1"] details.tech')).to_contain_text("log-likelihood ratio")
    expect(page.locator('#probs [data-scope="partner:alice"] .suspect')).to_have_count(0)
    partner_before = page.locator('#probs [data-scope="partner:alice"] .probnum').text_content()   # under Technical detail
    expect(page.locator("#changeEvents li")).to_have_count(6)
    for event_id in flipped:
        expect(page.locator(f'#changeEvents li[data-id="{event_id}"]')).to_contain_text("camera · cam1 · action 0 → reading 1")
    expect(page.locator('#explain [data-scope="camera:cam1"] .split')).to_contain_text("6 read the declared mapping, 6 the flipped one")
    expect(page.locator("#decisionValue")).to_have_text("ask")
    expect(page.locator("#decision")).to_contain_text("change suspected in camera:cam1")
    page.locator("#recordDecision").click()
    expect(page.locator("#decisionStatus")).to_contain_text("question #1 is open under Questions")
    expect(page.locator("#openCount")).to_have_text("1 open")
    go(page, "questions")
    expect(page.locator("#pendingList")).to_contain_text("Did camera:cam1 change?")
    expect(page.get_by_role("button", name="No, nothing changed")).to_be_visible()
    page.get_by_role("button", name="Yes, it changed — relearn only that").click()
    expect(page.locator("#questionStatus")).to_contain_text("Question 1 resolved")
    expect(page.locator("#questionStatus")).to_contain_text("Only that factor is relearned")
    expect(page.locator("#pendingList")).to_contain_text("No open questions")
    expect(page.locator("#openCount")).to_have_text("")
    go(page, "teach")
    expect(page.locator("#confirmedChanges")).to_contain_text(re.compile(r"cam1 since #\d+"))
    expect(page.locator('#probs [data-scope="camera:cam1"] .suspect')).to_have_count(0)
    expect(page.locator('#probs [data-scope="partner:alice"] .probnum')).to_have_text(partner_before)
    expect(page.locator("#change")).to_contain_text("No change suspected")
    expect(page.locator("#decisionValue")).to_have_text("act")
    page.locator("#recordDecision").click()
    expect(page.locator("#decisionStatus")).to_contain_text("Recorded decision “act” for bench.")
    expect(page.locator('#probs [data-scope="partner:alice"] .probnum')).to_have_text(partner_before)

    # (d) forget one reference row through the confirmation dialog; beliefs follow
    go(page, "evidence")
    expect(page.locator("#evidenceTable tbody tr")).to_have_count(27)
    page.locator("#evChannel").select_option("reference")
    page.locator("#evApply").click()
    expect(page.locator("#evidenceTable tbody tr")).to_have_count(3)
    page.get_by_role("button", name=f"Forget evidence {references[0]}").click()
    dialog = page.locator("#confirmDialog")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("payload-free tombstone")
    page.locator("#confirmCancel").click()
    expect(dialog).to_be_hidden()
    expect(page.locator("#evidenceTable tbody tr")).to_have_count(3)
    page.get_by_role("button", name=f"Forget evidence {references[0]}").click()
    page.locator("#confirmOk").click()
    expect(page.locator("#evidenceStatus")).to_contain_text(f"Forgot {references[0]}: 1 evidence row(s) deleted")
    expect(page.locator("#evidenceTable tbody tr")).to_have_count(2)
    go(page, "teach")
    expect(page.locator("#beliefs")).to_contain_text("26 stored")
    expect(page.locator('#explain [data-scope="mechanism"] ul.supporting li')).to_have_count(2)
    expect(page.locator("#revisions")).to_contain_text("evidence that has since been forgotten")
    assert references[0] not in page.locator("#teach").inner_text(), "the forgotten id must not appear on the Teach page"
    assert references[0] not in page.locator("#revisions").inner_html()
    assert "forgot " + references[0] not in page.locator("body").inner_text()
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=str(SHOTS / "console-desktop.png"), full_page=True)

    # (d2) a new epoch fed with readings from the original mapping looks like the first one
    page.locator("#epochName").fill("second")
    page.locator("#epochContext").fill("panel-2")
    page.locator("#epochStart").click()
    expect(page.locator("#epochStatus")).to_have_text("Started epoch second.")
    expect(page.locator("#epochSummary")).to_contain_text("panel context panel-2 · no population stream")
    expect(page.locator("#matchCard")).to_be_hidden()
    for _ in range(4):
        record(page, "word", 0, 0, "alice")
    for k in range(3):
        record(page, "reference", 0, 0, f"ref-b{k}")
    expect(page.locator("#matchCard")).to_be_visible()
    expect(page.get_by_role("heading", name="Looks like an earlier setup")).to_be_visible()
    expect(page.locator("#matchBest")).to_contain_text("bench")
    expect(page.locator("#matchPanel table tbody tr")).to_have_count(1)
    expect(page.locator("#decisionValue")).to_have_text("ask")
    page.locator("#recordDecision").click()
    expect(page.locator("#decisionStatus")).to_contain_text("question #2 is open under Questions")
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=str(SHOTS / "console-match-desktop.png"), full_page=True)
    go(page, "questions")
    expect(page.locator("#pendingList")).to_contain_text("This looks like bench")
    expect(page.locator("#pendingList")).to_contain_text("continue with that calibration?")
    expect(page.get_by_role("button", name="No, this is new")).to_be_visible()
    page.get_by_role("button", name="Continue there").click()
    expect(page.locator("#questionStatus")).to_contain_text("Question 2 resolved")
    expect(page.locator("#questionStatus")).to_contain_text("second now continues the calibration of bench")
    go(page, "teach")
    expect(page.locator("#epochSelect")).to_have_value("second")
    expect(page.locator("#linkedFrom")).to_contain_text("Continues an earlier setup")
    expect(page.locator("#linkedFrom")).to_contain_text("bench (")
    expect(page.locator("#probs [data-scope='camera:cam1']")).to_be_visible()   # bench's camera, continued
    expect(page.locator("#decisionValue")).to_have_text("act")

    # (e) graphs: simulate, learn, evaluate, promote, heatmap, recall
    go(page, "graphs")
    expect(page.locator("#datasetTable")).to_contain_text("No datasets yet")
    expect(page.locator("#learnBtn")).to_be_disabled()
    page.locator("#simBtn").click()
    expect(page.locator("#simStatus")).to_have_text("Simulated context world-a: train #1, validation #2, held-out #3.")
    expect(page.locator("#datasetTable tbody tr")).to_have_count(3)
    page.locator("#learnBtn").click()
    expect(page.locator("#learnStatus")).to_contain_text("Learned candidate revision #1")
    expect(page.locator("#graphDetail")).to_contain_text("Revision #1")
    expect(page.locator('#revisionGroups [data-context="world-a"]')).to_contain_text("candidate")
    page.locator("#gEvaluate").click()
    expect(page.locator("#graphStatus")).to_contain_text("held-out MSE")
    expect(page.locator("#graphEvaluation")).to_contain_text("#3")
    page.locator("#gPromote").click()
    expect(page.locator("#graphStatus")).to_contain_text("Gate passed: revision #1 is now the active graph of world-a.")
    expect(page.locator("#gateSummary")).to_contain_text("All 6 checks passed under best-learner-v1")
    checks = page.locator("#gateChecklist li")
    expect(checks).to_have_count(6)
    for name in ("independent_heldout", "heldout_gain", "retention", "byte_budget", "lineage_intact",
                 "beats_no_graph"):
        expect(page.locator(f'#gateChecklist li[data-check="{name}"]')).to_contain_text("Passed")
    expect(page.locator('#gateChecklist li[data-check="beats_no_graph"]')).to_contain_text(
        "Better than a graph with no edges")
    expect(page.locator("#graphDetail")).to_contain_text("Against no graph")
    expect(page.locator("#graphDetail")).to_contain_text("better: a graph with no edges has validation MSE")
    expect(page.locator('#gateChecklist li[data-check="byte_budget"]')).to_contain_text("of 4096 bytes")
    expect(page.locator("#gPromote")).to_be_disabled()
    cells = page.locator("#heatmap rect.cell")
    expect(cells).to_have_count(24 * 24)
    colored = page.evaluate("[...document.querySelectorAll('#heatmap rect.cell')].filter(r => !r.classList.contains('zero')).length")
    assert colored == 72
    # OMNIMIND lane U (ADR-079): the sign is a slash on negative cells, never a hue; every paint is a gray
    signs = page.evaluate("""[...document.querySelectorAll('#heatmap rect.cell')].filter(r => +r.dataset.w !== 0)
        .every(r => (+r.dataset.w < 0) === !!r.parentElement.querySelector('line.slash'))""")
    assert signs, "every negative weight is slashed and no positive one is"
    paints = page.evaluate("""[...document.querySelectorAll('#heatmap rect, #heatmap line')].flatMap(e => {
        const c = getComputedStyle(e); return [c.fill, c.stroke]; }).filter(v => v.startsWith('rgb'))""")
    for paint in set(paints):
        red, green, blue = (int(x) for x in re.findall(r"\d+", paint)[:3])
        assert max(red, green, blue) - min(red, green, blue) <= 16, paint
    expect(page.locator("#heatSummary")).to_contain_text("72 non-zero edges")
    expect(page.locator("#revisionGroups")).to_contain_text("active")
    page.locator("#recallBtn").click()
    expect(page.locator("#recallVerdict")).to_have_text("known context: world-a")
    expect(page.locator("#recallResult")).to_contain_text("Selected-graph MSE")
    page.locator("#fmapBtn").click()
    expect(page.locator("#fmapStatus")).to_contain_text("proposed route(s). Coactivation is not connection.")
    expect(page.locator("#fmapResult table tbody tr")).to_have_count(20)
    expect(page.locator("#fmapCaveat")).to_contain_text("common stimulus")
    page.locator("#fmapLags").fill("1, x")
    page.locator("#fmapBtn").click()
    expect(page.locator("#fmapStatus")).to_have_text("Lags are whole numbers of at least 1, separated by commas.")
    page.locator("#fmapLags").fill("1,2")
    page.locator("#fmapTop").fill("3")
    page.locator("#fmapBtn").click()
    expect(page.locator("#fmapResult table tbody tr")).to_have_count(3)
    page.evaluate("window.scrollTo(0, 0)")
    page.screenshot(path=str(SHOTS / "console-graphs-desktop.png"), full_page=True)

    # (f) checkpoint create and verify
    go(page, "checkpoints")
    expect(page.locator("#ckTable")).to_contain_text("No checkpoints yet")
    page.locator("#ckPolicy").select_option("fast")
    page.locator("#ckCreate").click()
    expect(page.locator("#ckStatus")).to_contain_text("Checkpoint 1 created")
    expect(page.locator("#ckTable tbody tr")).to_have_count(1)
    expect(page.locator("#ckTable tbody tr")).to_contain_text("valid")
    page.get_by_role("button", name="Verify checkpoint 1").click()
    expect(page.locator("#ckStatus")).to_contain_text("Checkpoint 1 verified")
    expect(page.locator("#ckTable tbody tr")).not_to_contain_text("never")
    page.locator("#ckCreate").click()
    expect(page.locator("#ckStatus")).to_contain_text("Checkpoint 2 created")
    assert (console.path.parent / "owner.checkpoints").is_dir()
    page.locator("#ckKeep").fill("1")
    expect(page.locator("#ckPrune")).to_have_text("Prune (keep 1)")
    page.locator("#ckKeep").fill("0")
    page.locator("#ckPrune").click()
    expect(page.locator("#ckKeepStatus")).to_have_text("Keep must be a whole number of at least 1.")
    page.locator("#ckKeep").fill("1")
    page.locator("#ckPrune").click()
    page.locator("#confirmCancel").click()
    expect(page.locator("#ckTable tbody tr")).to_have_count(2)
    page.locator("#ckPrune").click()
    expect(page.locator("#confirmDialog")).to_contain_text("newest 1")
    page.locator("#confirmOk").click()
    expect(page.locator("#ckKeepStatus")).to_have_text("Kept 1 checkpoint(s); deleted 1.")
    expect(page.locator("#ckTable tbody tr").nth(1)).to_contain_text("deleted")
    page.locator("#ckRebuild").click()
    page.locator("#confirmOk").click()
    expect(page.locator("#ckKeepStatus")).to_have_text("Checkpoint 3 written; 0 stale archive(s) deleted; 1 pruned.")

    go(page, "memory")
    expect(page.locator("#deletionLog")).to_contain_text("evidence")
    expect(page.locator("#decisionLog tbody tr")).to_have_count(4)
    expect(page.locator("#decisionLog")).to_contain_text("camera:cam1")
    go(page, "growth")   # the development counters moved from Overview to Growth (PRESENCE_ARCHITECTURE §3.2)
    expect(page.locator("#development")).to_contain_text("teacher interventions")
    # (i) nothing was logged to the console, including CSP violations
    assert not page.problems, page.problems
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_forget_a_consolidated_reading_and_a_camera(console, new_page):
    """Security review M2. What an expired event left (ADR-044) is listed in the memory view by its seq, with a
    Forget button that asks first; a camera is forgotten by its root like a partner. The new controls pass the
    accessibility scan."""
    db = store.open_existing(console.path)
    try:
        long_ago = time.time() - 30 * 86400            # past the 7-day lifetime: the console's first read expires them
        evidence.start_epoch(db, "bench", long_ago)
        for n in range(4):
            evidence.observe(db, {"id": f"old-cam-{n}", "epoch": "bench", "channel": "camera", "action": 0, "bit": 0,
                                  "root": "porch-cam"}, long_ago + n)
            evidence.observe(db, {"id": f"old-word-{n}", "epoch": "bench", "channel": "word", "action": 0, "bit": 0,
                                  "root": "alice"}, long_ago + 10 + n)
    finally:
        db.close()
    page = new_page(1280, 900, bypass_csp=True)        # only so axe can be injected for the scan at the end
    page.goto(console.url)
    landed(page)
    go(page, "evidence")
    expect(page.locator("#evidenceTable")).to_contain_text("No evidence in this epoch yet")
    expect(page.locator("#epochSummary")).to_contain_text("8 consolidated readings kept from expired events")
    go(page, "memory")
    page.locator("#memKind").select_option("consolidated")
    rows = page.locator("#memoryBrowse tbody tr")
    expect(rows).to_have_count(8)
    expect(rows.first).to_contain_text("epoch bench")
    newest = int(rows.first.locator("code").inner_text())
    assert newest == 8 and "old-word-3" not in page.locator("#memoryBrowse").inner_text()   # the seq, never the id
    page.get_by_role("button", name=f"Forget consolidated reading {newest}", exact=True).click()
    dialog = page.locator("#confirmDialog")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("kept when its event expired")
    page.locator("#confirmCancel").click()
    expect(rows).to_have_count(8)
    page.get_by_role("button", name=f"Forget consolidated reading {newest}", exact=True).click()
    page.locator("#confirmOk").click()
    expect(page.locator("#memoryStatus")).to_contain_text(f"Forgot reading #{newest}: 0 evidence row(s) deleted; "
                                                          "1 consolidated reading(s) deleted")
    expect(page.locator("#memoryBrowse tbody tr")).to_have_count(7)
    expect(page.locator("#deletionLog")).to_contain_text(f"consolidated {newest}")
    page.add_script_tag(path=str(AXE))
    found = {}
    scan(page, found, "memory-consolidated")
    # a camera, by its root, in the evidence view beside the partner form
    go(page, "evidence")
    page.locator("#forgetCamera").click()
    expect(page.locator("#evidenceStatus")).to_contain_text("Enter the camera root to forget.")
    page.locator("#cameraRoot").fill("porch-cam")
    page.locator("#forgetCamera").click()
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("Every camera reading from porch-cam, in every epoch")
    page.locator("#confirmOk").click()
    expect(page.locator("#evidenceStatus")).to_contain_text("Forgot camera porch-cam: 0 evidence row(s) deleted; "
                                                            "4 consolidated reading(s) deleted")
    expect(page.locator("#epochSummary")).to_contain_text("3 consolidated readings kept from expired events")
    scan(page, found, "evidence-forget-camera")
    assert not found, found
    go(page, "teach")
    assert "porch-cam" not in page.locator("#teach").inner_text()
    go(page, "memory")
    assert "porch-cam" not in page.locator("#memory").inner_text()       # the log keeps a digest label only
    expect(page.locator("#deletionLog")).to_contain_text("camera camera:#")
    # a web setting's change is in the log by name and who changed it, never its value (OMNIMIND lane S)
    from neuroscifi.webcortex import state
    db = store.open_existing(console.path)
    try:
        state.set_config(db, {"private_terms": ["porch-secret"]}, time.time(), by="owner:console")
    finally:
        db.close()
    go(page, "overview")
    go(page, "memory")
    expect(page.locator("#deletionLog")).to_contain_text("web_setting private_terms")
    expect(page.locator("#deletionLog")).to_contain_text("Web setting changed by owner:console; the value is not "
                                                         "recorded.")
    assert "porch-secret" not in page.locator("#memory").inner_text()
    # a switch a restore turned off because a saved setting was damaged reads as a sentence (review 7 L3)
    db = store.open_existing(console.path)
    try:
        with store.write(db):
            db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                       ("web_setting", "enabled", time.time(), json.dumps(
                           {"by": checkpoints.RESTORED_OFF_BY, "stated": True, "damaged": ["private_terms"],
                            "carried_by_restore": True})))
    finally:
        db.close()
    go(page, "overview")
    go(page, "memory")
    expect(page.locator("#deletionLog")).to_contain_text("A restore turned this off because the saved private_terms "
                                                         "was damaged")
    assert checkpoints.RESTORED_OFF_BY not in page.locator("#memory").inner_text()


def test_the_overview_says_when_consolidated_readings_reach_their_limit(console, new_page):
    """ADR-044: the file keeps at most max_consolidated_rows readings. The Regulation card shows how many of how many,
    names the largest epoch with what its beliefs cost to compute, and says in plain words when the limit is near or
    reached and what to do. The card passes the accessibility scan with the warning shown."""
    db = store.open_existing(console.path)
    try:
        long_ago = time.time() - 30 * 86400            # past the 7-day lifetime: the console's first read expires them
        evidence.start_epoch(db, "bench", long_ago)
        for n in range(5):
            evidence.observe(db, {"id": f"old-{n}", "epoch": "bench", "channel": "camera", "action": 0, "bit": 0,
                                  "root": "porch-cam"}, long_ago + n)
        store.set_config(db, {"max_consolidated_rows": 4})
    finally:
        db.close()
    page = new_page(1280, 900, bypass_csp=True)        # only so axe can be injected for the scan at the end
    page.goto(console.url)
    landed(page)
    go(page, "overview")
    card = page.locator("#regulation")
    expect(card).to_contain_text("Consolidated readings")
    expect(card).to_contain_text("4 of 4")
    expect(card).to_contain_text("The limit on consolidated readings is reached (4 of 4)")
    expect(card).to_contain_text("leaves nothing")
    expect(card).to_contain_text("nsf config --max-consolidated-rows N")
    expect(card).to_contain_text("Largest epoch")
    expect(card).to_contain_text("bench: 4 consolidated readings; its beliefs take")
    page.add_script_tag(path=str(AXE))
    found = {}
    scan(page, found, "overview-limit-reached")
    assert not found, found
    db = store.open_existing(console.path)
    try:
        store.set_config(db, {"max_consolidated_rows": 5})
    finally:
        db.close()
    page.locator("#refreshOverview").click()
    expect(card).to_contain_text("Consolidated readings are at 80 % of their limit (4 of 5)")
    db = store.open_existing(console.path)
    try:
        store.set_config(db, {"max_consolidated_rows": 0})
    finally:
        db.close()
    page.locator("#refreshOverview").click()
    expect(card).to_contain_text("4 (no limit)")
    expect(card).not_to_contain_text("limit on consolidated readings")
    assert page.problems == []


def test_the_overview_says_whether_background_work_is_quiet(console, new_page):
    """ADR-050: the Regulation card names the owner's quiet switch in plain words, and the change shows on refresh."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    go(page, "overview")
    card = page.locator("#regulation")
    expect(card).to_contain_text("Background work")
    expect(card).to_contain_text("Runs as your autonomy and monitor settings say")
    db = store.open_existing(console.path)
    try:
        store.set_config(db, {"quiet": True})
    finally:
        db.close()
    page.locator("#refreshOverview").click()
    expect(card).to_contain_text("Quiet: nothing runs unless you ask")
    assert page.problems == []


def test_the_overview_describes_what_it_is_doing_its_resources_and_what_is_imagined(console, new_page):
    """ADR-053: the self-description in plain words (the five questions, each value with its source in a
    disclosure), what we were just doing (by reference, opening the task), the resources /api/resources reports, and
    a read-only "Imagined, not evidence" view. The overview passes the accessibility scan with all four shown."""
    from neuroscifi.instance import imagined
    from neuroscifi.webcortex import orchestrator, state
    db = store.open_existing(console.path)
    try:
        now = time.time()
        state.set_config(db, {"enabled": True}, now)
        task = orchestrator.submit(db, "Where does the okapi live?", now, origin="console")
        evidence.start_epoch(db, "day", now)
        imagined.record(db, now=now, **imagined.example(2, question="what if the next reading differs?"))
    finally:
        db.close()
    page = new_page(1280, 900, bypass_csp=True)        # only so axe can be injected for the scan at the end
    page.goto(console.url)
    landed(page)
    go(page, "overview")
    me = page.locator("#selfdesc")
    expect(me).to_contain_text("0 research tasks running and 1 queued")
    for question in ("What am I doing?", "What do I know?", "What am I uncertain about?", "What can I do next?",
                     "What supports that decision?"):
        expect(me).to_contain_text(question)
    expect(me).to_contain_text("not an inner experience")
    expect(me.locator("details")).to_contain_text("web_tasks (status, stage, origin)")
    expect(page.locator("#resources")).to_contain_text("Background research")
    expect(page.locator("#resources")).to_contain_text("Memory is")
    recent = page.locator("#recent")
    expect(recent).to_contain_text("“Where does the okapi live?” · console")
    page.add_script_tag(path=str(AXE))
    found = {}
    scan(page, found, "overview-self-description")
    # what it imagined is on Growth (PRESENCE_ARCHITECTURE §3.2), read-only, and passes the same scan
    go(page, "growth")
    imag = page.locator("#imagined")
    expect(imag).to_contain_text("Imagined, not evidence")
    expect(imag).to_contain_text("what if the next reading differs?")
    assert imag.locator("button, input, form").count() == 0              # read-only
    scan(page, found, "growth-imagined")
    assert not found, found
    go(page, "overview")
    recent.get_by_role("button", name="Open: Where does the okapi live?").click()
    expect(page.locator("#research")).to_be_visible()
    expect(page.locator("#report")).to_contain_text("Where does the okapi live?")
    assert task["id"]
    assert page.problems == []


def test_locked_states_and_api_errors(console, new_page):
    page = new_page(1280, 900)
    requests = []
    page.on("request", lambda r: requests.append(r.url) if "/api/" in r.url else None)
    page.goto(console.base)
    expect(page.locator("#locked")).to_be_visible()
    expect(page.locator("#lockedText")).to_contain_text("Open the link that nsf start printed")
    expect(page.locator("#menuBtn")).to_be_hidden()   # no menu while locked (the shell's locked mode)
    expect(page.locator("html[data-mode='locked']")).to_have_count(1)
    assert requests == []
    page.goto(console.base + "#token=" + "w" * 40)
    expect(page.locator("#lockedText")).to_contain_text("This link is no longer valid")
    assert "token" not in page.url
    page.goto(console.url)
    go(page, "teach")
    page.locator("#epochName").fill("e1")
    page.locator("#epochStart").click()
    expect(page.locator("#epochStatus")).to_have_text("Started epoch e1.")
    page.locator("#obsRoot").fill("cam1")
    page.locator("#obsId").fill("fixed-id")
    page.locator("#observeBtn").click()
    expect(page.locator("#observeStatus")).to_contain_text("Recorded fixed-id")
    page.locator("#obsId").fill("fixed-id")
    page.locator("#observeBtn").click()
    expect(page.locator("#observeStatus")).to_contain_text("Duplicate of evidence #1")
    page.locator('#bitGroup input[value="1"]').check()
    page.locator("#observeBtn").click()
    expect(page.locator("#observeStatus")).to_have_text(
        "Evidence id 'fixed-id' is already bound to a different observation")   # no "(HTTP 409)" (Day 1 package 7)
    expect(page.locator("#observeStatus")).to_have_class(re.compile("error"))
    page.locator("#obsRoot").fill("")
    page.locator("#observeBtn").click()
    expect(page.locator("#observeStatus")).to_have_text("Enter the root that produced this reading.")
    unexpected = [p for p in page.problems if "409" not in p and "403" not in p]
    assert not unexpected, unexpected


def test_phone_layout(seeded, new_page):
    SHOTS.mkdir(exist_ok=True)
    page = new_page(390, 844)
    page.goto(seeded.url)
    for view in VIEWS:
        go(page, view)
        if view == "graphs":
            open_graph(page)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), view
        controls = page.locator(f"#{view} :is(button, select, input:not([type=radio]):not([type=checkbox])), "
                                "header :is(a, button)")
        for box in (b.bounding_box() for b in controls.all() if b.is_visible()):
            assert box["height"] >= 43.5, (view, box)
    # every entry of the open menu (the sidebar's links before 3B) is a 44 px target too, as are its search and close
    page.locator("#menuBtn").click()
    expect(page.locator("#menu")).to_be_visible()
    entries = [e for e in page.locator("#menu :is(a, button, input)").all() if e.is_visible()]
    pages = [e["id"] for e in destinations() if e["app"] == "console" and e["menu"]]
    assert sorted(e.get_attribute("data-dest") for e in entries if e.get_attribute("data-dest")) == sorted(pages)
    for entry in entries:
        box = entry.bounding_box()
        assert box["height"] >= 43.5, ("menu", entry.get_attribute("data-dest") or entry.get_attribute("class"), box)
    page.keyboard.press("Escape")
    expect(page.locator("#menu")).to_be_hidden()
    go(page, "teach")
    beliefs, observe = page.locator("#h-beliefs").bounding_box(), page.locator("#h-observe").bounding_box()
    assert beliefs["y"] > observe["y"] and abs(beliefs["x"] - observe["x"]) < 2, "single column on a phone"
    expect(page.locator("#matchCard")).to_be_visible()
    page.screenshot(path=str(SHOTS / "console-phone.png"), full_page=True)
    page.locator("#epochSelect").select_option("bench")
    expect(page.locator("#probs [data-scope='camera:cam1'] .suspect")).to_be_visible()
    page.screenshot(path=str(SHOTS / "console-phone-change.png"), full_page=True)
    desktop = new_page(1280, 900)
    desktop.goto(seeded.url)
    go(desktop, "teach")
    epoch, observe = desktop.locator("#h-epoch").bounding_box(), desktop.locator("#h-observe").bounding_box()
    assert abs(epoch["y"] - observe["y"]) < 2 and observe["x"] > epoch["x"] + 200, "two columns from 1000px"
    # no sidebar (PRESENCE_ARCHITECTURE §3.5): at 1280×900 no navigation landmark shows until the menu opens, the menu
    # button is in the header's right half, and the content column is centred (Control mode)
    assert desktop.evaluate("""() => [...document.querySelectorAll('nav, [role=navigation]')]
        .filter(n => n.checkVisibility()).length""") == 0
    button = desktop.locator("#menuBtn").bounding_box()
    assert button["x"] >= 640 and button["y"] < 64, button
    main = desktop.locator("#main").bounding_box()
    assert abs(main["x"] - (1280 - main["x"] - main["width"])) < 2, main
    desktop.locator("#menuBtn").click()
    expect(desktop.locator("#menuList")).to_be_visible()
    assert not page.problems and not desktop.problems, (page.problems, desktop.problems)


def test_skip_link_keeps_the_page(console, new_page):
    """PRESENCE_ARCHITECTURE §3.1 and §3.4: "Skip to content" moves focus to the main area and changes neither the page
    nor the address nor the history (before 3B it jumped to Overview); an in-page `#main` arriving later is no route
    change either; a page loaded with `#main` has no page to keep and opens Presence once unlocked."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    go(page, "research")
    before = page.evaluate("[location.hash, history.length]")
    skip = page.locator("a.skip")
    skip.focus()           # the menu left the focus on the page's heading; the Tab order is test_console_shell_e2e's
    expect(skip).to_be_focused()
    box = skip.bounding_box()
    assert box["width"] > 1 and box["height"] > 1, box        # shown while it has the focus
    page.keyboard.press("Enter")
    expect(page.locator("#main")).to_be_focused()
    expect(page.locator("html[data-view='research']")).to_have_count(1)
    expect(page.locator("#research")).to_be_visible()
    assert page.evaluate("[location.hash, history.length]") == before
    hidden = skip.evaluate("e => { const r = e.getBoundingClientRect(); return [r.width, r.height]; }")
    assert hidden[0] <= 1 and hidden[1] <= 1, hidden          # clipped again once the focus has left it
    page.locator("a.skip").evaluate("a => a.click()")         # a click by code: the same handling
    assert page.evaluate("[location.hash, history.length]") == before
    page.evaluate("location.hash = '#main'")                  # typed in the address bar: no route change
    expect(page.locator("html[data-view='research']")).to_have_count(1)
    expect(page.locator("#research")).to_be_visible()
    # loaded with an old bookmark of #main: locked first (the token is never kept), then the link unlocks onto Presence
    fresh = new_page(1280, 900)
    fresh.goto(console.base + "#main")
    expect(fresh.locator("#locked")).to_be_visible()
    fresh.evaluate("t => { location.hash = '#token=' + t; }", TOKEN)
    landed(fresh)
    assert "token" not in fresh.url and "#main" not in fresh.url, fresh.url
    assert not page.problems and not fresh.problems, (page.problems, fresh.problems)


def scan(page, found, name):
    page.locator("details").evaluate_all("els => els.forEach(e => e.open = true)")
    result = page.evaluate("""axe.run(document,{resultTypes:['violations']}).then(r =>
        r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.map(n => n.target.join(' ')).slice(0,5)})))""")
    bad = [v for v in result if v["impact"] in ("serious", "critical")]
    if bad:
        found[name] = bad


@pytest.mark.parametrize("size", [(390, 844), (1280, 900)], ids=["phone", "desktop"])
def test_accessibility_axe(seeded, new_page, size):
    page = new_page(*size, bypass_csp=True)  # only so axe can be injected; the CSP is enforced in the other tests
    page.goto(seeded.url)
    landed(page)
    page.add_script_tag(path=str(AXE))
    found = {}
    for view in VIEWS:
        go(page, view)
        if view == "graphs":
            open_graph(page)
            expect(page.locator("#heatmap")).to_be_visible()
        if view == "teach":  # the default epoch shows the match panel; "bench" shows the change badge
            expect(page.locator("#matchCard")).to_be_visible()
            scan(page, found, "teach-match")
            page.locator("#epochSelect").select_option("bench")
            expect(page.locator("#probs [data-scope='camera:cam1'] .suspect")).to_be_visible()
            expect(page.locator("html[data-inflight='0']")).to_have_count(1)
        if view == "graphs":
            page.locator("#fmapBtn").click()
            expect(page.locator("#fmapResult table")).to_be_visible()
        scan(page, found, view)
    go(page, "evidence")
    page.locator("#evidenceTable button.danger").first.click()
    expect(page.locator("#confirmDialog")).to_be_visible()
    result = page.evaluate("""axe.run(document,{resultTypes:['violations']}).then(r =>
        r.violations.filter(v => ['serious','critical'].includes(v.impact)).map(v => v.id))""")
    if result:
        found["dialog"] = result
    page.keyboard.press("Escape")
    expect(page.locator("#confirmDialog")).to_be_hidden()
    assert found == {}


def focus_report(page, view):
    return page.evaluate("""(view) => {
        const scope = [...document.querySelectorAll('header, nav, #' + view)];
        const all = scope.flatMap(s => [...s.querySelectorAll('button, select, input, summary, a[href]')]).filter(e =>
          !e.disabled && e.checkVisibility() && getComputedStyle(e).visibility === 'visible');
        all.forEach((e, i) => e.dataset.k = i);
        return {buttons: all.filter(e => e.tagName === 'BUTTON').map(e => e.dataset.k), total: all.length,
                html: Object.fromEntries(all.map(e => [e.dataset.k, e.outerHTML.slice(0, 90)]))};
    }""", view)


@pytest.mark.parametrize("view", VIEWS)
def test_keyboard_reaches_every_enabled_button(seeded, new_page, view):
    page = new_page(1280, 900)
    page.goto(seeded.url)
    go(page, view)
    if view == "graphs":
        open_graph(page, 2)
        expect(page.locator("#gPromote")).to_be_enabled()
    page.locator("details").evaluate_all("els => els.forEach(e => e.open = true)")
    # The controls are tagged, then walked with Tab. A panel that is drawn again during the walk (a response or a
    # status update arriving) replaces its controls with untagged ones, so a tagged button can be gone from the page
    # by the time the walk would reach it (CI, Wave 2: the old report then raised on a null element and named
    # nothing). When that happened the walk is done once more on the page as it then stands; a button that is on the
    # page and not reached fails at once, and the failure names every control as it was when tagged.
    for attempt in (1, 2):
        report = focus_report(page, view)
        assert report["buttons"], view
        page.evaluate("document.activeElement && document.activeElement.blur()")
        reached, bad = set(), []
        for _ in range(report["total"] + 40):
            page.keyboard.press("Tab")
            info = page.evaluate("""() => {
                const e = document.activeElement, s = getComputedStyle(e);
                return {k: e.dataset.k ?? null, tag: e.tagName, id: e.id, outline: s.outlineStyle,
                        width: parseFloat(s.outlineWidth), focusVisible: e.matches(':focus-visible')};
            }""")
            if info["k"] is None:
                continue
            reached.add(info["k"])
            if not info["focusVisible"] or info["outline"] == "none" or info["width"] < 2:
                bad.append(info)
        assert not bad, bad
        missing = sorted(set(report["buttons"]) - reached, key=int)
        gone = page.evaluate("ks => ks.filter(k => !document.querySelector(`[data-k='${k}']`))", missing)
        unreached = [report["html"][k] for k in missing if k not in gone]
        assert not unreached, unreached
        if not gone:
            break
        assert attempt == 1, ("controls were replaced during both walks", [report["html"][k] for k in gone])
        page.evaluate("document.querySelectorAll('[data-k]').forEach(e => delete e.dataset.k)")
    assert not page.problems, page.problems


def test_gate_rejects_a_graph_no_better_than_no_graph(tmp_path, new_page):
    """An individual born under gate-v1 learns 192 populations: the dense fit fails there, and the page says so
    before the gate is run and after it rejected the snapshot (ADR-045)."""
    import numpy as np

    path = tmp_path / "older.sqlite"
    db = store.create(path, time.time(), birth_rules=(store.GATE_V1,))
    try:
        n, now = 192, time.time()
        rng = np.random.default_rng(7)
        a = np.zeros((n, n))
        for j in range(n):
            idx = rng.choice(np.delete(np.arange(n), j), 3, replace=False)
            a[j, idx] = rng.choice([-1., 1.], 3) * rng.uniform(.17, .25, 3)
        ids = {}
        for split, length in (("train", 1536), ("validation", 256), ("heldout", 512)):
            prev, states, targets = np.zeros(n), np.empty((length, n)), np.empty((length, n))
            for t in range(length):
                residual = a @ prev + rng.normal(0, .065, n)
                states[t], targets[t] = prev, residual
                prev = .2 * prev + residual + rng.normal(0, .6, n) * (rng.random(n) < .22)
            ids[split] = datasets.add(db, "wide", split, states, targets, "simulated", now)
        revision = graphs.learn(db, "wide", now, train=ids["train"], validation=ids["validation"], holder="test")
        assert graphs.show(db, revision)["metrics"]["beats_no_graph"] is False
    finally:
        db.close()
    server = ConsoleServer(path, 0, token=TOKEN)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        page = new_page(1280, 900)
        page.goto(server.url)
        landed(page)
        go(page, "graphs")
        open_graph(page, revision)
        expect(page.locator("#graphDetail")).to_contain_text("Scoring rule")
        expect(page.locator("#graphDetail")).to_contain_text("gate-v1")
        expect(page.locator("#graphDetail")).to_contain_text("Against no graph")
        expect(page.locator("#graphDetail")).to_contain_text("not better: a graph with no edges has validation MSE")
        expect(page.locator("#graphDetail")).to_contain_text("The promotion gate rejects such a snapshot.")
        page.locator("#gPromote").click()
        expect(page.locator("#graphStatus")).to_contain_text(
            f"Gate rejected revision #{revision}. Not met: Better than a graph with no edges.")
        expect(page.locator("#gateSummary")).to_contain_text("Rejected")
        expect(page.locator("#gateSummary")).to_contain_text("Failed: Better than a graph with no edges (rule gate-v1)")
        expect(page.locator("#gateChecklist li")).to_have_count(6)
        failed = page.locator('#gateChecklist li[data-check="beats_no_graph"]')
        expect(failed).to_contain_text("Failed")
        expect(failed).to_contain_text("is not below")
        expect(failed).to_contain_text("this snapshot has learned nothing that helps")
        for name in ("independent_heldout", "heldout_gain", "retention", "byte_budget", "lineage_intact"):
            expect(page.locator(f'#gateChecklist li[data-check="{name}"]')).to_contain_text("Passed")
        expect(page.locator('#revisionGroups [data-context="wide"]')).to_contain_text("rejected")
    finally:
        server.shutdown()
        server.server_close()


def test_the_graph_rule_migration_is_shown_on_the_overview_and_the_archived_graph(tmp_path, new_page):
    """An individual made by older software (gate-v1 alone, an active graph worse than no graph, no migration record)
    is migrated when the console first opens it (ADR-047); the overview names what changed and the archived graph's
    detail says why."""
    import json

    import numpy as np

    from neuroscifi.graph_store import decode, encode
    from neuroscifi.instance import graph_migration

    path = tmp_path / "older.sqlite"
    db = store.create(path, time.time(), birth_rules=(store.GATE_V1,))
    try:
        now = time.time()
        ids = datasets.simulate(db, "desk", now, seed=813240)
        fitted = graphs.learn(db, "desk", now, train=ids["train"], validation=ids["validation"], holder="test")
        shown = graphs.show(db, fitted)
        blob = db.execute("SELECT blob FROM graph_revisions WHERE id=?", (fitted,)).fetchone()[0]
        with store.write(db):
            db.execute("UPDATE graph_revisions SET status='rejected' WHERE id=?", (fitted,))
            bad = graphs._insert_revision(db, context="desk", parent_id=None, status="active",
                                          blob=encode(-np.asarray(decode(blob)), shown["degree"], shown["bits"]),
                                          rule_version="gate-v1", origin="learner",
                                          metrics={"validation_dataset": ids["validation"]}, now=now)
            db.execute("UPDATE graph_revisions SET decision=? WHERE id=?", (json.dumps({"action": "promote"}), bad))
            db.execute("DELETE FROM meta WHERE key=?", (graph_migration.MARKER,))
    finally:
        db.close()
    server = ConsoleServer(path, 0, token=TOKEN)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        page = new_page(1280, 900)
        page.goto(server.url)
        landed(page)
        go(page, "overview")
        expect(page.locator("#birth")).to_contain_text("Graph rules")
        expect(page.locator("#birth")).to_contain_text("moved from gate-v1 to best-learner-v1")
        expect(page.locator("#birth")).to_contain_text(f"archived revision {bad} (desk): worse than a graph with no edges")
        go(page, "graphs")
        expect(page.locator('#revisionGroups [data-context="desk"]')).to_contain_text("archived")
        open_graph(page, bad)
        expect(page.locator("#gateSummary")).to_contain_text("by the graph-rule migration")
        expect(page.locator("#gateSummary")).to_contain_text("Roll back to use it again.")
        assert not page.problems, page.problems
    finally:
        server.shutdown()
        server.server_close()
