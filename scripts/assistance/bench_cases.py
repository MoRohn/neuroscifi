"""Frozen inputs of the 33 public document workflows, copied from e00df223, and the proof that the copy is exact.

The inputs are copied so that a later edit of the scripts or tests in a measured tree cannot change what is asked of
it. `python bench_cases.py BASELINE_TREE` (run by `bench.py selfcheck`, with that tree's python: the packet PDF needs
pypdf) reads the four definitions with `git show e00df223:...`, runs only their input-building statements against a
recorder and compares the result with the functions here.
"""
import ast
import hashlib
from io import BytesIO
import subprocess
import sys

FROZEN = "e00df223cb9c5e7c7b0924ac50a33ca551b2b6c4"

# URL, requested term, independent first-page text witness, page.
PDF = [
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
CSV = [
    ("mwaskom/seaborn-data/master/iris.csv", "species", "setosa"),
    ("plotly/datasets/master/2014_usa_states.csv", "State", "Alaska"),
    ("vega/vega-datasets/main/data/seattle-weather.csv", "weather", "drizzle"),
    ("cs109/2014_data/master/countries.csv", "Region", "AFRICA"),
    ("mwaskom/seaborn-data/master/penguins.csv", "island", "Torgersen"),
    ("mwaskom/seaborn-data/master/tips.csv", "day", "Sun"),
]
DEVICE = ("filtered", "slow", "chunked", "renamed", "follow", "dropped")
POCKET = [
    ("Vail", "housing", "revised"), ("Ashton", "roads", "slow"), ("Hillview", "zoning", "renamed"),
    ("Oakton", "schools", "duplicate"), ("Tilden", "lighting", "missing"), ("Cove", "water", "request"),
]

CASES = {f"pdf-{i:02d}": ("pdf", (i, *row)) for i, row in enumerate(PDF, 1)}
CASES |= {f"csv-{i:02d}": ("csv", (i, *row)) for i, row in enumerate(CSV, 1)}
CASES |= {f"dev-{variant}": ("dev", (variant,)) for variant in DEVICE}
CASES |= {f"pkt-{row[0].lower()}": ("pkt", row) for row in POCKET}


def pdf_question(url, term):
    return f'Find the PDF at {url} and find the {term} page numbers.'


def pdf_skip(i):
    return ["openalex", "europepmc", "pubmed", "crossref", "arxiv"] if i%2 else ["openwebsearch", "brave"]


def csv_url(path):
    return "https://raw.githubusercontent.com/" + path


def csv_question(path, column, value):
    return f"Find the CSV at {csv_url(path)} where {column} = {value} and save it in my work folder on laptop."


def device_inputs(variant):
    hits = "East,10,kWh\r\n" * (1600 if variant == "chunked" else 1)
    expected = ("Zone,Power,Unit\r\n" + hits).encode()
    return {"expected": expected, "name": "document-" + hashlib.sha256(expected).hexdigest()[:20] + ".csv",
            "q": "Find the CSV at http://grid.example/ where Zone = East",
            "save": "save it in my approved work folder on laptop"}


def device_site(web, variant, expected):
    anchor = "Power readings CSV" if variant != "renamed" else "Extract observations"
    web.add("grid.example", "/", f'<main><a target="_blank" href="/data.csv">{anchor}</a></main>')
    web.add("grid.example", "/data.csv", expected + b"West,12,kWh\r\n", content_type="text/csv",
            delay=0.25 if variant == "slow" else 0)


def packet_pdf(place, topic):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                                NameObject("/Subtype"): NameObject("/Type1"),
                                                NameObject("/BaseFont"): NameObject("/Helvetica")}))
    for text in (f"{place} City Council Meeting Packet - Revised - August 14, 2026", "Item 8 - " + topic):
        sheet = writer.add_blank_page(600, 200)
        sheet[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject(
            {NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 10 Tf 10 50 Td ({text}) Tj ET".encode())
        sheet[NameObject("/Contents")] = writer._add_object(stream)
    data = BytesIO()
    writer.write(data)
    return data.getvalue()


def packet_site(site, case, data):
    label = "Full package PDF" if case == "renamed" else "Meeting packet PDF"
    revise = "" if case == "missing" else "Revised"
    site.add("city.example", "/", '<main><iframe src="http://records.example/list"></iframe></main>')
    site.add("records.example", "/list", f'''<main><a href="/expired.pdf">{label} Revised July 17, 2026</a>
            <a href="/original.pdf">{label} August 14, 2026</a>
            <a href="/file" aria-label="{label} {revise} August 14, 2026" target="_blank">View</a>''' +
             (f'<a href="/file">{label} {revise} August 14, 2026</a>' if case == "duplicate" else "") + "</main>")
    site.add_redirect("records.example", "/file", "http://files.example/doc.pdf")
    site.add("files.example", "/doc.pdf", data, content_type="application/pdf",
             delay=0.2 if case == "slow" else 0)


def packet_question(place, topic, case):
    query = (f"Find the latest meeting packet for {place} City Council at http://city.example/."
             f" Check whether it was revised, find the {topic} items and their page numbers.")
    return query + (" Save it in my work folder on laptop." if case == "request" else "")


# ---- the proof ----------------------------------------------------------------------------------------------------

class _Recorder:
    """Stands in for FixtureWeb: keeps the registrations."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a, **kw: self.calls.append((name, a, kw))


def _source(tree, path):
    return ast.parse(subprocess.run(["git", "-C", tree, "show", f"{FROZEN}:{path}"], check=True, text=True,
                                    capture_output=True).stdout)


def _function(module, name):
    return next(n for n in ast.walk(module) if isinstance(n, ast.FunctionDef) and n.name == name)


def _names(node):
    return {t.id for t in getattr(node, "targets", [getattr(node, "target", None)]) if isinstance(t, ast.Name)}


def _registers(node, web):
    """An expression statement that is only a registration on the fixture web."""
    return (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute) and isinstance(node.value.func.value, ast.Name)
            and node.value.func.value.id == web and node.value.func.attr.startswith("add"))


def _run(statements, scope):
    exec(compile(ast.Module(list(statements), []), "frozen", "exec"), scope)
    return scope


def _assigned(function, name):
    return next(n for n in ast.walk(function) if isinstance(n, ast.Assign) and name in _names(n))


def passed_expression(module, function):
    """The `passed = ...` expression of a grader, position free."""
    return ast.dump(_assigned(_function(module, function), "passed").value)


def check(tree):
    """{check: bool}. Every one must be true."""
    out = {}
    live = _source(tree, "scripts/assistance/live.py")
    out["pdf cases"] = ast.literal_eval(next(n for n in live.body if "CASES" in _names(n)).value) == PDF
    evaluate = _function(live, "evaluate")
    ask, skip = _assigned(evaluate, "q"), _assigned(evaluate, "skip")
    out["pdf questions"] = all(_run([ask], {"url": r[0], "term": r[1]})["q"] == pdf_question(r[0], r[1]) for r in PDF)
    out["pdf providers left out"] = all(_run([skip], {"i": i})["skip"] == pdf_skip(i) for i in range(1, 16))

    flows = _source(tree, "scripts/assistance/workflows.py")
    out["csv cases"] = ast.literal_eval(next(n for n in flows.body if "CASES" in _names(n)).value) == CSV
    build = [_assigned(_function(flows, "workflow"), n) for n in ("url", "question")]
    asked = [_run(build, {"listing": None, "path": p, "column": c, "value": v}) for p, c, v in CSV]
    out["csv questions"] = [(a["url"], a["question"]) for a in asked] == [(csv_url(r[0]), csv_question(*r)) for r in CSV]

    device = _function(_source(tree, "tests/nervous/mesh/test_document_delivery.py"), "test_document_task")
    block = next(n for n in device.body if isinstance(n, ast.With))
    build = ([n for n in device.body if _names(n) & {"hits", "expected", "name"}]
             + [n for n in block.body if _names(n) & {"anchor"} or _registers(n, "web")]
             + [_assigned(device, n) for n in ("q", "save")])
    for variant in DEVICE:
        web, mine = _Recorder(), _Recorder()
        frozen = _run(build, {"variant": variant, "web": web, "hashlib": hashlib})
        copied = device_inputs(variant)
        device_site(mine, variant, copied["expected"])
        out["device " + variant] = (web.calls == mine.calls and len(web.calls) == 2
                                    and all(frozen[k] == copied[k] for k in copied))

    pocket = _source(tree, "tests/test_pocket_research.py")
    packet = _function(pocket, "test_packet_from_paired_phone")
    out["pocket cases"] = ast.literal_eval(packet.decorator_list[0].args[1]) == POCKET
    block = next(n for n in packet.body if isinstance(n, ast.With))
    build = ([n for n in packet.body[1:packet.body.index(block)]
              if not (isinstance(n, ast.ImportFrom) and n.module.startswith("neuroscifi")) and "a" not in {
                  e.id for t in getattr(n, "targets", []) if isinstance(t, ast.Tuple) for e in t.elts}]
             + [n for n in block.body if _registers(n, "site") or "query" in _names(n)
                or (isinstance(n, ast.If) and "query" in _names(n.body[0]))])
    for place, topic, case in POCKET:
        site, mine = _Recorder(), _Recorder()
        frozen = _run(build, {"place": place, "topic": topic, "case": case, "site": site})
        data = packet_pdf(place, topic)
        packet_site(mine, case, data)
        out["pocket " + place] = (frozen["data"].getvalue() == data and site.calls == mine.calls
                                  and len(site.calls) == 4 and frozen["query"] == packet_question(place, topic, case))

    from pathlib import Path
    graders = ast.parse(Path(__file__).with_name("bench_child.py").read_text())
    out["pdf pass rule"] = passed_expression(live, "evaluate") == passed_expression(graders, "grade_pdf")
    out["csv pass rule"] = passed_expression(flows, "workflow") == passed_expression(graders, "grade_csv")
    return out


if __name__ == "__main__":
    results = check(sys.argv[1])
    for label, same in results.items():
        print(f"{'same     ' if same else 'DIFFERENT'} {label}")
    print(f"{sum(results.values())} of {len(results)} equal {FROZEN[:8]}")
    raise SystemExit(0 if all(results.values()) else 1)
