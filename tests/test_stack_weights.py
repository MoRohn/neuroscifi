"""neuroscifi.stack.weights: the pinned catalog of model weights, and the downloader against a local http.server
standing in for huggingface.co (resume, size and sha256 checks, redirects, interruption)."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import threading
from urllib.request import Request, build_opener

import pytest

from neuroscifi import __version__
from neuroscifi.stack import weights

# What the docs quote: files and bytes per model folder (catalog.json, built from the reference host's folders).
TOTALS = {"qwen3-30b-a3b-instruct-2507-fp8": (11, 31_195_072_366), "qwen3-embedding-0.6b": (10, 1_207_470_234),
          "qwen3-reranker-0.6b": (12, 1_207_472_032), "whisper-large-v3-turbo": (11, 1_622_443_339),
          "kokoro-82m": (14, 333_495_623), "holo-3.1-9b": (13, 18_842_763_653)}
REPOS = {"qwen3-30b-a3b-instruct-2507-fp8": ("Qwen/Qwen3-30B-A3B-Instruct-2507-FP8",
                                             "5a5a776300a41aaa681dd7ff0106608ef2bc90db"),
         "qwen3-embedding-0.6b": ("Qwen/Qwen3-Embedding-0.6B", "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"),
         "qwen3-reranker-0.6b": ("Qwen/Qwen3-Reranker-0.6B", "e61197ed45024b0ed8a2d74b80b4d909f1255473"),
         "whisper-large-v3-turbo": ("openai/whisper-large-v3-turbo", "41f01f3fe87f28c78e2fbf8b568835947dd65ed9"),
         "kokoro-82m": ("hexgrad/Kokoro-82M", "f3ff3571791e39611d31c381e3a41a3af07b4987"),
         "holo-3.1-9b": ("Hcompany/Holo-3.1-9B", "bcd6a36af9f100f57cba28e2bf6481ac3feedf33")}


def test_the_catalog_pins_every_file_of_the_six_models():
    """The five stack models and the optional vision model (NERVOUS N4v; files and sha256 checked against the
    reference host's folder of that revision)."""
    data = {folder: entry for folder, entry in weights.catalog().items() if not entry.get("only")}
    assert set(data) == set(TOTALS)             # an entry marked "only" is one platform's provider's (MS-21)
    for folder, entry in data.items():
        assert (entry["repo"], entry["revision"]) == REPOS[folder]
        assert re.fullmatch(r"[0-9a-f]{40}", entry["revision"])
        assert entry["licence"] in ("Apache-2.0", "MIT") and \
            entry["service"] in ("model", "memory", "voice", "vision")
        paths = [f["path"] for f in entry["files"]]
        assert len(paths) == len(set(paths)) and "config.json" in paths
        for item in entry["files"]:
            assert isinstance(item["size"], int) and item["size"] > 0
            assert re.fullmatch(r"[0-9a-f]{64}", item["sha256"]), item
            assert not item["path"].startswith((".", "/")) and ".." not in item["path"]
            assert item["path"] not in ("REVISION", "README.md", ".gitattributes") and ".cache" not in item["path"]
        assert (len(entry["files"]), weights.total_bytes(folder)) == TOTALS[folder]
    # the 35.6 GB the README quotes for the stack; the optional vision model adds 18.8 GB only when fetched by name
    assert sum(total for name, (_, total) in TOTALS.items() if name != "holo-3.1-9b") == 35_565_953_594
    assert weights.folders("vision") == ["holo-3.1-9b"]
    assert weights.folders("memory") == ["qwen3-embedding-0.6b", "qwen3-reranker-0.6b"]
    assert weights.folders("search") == []


def test_the_catalog_is_package_data():
    import tomllib
    from pathlib import Path
    project = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text())
    assert "catalog.json" in project["tool"]["setuptools"]["package-data"]["neuroscifi.stack"]


# ---- the downloader ------------------------------------------------------------------------------------------------

BODY = bytes(range(256)) * 64          # 16 KiB


def catalog_of(body=BODY, size=None):
    return {"tiny": {"service": "model", "repo": "org/tiny", "revision": "b" * 40, "licence": "MIT",
                     "files": [{"path": "sub/model.bin", "size": len(body) if size is None else size,
                                "sha256": hashlib.sha256(body).hexdigest()},
                               {"path": "config.json", "size": 2, "sha256": hashlib.sha256(b"{}").hexdigest()}]}}


class Hub:
    """A stand-in for huggingface.co on 127.0.0.1: serves `files`, honours Range unless told not to."""

    def __init__(self):
        self.files, self.seen, self.mode = {}, [], {}
        hub = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                hub.seen.append({"path": self.path, "headers": dict(self.headers)})
                name = self.path.rsplit("/", 1)[-1]
                mode = hub.mode.get(name)
                if mode == "redirect":
                    self.send_response(302)
                    self.send_header("Location", hub.mode["target"])
                    self.end_headers()
                    return
                data = hub.files[name]
                start = 0
                ranged = re.fullmatch(r"bytes=(\d+)-", self.headers.get("Range") or "")
                if ranged and mode != "no-range":
                    start = int(ranged.group(1))
                    if start >= len(data):
                        self.send_response(416)
                        self.end_headers()
                        return
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
                else:
                    self.send_response(200)
                self.send_header("Content-Length", str(len(data) - start))
                self.end_headers()
                if mode == "cut":                       # the connection drops half way
                    self.wfile.write(data[start:start + (len(data) - start) // 2])
                    self.wfile.flush()
                    self.close_connection = True
                    return
                self.wfile.write(data[start:])

            def log_message(self, *a):
                pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()

    def opener(self, request, timeout):
        """What weights._open does, with huggingface.co pointed at this server (its redirect rules kept)."""
        assert request.full_url.startswith("https://huggingface.co/")
        local = Request(request.full_url.replace("https://huggingface.co", self.base, 1),
                        headers=dict(request.header_items()))
        return build_opener(weights._Redirects()).open(local, timeout=timeout)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


@pytest.fixture
def hub(monkeypatch):
    server = Hub()
    server.files = {"model.bin": BODY, "config.json": b"{}"}
    monkeypatch.setattr(weights, "catalog", lambda: catalog_of())
    yield server
    server.close()


def test_download_fetches_verifies_and_renames_with_an_honest_request(tmp_path, hub):
    events = []
    out = weights.download("tiny", tmp_path, opener=hub.opener, progress=events.append)
    assert (tmp_path / "tiny" / "sub" / "model.bin").read_bytes() == BODY
    assert (tmp_path / "tiny" / "config.json").read_bytes() == b"{}"
    assert out == {"folder": "tiny", "fetched_bytes": len(BODY) + 2, "files": ["sub/model.bin", "config.json"]}
    assert not list(tmp_path.glob("tiny/**/*.part"))
    first = hub.seen[0]
    assert first["path"] == f"/org/tiny/resolve/{'b' * 40}/sub/model.bin"
    assert first["headers"]["User-Agent"] == f"neuroscifi/{__version__}"
    assert "Authorization" not in first["headers"] and "Cookie" not in first["headers"]
    assert events[-1]["done_bytes"] == events[-1]["total_bytes"] == len(BODY) + 2
    assert weights.missing("tiny", tmp_path) == []
    hub.seen.clear()
    assert weights.download("tiny", tmp_path, opener=hub.opener)["fetched_bytes"] == 0 and hub.seen == []


def test_a_partial_file_is_resumed_with_a_range_request(tmp_path, hub):
    part = tmp_path / "tiny" / "sub" / "model.bin.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(BODY[:5000])
    assert weights.still_to_fetch("tiny", tmp_path) == len(BODY) - 5000 + 2
    out = weights.download("tiny", tmp_path, opener=hub.opener)
    assert hub.seen[0]["headers"]["Range"] == "bytes=5000-"
    assert (tmp_path / "tiny" / "sub" / "model.bin").read_bytes() == BODY
    assert out["fetched_bytes"] == len(BODY) - 5000 + 2


def test_a_server_that_ignores_range_is_read_from_the_start(tmp_path, hub):
    hub.mode["model.bin"] = "no-range"
    part = tmp_path / "tiny" / "sub" / "model.bin.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(BODY[:5000])
    weights.download("tiny", tmp_path, opener=hub.opener)
    assert (tmp_path / "tiny" / "sub" / "model.bin").read_bytes() == BODY


def test_an_interrupted_download_keeps_the_partial_file_and_the_next_run_resumes(tmp_path, hub):
    hub.mode["model.bin"] = "cut"
    with pytest.raises(weights.WeightsError, match="run it again to continue"):
        weights.download("tiny", tmp_path, opener=hub.opener)
    part = tmp_path / "tiny" / "sub" / "model.bin.part"
    assert part.is_file() and 0 < part.stat().st_size < len(BODY)
    assert not (tmp_path / "tiny" / "sub" / "model.bin").exists()
    kept = part.stat().st_size
    hub.mode.clear()
    weights.download("tiny", tmp_path, opener=hub.opener)
    assert hub.seen[-2]["headers"]["Range"] == f"bytes={kept}-"
    assert (tmp_path / "tiny" / "sub" / "model.bin").read_bytes() == BODY


def test_a_hash_mismatch_deletes_the_file_and_fails(tmp_path, hub):
    hub.files["model.bin"] = bytes(reversed(BODY))          # same size, other bytes
    with pytest.raises(weights.WeightsError, match="does not match the pinned sha256"):
        weights.download("tiny", tmp_path, opener=hub.opener)
    assert not list((tmp_path / "tiny").rglob("model.bin*"))


def test_a_size_mismatch_deletes_the_file_and_fails(tmp_path, hub):
    hub.files["model.bin"] = BODY + b"more"
    with pytest.raises(weights.WeightsError, match="not the 16384 the catalog pins"):
        weights.download("tiny", tmp_path, opener=hub.opener)
    assert not list((tmp_path / "tiny").rglob("model.bin*"))


def test_a_partial_file_longer_than_the_server_has_is_deleted(tmp_path, hub):
    hub.files["model.bin"] = BODY[:100]
    part = tmp_path / "tiny" / "sub" / "model.bin.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(BODY[:5000])
    with pytest.raises(weights.WeightsError, match="catalog pins"):
        weights.download("tiny", tmp_path, opener=hub.opener)
    assert not part.exists()


def test_a_redirect_to_plain_http_is_refused(tmp_path, hub):
    hub.mode.update({"model.bin": "redirect", "target": hub.base + "/elsewhere/config.json"})
    with pytest.raises(weights.WeightsError, match="not Hugging Face over HTTPS"):
        weights.download("tiny", tmp_path, opener=hub.opener)
    assert [s["path"] for s in hub.seen] == [f"/org/tiny/resolve/{'b' * 40}/sub/model.bin"]
    assert not list((tmp_path / "tiny").rglob("model.bin*"))


def test_redirects_are_followed_only_to_hugging_face_over_https():
    assert weights._allowed("https://huggingface.co/api/resolve-cache/x")
    assert weights._allowed("https://cas-bridge.xethub.hf.co/x") and weights._allowed("https://cdn-lfs.hf.co/x")
    assert not weights._allowed("http://huggingface.co/x")
    assert not weights._allowed("https://huggingface.co.example.com/x") and not weights._allowed("https://evil.co/x")
    assert not weights._allowed("ftp://hf.co/x")


def test_missing_reads_sizes_only(tmp_path, monkeypatch):
    monkeypatch.setattr(weights, "catalog", lambda: catalog_of())
    (tmp_path / "tiny" / "sub").mkdir(parents=True)
    (tmp_path / "tiny" / "sub" / "model.bin").write_bytes(b"x" * len(BODY))     # right size, wrong bytes: not read
    (tmp_path / "tiny" / "config.json").write_bytes(b"{ }")
    assert [m["path"] for m in weights.missing("tiny", tmp_path)] == ["config.json"]


def test_urls_are_https_to_hugging_face_at_the_pinned_revision():
    assert weights.HOST == "huggingface.co"
    assert weights.url(catalog_of()["tiny"], "a b.json") == f"https://huggingface.co/org/tiny/resolve/{'b' * 40}/a%20b.json"
    assert json.loads(json.dumps(weights.catalog()))      # plain JSON
