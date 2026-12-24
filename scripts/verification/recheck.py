"""Re-read the first cited GitHub or DOI passage independently of the worker. Only public benchmark outputs."""
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from results import dist, live, offline, phone

from neuroscifi.webcortex.config import USER_AGENT


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url):
    with build_opener(NoRedirect).open(Request(url, headers={"User-Agent": USER_AGENT}), timeout=10) as res:
        return json.loads(res.read(2_000_000))


def normalize(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("’", "'").casefold().split())


def records(url):
    release = re.fullmatch(r"https://github.com/([\w.-]+/[\w.-]+)/releases/tag/([\w.+-]+)", url)
    if release:
        api = f"https://api.github.com/repos/{release[1]}/releases/tags/{release[2]}"
        data = fetch(api)
        if data["html_url"] == url and not data["draft"] and not data["prerelease"]:
            yield "github", data["published_at"][:10], data["body"]
    doi = re.fullmatch(r"https://doi.org/(10\.\d+/[\w.+-]+)", url)
    if doi:
        try:
            record = fetch("https://api.crossref.org/works/" + doi[1])["message"]
            if record["DOI"].casefold() == doi[1].casefold() and "abstract" in record:
                date = record["published"]["date-parts"][0]
                yield "crossref", "-".join(f"{p:02}" for p in date), record["abstract"]
        except HTTPError as e:
            if e.code not in (404, 429):
                raise
        record = fetch("https://api.openalex.org/works/" + url)
        if record["doi"].casefold() == url.casefold() and not record.get("is_retracted"):
            index = record.get("abstract_inverted_index") or {}
            tokens = sorted((pos, word) for word, positions in index.items() for pos in positions)
            yield "openalex", record["publication_date"], " ".join(word for _, word in tokens)


def check(report):
    first = next((a for a in report["answer"] if a["status"] != "summary"), {})
    answer = first.get("text", "")
    out = {"checked": time.time(), "passage_matched": False, "in_window": False, "errors": []}
    for src in report["sources"]:
        if not answer or src["n"] not in first.get("citations", []) or not src["published_at"]:
            continue
        try:
            for provider, date, passage in records(src["url"]):
                if normalize(answer) not in normalize(passage) or not src["published_at"].startswith(date):
                    continue
                age = (datetime.fromisoformat(report["as_of"]) - datetime.fromisoformat(src["published_at"])).total_seconds()
                return {**out, "passage_matched": True, "index": provider, "url": src["url"], "published": date,
                        "in_window": 0 <= age <= report["freshness"]["required_seconds"]}
        except (OSError, ValueError, TypeError, KeyError) as e:
            out["errors"].append(type(e).__name__)
    return out


def discovery_trace(run):
    return {
        "first_publications": {name: row.get("report", {}).get("first_publication")
                               for name, row in run["scenarios"].items() if name in ("A", "B", "E")},
        "scholarly_providers": {p["name"]: {"calls": p["calls"], "successes": p["successes"]}
                                for p in run["providers"] if p.get("name") in ("openalex", "europepmc")},
    }


def reduce(root, dest):
    def read(name):
        return json.loads((root / (name + ".json")).read_text())

    current = read("connected")
    if (root / "live0.json").exists():
        before = live(read("live0"))
    else:
        # The intermediate implementation was a working tree. Use its archived measurements
        # when there is no separately captured public before-run in the reproduction folder.
        saved = Path(__file__).resolve().parents[2] / "docs/quality/evidence/verified-research/followup/results.json"
        before = json.loads(saved.read_text())["live_before"]
    held, registry = read("holdout"), read("registry")
    latency = read("latency")
    data = dict(generated=datetime.now(timezone.utc).isoformat(), live_before=before, live=live(current),
                discovery=discovery_trace(current),
                public_rechecks={k: check(current["scenarios"][k]["report"]) for k in ("A", "B", "E")},
                offline=offline(read("scored"), False), phone=phone(root / "scheduled.log"),
                worker=registry["groups"], worker_seconds=dist(registry["rows"]), peak_bytes=registry["peak_rss_bytes"],
                controls=held["passed"], counts=held["total"],
                delayed={k: latency[k] for k in ("delay_seconds", "windows", "identical_outcomes", "differences")})
    dest.mkdir(parents=True, exist_ok=True)
    for name, payload in (("results", data), ("registry", registry), ("holdout", held)):
        text = json.dumps(payload, indent=2, allow_nan=False) + "\n"
        if any(token in text for token in ("/Users/", "/private/", "task_id", "host_digest", "Authorization:", "Bearer ")):
            raise ValueError("unexpected capture field")
        (dest / (name + ".json")).write_text(text)


if __name__ == "__main__":
    reduce(Path(sys.argv[1]), Path(sys.argv[2]))
