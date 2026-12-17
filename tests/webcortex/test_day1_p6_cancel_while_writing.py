"""Day 1 package 6 (DAY1-L09, G4): a cancel asked while the answer is being written ends the task cancelled.

Live, Cancel at step 4 of 4 showed "Stopping…" and then "Finished": the cancel was read only before network steps, and
the model call that writes the answer ran on to "completed"."""
from neuroscifi.inference import config as iconfig
from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator, state

from test_orchestrator import QUESTION, T0, build, individual, one_page_at_a_time, site  # noqa: F401


class CancelWhileWriting:
    """A stand-in answer model: while it writes the answer, another connection asks to cancel the task."""

    def __init__(self, path):
        self.cfg = iconfig.InferenceConfig(base_url="http://127.0.0.1:1/v1", model="m", reasoning=True,
                                           self_critique=False)
        self.path, self.task_id, self.calls = path, None, []

    def locality(self):
        return ("remote", "a stand-in")

    def structured(self, messages, schema, **kw):
        self.calls.append(kw.get("purpose"))
        if kw.get("purpose") == "research_answer":
            other = store.connect(self.path)
            try:
                orchestrator.cancel(other, self.task_id, T0 + 1)
            finally:
                other.close()
        return {"answer": [], "gaps": []}, []


def test_a_cancel_while_the_answer_is_written_ends_cancelled(individual, site):  # noqa: F811
    db, path = individual
    one_page_at_a_time(db)
    task = orchestrator.submit(db, QUESTION, T0, mode="quick_lookup")
    services = build(db, path, site)
    with store.write(db):   # the run holds the lease, so cancel() requests instead of cancelling outright
        state.update_task(db, task["id"], T0, lease_holder=services.holder, lease_expires_at=T0 + 600)
    model = CancelWhileWriting(path)
    model.task_id = task["id"]
    services.inference = model
    try:
        done = orchestrator.run(db, task["id"], services)
    finally:
        services.close()
    assert "research_answer" in model.calls
    assert done["status"] == "cancelled", done["status"]
    assert any("cancelled" in item for item in done["result"]["limitations"])
    assert db.execute("SELECT count(*) FROM web_knowledge").fetchone()[0] == 0     # nothing consolidated
    assert [e["kind"] for e in state.events(db, task["id"])][-1] == "cancelled"
