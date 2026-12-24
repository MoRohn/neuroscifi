"""Public, read-only outcomes. Run from an isolated checkout with the web extra installed."""
import json
from pathlib import Path
import tempfile
import time
from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.webcortex import orchestrator, services, state

# URL, requested term, independent first-page text witness, page.
CASES = [
    ("https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf", "dummy", "dummy pdf file", 1),
    ("https://www.orimi.com/pdf-test.pdf", "Congratulations", "pdf test", 1),
    ("https://www.rfc-editor.org/rfc/rfc9110.pdf", "Semantics", "http semantics", 1),
    ("https://arxiv.org/pdf/1706.03762", "attention", "attention is all you need", 1),
    ("https://bitcoin.org/bitcoin.pdf", "electronic", "peer-to-peer", 1),
    ("https://www.irs.gov/pub/irs-pdf/fw9.pdf", "taxpayer", "identification", 1),
    ("https://www.adobe.com/support/products/enterprise/knowledgecenter/media/c4611_sample_explain.pdf", "Adobe", "adobe", 1),
    ("https://www.africau.edu/images/default/sample.pdf", "sample", "sample", 1),
    ("https://www.nasa.gov/wp-content/uploads/2023/03/ochmo-std-001.pdf", "health", "health", 1),
    ("https://www.cs.cmu.edu/~15131/f17/topics/piazza/latex-example.pdf", "LaTeX", "latex", 1),
    ("https://www.learningcontainer.com/wp-content/uploads/2019/09/sample-pdf-file.pdf", "sample", "sample", 1),
    ("https://www.pdf995.com/samples/pdf.pdf", "pdf", "pdf", 1),
    ("https://www.antennahouse.com/hubfs/xsl-fo-sample/pdf/basic-link-1.pdf", "link", "link", 1),
    ("https://www.gnu.org/licenses/gpl-3.0.pdf", "license", "general public license", 1),
    ("https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf", "standard", "standard", 1),
]


def evaluate(i, case):
    url, term, witness, page = case
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "db"
        db = store.create(path, time.time())
        cfg = state.get_config(db)
        skip = ["openalex", "europepmc", "pubmed", "crossref", "arxiv"] if i%2 else ["openwebsearch", "brave"]
        state.set_config(db, {"enabled": True, "providers": [p for p in cfg.providers if p not in skip]}, time.time())
        svc = services.build(db, path)
        try:
            start = time.monotonic()
            q = f'Find the PDF at {url} and find the {term} page numbers.'
            t = orchestrator.submit(db, q, time.time(), origin="console", surface="console")
            done = orchestrator.run(db, t["id"], svc)
            elapsed = time.monotonic() - start
            report = done.get("result") or {}
            a = report.get("assistance") or {}
            errors = [e.get("code") for e in (state.task(db, t["id"])["checkpoint"] or {}).get("failures", [])]
            text = " ".join(v["text"] for v in report.get("answer", []))
            src = [s for s in state.sources(db, t["id"]) if s["url"] == url and s["kind"] == "pdf"]
            passed = bool(src and witness in " ".join(text.casefold().split()) and
                          f"p. {page} " in text and any(s.get("cited") for s in report["sources"]))
            return dict(case=i, domain=url.split("/")[2], status=done["status"], verified=passed,
                        seconds=round(elapsed, 3), first_ms=a.get("first_ms"), errors=errors,
                        usage=done["usage"], excerpt=text[:185])
        except ValidationError:
            return dict(case=i, domain=url.split("/")[2], status="privacy screen", verified=False)
        finally:
            svc.close()
            db.close()


if __name__ == "__main__":
    for i, case in enumerate(CASES, 1):
        print(json.dumps(evaluate(i, case)), flush=True)
