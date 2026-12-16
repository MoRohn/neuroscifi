"""The owner console (the product's ConsoleServer, as `nsf console --web-worker` builds it) with its embedded research
worker pointed at the product's own offline web: webcortex.fixtureweb.FixtureWeb (a loopback HTTP server that answers
for invented public hosts; its connector refuses anything else) and providers.corpus.CorpusProvider (search results
from a fixed list). This is how tests/e2e/test_console_research.py runs research offline. Everything runs inside the
run's private network namespace. Usage: launch_console.py DB PORT URL_FILE WORD"""
import sys, threading, time
from datetime import datetime, timezone
from pathlib import Path

from neuroscifi.console.server import ConsoleServer
from neuroscifi.webcortex.fixtureweb import FixtureWeb
from neuroscifi.webcortex.providers.corpus import CorpusProvider

db, port, url_file, word = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
NOW = time.time()


def day(n):
    return datetime.fromtimestamp(NOW - n * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


REL = datetime.fromtimestamp(NOW - 3 * 86400, timezone.utc).strftime("%d %B %Y").lstrip("0")
PAGES = {
    ("news-one.example", "/c"): (f"{word} compiler 4.2 released", day(2), [
        f"The {word} compiler version 4.2.0 was released on {REL} by the {word} project team.",
        "The release adds faster incremental builds for large embedded projects."]),
    ("tech-two.example", "/n/c42"): (f"{word} 4.2 is out", day(1), [
        f"The {word} compiler version 4.2.0 was released on {REL} after a long beta.",
        "Developers report that the compiler now supports more targets."]),
    ("blog-three.example", "/r"): (f"Hands on with the {word} compiler", day(1), [
        f"We tested the {word} compiler version 4.2.0 released on {REL} on three boards.",
        "Build times dropped by 30 percent in our tests."]),
}


def html(title, date, paras):
    body = "".join(f"<p>{p}</p>" for p in paras)
    return (f"<html><head><title>{title}</title><meta property='article:published_time' content='{date}'></head>"
            f"<body><article><h1>{title}</h1>{body}</article></body></html>")


web = FixtureWeb().start()
for (host, path), page in PAGES.items():
    web.add(host, path, html(*page))
results = [{"url": f"http://{h}{p}", "title": t, "snippet": " ".join(ps)[:160]} for (h, p), (t, _, ps) in PAGES.items()]
server = ConsoleServer(Path(db), port, web_worker=True,
                       worker_options={"fixture": web, "providers": [CorpusProvider(results)]})
Path(url_file).write_text(f"http://127.0.0.1:{port}/#token={server.token}\n")
print("console up", flush=True)
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    while True:
        time.sleep(3600)
except KeyboardInterrupt:
    pass
