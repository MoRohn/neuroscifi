"""Public synthetic probes. Same script and assertions on the baseline and working tree."""
import json
from pathlib import Path
import tempfile
import time

from neuroscifi.dialogue.turn import for_research_without_model
from neuroscifi.instance import store
from neuroscifi.webcortex import intent, orchestrator, services, state
from neuroscifi.webcortex.fixtureweb import FixtureWeb
from neuroscifi.webcortex.types import SearchResult
from neuroscifi.voice import commands

PAGE = """<html><body><main><h1>Water survey</h1>
<label>Year<select onchange="setTimeout(()=>document.getElementById('result').textContent=
'In 2024 the annual water survey recorded 875 herons at the estuary.',100)">
<option>2023</option><option>2024</option></select></label>
<output id="result">In 2023 the annual water survey recorded 342 herons at the estuary.</output>
<script>document.title="Annual survey"</script></main></body></html>"""


class Record:
    name = "pypi"
    kinds = {"technical"}

    def search(self, query, limit, **kwargs):
        released = time.time()-60
        return [SearchResult("https://pypi.org/project/riverlib/", "riverlib 7.2.1", "",
                             self.name, kind="package", published_at=released,
                             metadata={"package": "riverlib", "ecosystem": "PyPI", "latest": "7.2.1",
                                       "released_at": released, "yanked": False})]


class Noise:
    name = "noise"
    kinds = {"technical"}

    def search(self, query, limit, **kwargs):
        time.sleep(1)
        return [SearchResult("http://noise.example/", "riverlib", "Latest version 99.0", self.name)]


def run():
    q = "Harbor bus schedule tomorrow"
    print(json.dumps(dict(routing=for_research_without_model(q), voice=commands.parse(q).kind,
                          followup=intent.followup("What about Sunday?", "Is Harbor bus running tomorrow?"))))
    web = FixtureWeb().start()
    web.add("survey.example", "/", PAGE)
    web.add("noise.example", "/", "<html>Welcome</html>")
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)/"probe.sqlite"
        db = store.create(path, time.time())
        state.set_config(db, {"enabled": True}, time.time())
        svc = services.build(db, path, providers=[Noise(), Record()], fixture=web)
        try:
            for question in ("What is the latest version of riverlib on PyPI?",
                             "How many herons did the water survey record in 2024? http://survey.example/"):
                start = time.monotonic()
                task = orchestrator.submit(db, question, time.time())
                done = orchestrator.run(db, task["id"], svc)
                report = done["result"] or {}
                print(json.dumps(dict(question=question, seconds=time.monotonic()-start,
                                      status=done["status"], usage=done["usage"],
                                      claims=[c["text"] for c in report.get("answer", []) if c["status"] != "summary"],
                                      events=[e["detail"] for e in state.events(db, task["id"])
                                              if e["kind"] in ("render", "search", "stage", "error")])))
        finally:
            svc.close()
            db.close()
            web.stop()


if __name__ == "__main__":
    run()
