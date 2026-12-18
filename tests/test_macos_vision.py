"""The vision model on a Mac (package mac-vision), on Linux with fakes: the provider's data and its memory minimum
(MV1), the two converted entries and their recipes (--no-mtp, --mmproj), the launcher's settings and argv for the
service "vision" (deploy/macos/model/llama_cpp_launch.py), the front's kind vision (deploy/macos/front.py: the image
limit, no other media, vLLM's structured output passed as llama-server's json_schema), the build, both conversions and
the agents (machine/darwin/vision.py), the services path without containers for `vision` (stack/native_vision.py),
setup's vision step on a Mac, the idle policy and the vision level leaving a Mac's vision model to launchd, the removal,
the tiny model and its workflow, and the Spark's own path unchanged.

What only a Mac shows: sandbox-exec and launchd running these argv, the Metal build and Apple's GPU under model.sb, the
real conversions and their files' sha256, and the speed. The macos-vision workflow runs the tiny model on GitHub's
runner (processor only)."""
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from neuroscifi import machine, stack
from neuroscifi.machine import providers as common, select
from neuroscifi.machine.darwin import model, vision
from neuroscifi.machine.darwin.providers import FromData
from neuroscifi.stack import native, native_vision, services, weights
from test_macos_model import FakeSupervision, archive, fake_run

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "deploy" / "macos" / "providers.json"
FOLDER = ROOT / "deploy" / "macos" / "model"
GIB = 1 << 30
Q8, MMPROJ, SOURCE = vision.WEIGHTS, vision.PROJECTOR, vision.SOURCE_ENTRY
TINY = json.loads((ROOT / "scripts" / "weights" / "tiny_qwen35vl.json").read_text())


def _module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


launch = _module("nsf_llama_launch_vision", FOLDER / "llama_cpp_launch.py")
front = _module("nsf_front_vision", ROOT / "deploy" / "macos" / "front.py")


def provider():
    return common.read(DATA)["vision"][0]


# ---- the provider's data, MV1 and the entries ---------------------------------------------------------------------

def test_the_vision_provider_is_llama_cpp_built_here_without_containers_and_says_what_is_not_known():
    p = provider()
    assert p.id == "llama-cpp-vision" and p.built and p.package == "mac-vision" and not p.containers
    assert p.min_memory_gb == 36 and p.memory_decision == "MV1" and p.accelerator == "metal"
    said = " ".join((p.runtime, *p.limitations, *(n.what for n in p.prerequisites)))
    assert "not the DGX Spark's 16-bit weights on vLLM" in said and "not measured against the Spark" in said
    assert "tensor identity to an independent conversion: not checked" in said and "D3" in said
    assert "Beta for Mac Studio" in said and "NSF_LLAMA_METAL=0" in said
    assert "18.8 GB" in said and "32 GB of free disk at the peak" in said and "30 to 60 minutes" in said
    assert "at most 2 images a request" in said and "not stopped while idle on a Mac" in said
    assert not re.search(r"\b(equal to|same as the Spark|as fast as|as accurate as)\b", said)
    assert all(n.pinned for n in p.prerequisites[1:]) and not any(n.admin for n in p.prerequisites)
    assert "Homebrew" not in said
    assert isinstance(FromData(DATA).runner(p, repo=ROOT, home=Path("/nonexistent")), vision.VisionServer)


@pytest.mark.parametrize("gib, ok", [(8, False), (32, False), (35, False), (36, True), (96, True)])
def test_mv1_gives_the_vision_model_only_to_a_mac_with_36_gib_or_more_and_says_why(gib, ok):
    found = FromData(DATA, memory=lambda: gib * GIB).availability("vision", label="the vision model")
    assert found.ok is ok
    if not ok:
        assert f"has {gib} GiB of memory" in found.detail and "at least 36 GiB (decision MV1)" in found.detail


def test_its_installs_are_its_own_and_the_two_files_share_one_folder():
    p = provider()
    assert {i["role"] for i in p.installs} == {"agent", "log", "venv", "convert", "cache", "sockets", "config", "pid",
                                               "key", "weights"}
    for item in p.installs:
        assert item["path"].startswith("~/") and not re.search(r"[*?\[\]{}]", item["path"]), item
    others = {i["path"] for name, found in common.read(DATA).items() if name != "vision" for q in found
              for i in q.installs}
    assert not {i["path"] for i in p.installs} & others            # nothing of the local model's is shared
    assert sorted(i["path"] for i in p.installs if i["role"] == "weights") == [
        f"~/.local/share/neuroscifi/models/{SOURCE}", "~/.local/share/neuroscifi/models/holo-3.1-9b-gguf"]
    assert {weights.catalog()[e]["folder"] for e in vision.MADE} == {"holo-3.1-9b-gguf"}
    host = services.Host(home=Path("/h"), models=Path("/m"))
    assert services.weights_dir(Q8, host) == services.weights_dir(MMPROJ, host) == Path("/m/holo-3.1-9b-gguf")


def test_both_files_are_made_here_from_the_sparks_own_weights_by_the_pinned_converter():
    catalog = weights.catalog()
    q8, proj = catalog[Q8]["converted"], catalog[MMPROJ]["converted"]
    source = json.loads((FOLDER / "source.json").read_text())
    for entry, recipe in ((Q8, q8), (MMPROJ, proj)):
        assert catalog[entry]["only"] == "macos" and catalog[entry]["service"] == "vision"
        assert catalog[entry]["files"] == [] and recipe["reference"] is None              # D3's default
        assert catalog[entry]["revision"] == catalog[SOURCE]["revision"]
        assert recipe["from"] == SOURCE and recipe["version"] == "v1.1.1"
        assert recipe["source_sha256"] == source["sha256"]
        assert recipe["environment_sha256"] == hashlib.sha256(
            (FOLDER / "convert" / "requirements.lock").read_bytes()).hexdigest()
        assert "tensor identity to an independent conversion: not checked" in recipe["reference_note"]
        with pytest.raises(weights.WeightsError):
            weights.download(entry, base=Path("/nonexistent"))
    assert (q8["outtype"], q8["args"], proj["outtype"], proj["args"]) == ("q8_0", ["--no-mtp"], "f16", ["--mmproj"])
    assert q8["kv_bytes_per_token"] == 8 * 4 * 256 * 2 * 2         # 8 full-attention layers, 4 KV heads of 256, K+V
    assert catalog[Q8]["served"] == "holo-3.1-9b-q8_0" and "served" not in catalog[MMPROJ]
    argv = weights.conversion_argv(MMPROJ, python="/v/bin/python", converter="/s/convert_hf_to_gguf.py",
                                   source=Path("/m") / SOURCE, out="/m/x.part")
    assert argv[-1] == "--mmproj" and argv[argv.index("--outtype") + 1] == "f16"
    assert weights.conversion_argv(Q8, python="p", converter="c", source=Path(SOURCE), out="o")[-1] == "--no-mtp"


def test_the_spark_never_reads_the_macs_vision_entries():
    assert weights.folders("vision") == [SOURCE]
    with machine.use(select.build("linux")):
        host = services.Host(home=Path("/nonexistent"), models=Path("/nonexistent/m"))
        assert native.runner("vision", host) is None
        from neuroscifi.resources import idle
        assert idle.contained("vision")


# ---- the launcher -----------------------------------------------------------------------------------------------------

def settings(tmp_path, **over):
    base = {"format": 1, "service": "vision", "venv": str(tmp_path / "venv"),
            "python": str(tmp_path / "venv" / "bin" / "python"),
            "server": str(tmp_path / "venv" / "server" / "llama-server"), "model": str(tmp_path / "m"),
            "file": f"{Q8}.gguf", "projector": f"mmproj-{SOURCE}-f16.gguf", "key_file": str(tmp_path / "vision_api_key"),
            "cache": str(tmp_path / "cache"), "sockets": str(tmp_path / "s"), "port": 8826,
            "served_name": "holo-3.1-9b-q8_0", "threads": 8, "ctx": 4 * 8192, "slots": 4, "max_len": 8192,
            "image_min_tokens": 64, "image_max_tokens": 4096, "max_images": 2, "metal": True,
            "cap_bytes": 20 * GIB, "front_cap_bytes": 640 << 20,
            "pid_files": {"server": str(tmp_path / "run" / "neuroscifi.vision.pid"),
                          "front": str(tmp_path / "run" / "neuroscifi.vision-front.pid")},
            "files": [{"path": f"{Q8}.gguf", "size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()},
                      {"path": f"mmproj-{SOURCE}-f16.gguf", "size": 3, "sha256": hashlib.sha256(b"def").hexdigest()}],
            "config_file": str(tmp_path / "vision-mac.json")}
    return {**base, **over}


def test_the_server_takes_its_image_part_and_the_sparks_image_sizes_on_its_own_socket(tmp_path):
    argv = launch.server_argv(settings(tmp_path))
    assert argv[:2] == ["/usr/bin/sandbox-exec", "-f"] and argv[2].endswith("deploy/macos/sandbox/model.sb")
    program = argv.index(os.path.realpath(tmp_path / "venv" / "server" / "llama-server"))
    params = dict(a.split("=", 1) for a in argv[3:program] if "=" in a)
    assert params["SOCKET"] == os.path.realpath(tmp_path / "s") + "/vision.sock"
    assert params["MODELS"] == os.path.realpath(tmp_path / "m")             # one folder holds both files
    rest = argv[program + 1:]
    value = {k: rest[rest.index(k) + 1] for k in ("-m", "--mmproj", "--host", "--alias", "-c", "-np",
                                                  "--image-min-tokens", "--image-max-tokens")}
    assert value == {"-m": str(tmp_path / "m" / f"{Q8}.gguf"), "--mmproj": str(tmp_path / "m" /
                                                                               f"mmproj-{SOURCE}-f16.gguf"),
                     "--host": params["SOCKET"], "--alias": "holo-3.1-9b-q8_0", "-c": "32768", "-np": "4",
                     "--image-min-tokens": "64", "--image-max-tokens": "4096"}
    assert {"--jinja", "--no-webui", "--no-slots", "--offline", "--no-kv-unified"} <= set(rest)
    assert not {"--port", "--api-key", "--media-path", "--media-allow-private-urls", "--tools"} & set(rest)


def test_the_local_models_settings_still_give_no_image_part(tmp_path):
    from test_macos_model import settings as model_settings
    rest = launch.server_argv(model_settings(tmp_path))
    assert "--mmproj" not in rest and "--image-max-tokens" not in rest and rest[rest.index("--host") + 1].endswith(
        "/model.sock")


def test_the_vision_settings_are_refused_unless_both_files_are_named_plainly_and_add_up(tmp_path):
    path = tmp_path / "c.json"
    good = settings(tmp_path)
    for data, word in (({**good, "service": "tts"}, "not this launcher's settings"),
                       ({k: v for k, v in good.items() if k != "projector"}, "has no 'projector'"),
                       (settings(tmp_path, files=good["files"][:1]), "no one checked line for each"),
                       (settings(tmp_path, files=good["files"][::-1]), "no one checked line for each"),
                       (settings(tmp_path, projector="../x.gguf",
                                 files=[good["files"][0], {**good["files"][1], "path": "../x.gguf"}]), "plain file"),
                       (settings(tmp_path, image_min_tokens=5000), "image_min_tokens is above"),
                       (settings(tmp_path, max_images=0), "positive whole number")):
        path.write_text(json.dumps(data))
        with pytest.raises(SystemExit, match=word):
            launch.read_config(path)
    path.write_text(json.dumps(good))
    assert launch.read_config(path)["projector"] == f"mmproj-{SOURCE}-f16.gguf"


def test_the_front_is_kind_vision_with_the_image_limit_and_the_digest_of_both_files(tmp_path):
    runtime = tmp_path / "py" / "install"
    (runtime / "bin").mkdir(parents=True)
    (runtime / "bin" / "python3.12").write_text("")
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    os.symlink(runtime / "bin" / "python3.12", tmp_path / "venv" / "bin" / "python")
    (tmp_path / "venv" / "pyvenv.cfg").write_text(f"home = {runtime / 'bin'}\n")
    config = settings(tmp_path)
    digest = launch.base.catalog_digest(config["files"])
    rest = launch.front_argv(config, digest, 7)
    assert rest[2].endswith("deploy/macos/sandbox/front.sb")
    rest = rest[rest.index(os.path.realpath(runtime / "bin" / "python3.12")) + 1:]
    assert rest[rest.index("--kind") + 1] == "vision" and rest[rest.index("--port") + 1] == "8826"
    assert rest[rest.index("--listen-fd") + 1] == "7"          # MS-26: the socket launchd bound, handed over
    assert rest[rest.index("--max-images") + 1] == "2" and rest[rest.index("--loaded-sha256") + 1] == digest
    assert rest[rest.index("--upstream") + 1] == f"unix:{os.path.realpath(tmp_path / 's')}/vision.sock"


def test_an_image_part_that_is_not_the_recorded_one_keeps_the_server_from_starting(tmp_path):
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / f"{Q8}.gguf").write_bytes(b"abc")
    (tmp_path / "m" / f"mmproj-{SOURCE}-f16.gguf").write_bytes(b"xyz")
    config = settings(tmp_path)
    assert launch.serve(config) == 0
    assert "does not match" in Path(launch.refused_file(config)).read_text()
    assert not (tmp_path / "s").exists()


def test_the_sparks_image_settings_become_llama_servers_image_token_limits():
    env = (ROOT / "deploy" / "vision" / "vision.env").read_text()
    kwargs = re.search(r"^NSF_VISION_MM_KWARGS='(.*)'$", env, re.M).group(1)
    limit = re.search(r"^NSF_VISION_MM_LIMIT='(.*)'$", env, re.M).group(1)
    assert vision.image_tokens(kwargs) == (64, 4096) and vision.image_limit(limit) == 2
    for bad in ('{"size": {}}', '{"size": {"shortest_edge": 9, "longest_edge": 1}}', "[]"):
        with pytest.raises((ValueError, AttributeError)):
            vision.image_tokens(bad)
    for bad in ('{"image": 2, "video": 1}', '{"image": 0}', '{"image": true}', '[2]'):
        with pytest.raises(ValueError):
            vision.image_limit(bad)


# ---- the front, kind vision ---------------------------------------------------------------------------------------------

class Seen(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return

    def do_POST(self):                     # noqa: N802
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.server.raw.append(body)
        self.server.seen.append(json.loads(body))
        data = b'{"choices": [{"message": {"content": "{\\"x\\": 1, \\"y\\": 2}"}}]}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _running(kind):
    runtime = ThreadingHTTPServer(("127.0.0.1", 0), Seen)
    runtime.daemon_threads, runtime.seen, runtime.raw = True, [], []
    config = front.Config(kind=kind, served_name="holo-3.1-9b-q8_0", key=b"k",
                          upstream=front.parse_upstream(f"http://127.0.0.1:{runtime.server_port}"), max_images=2)
    server = front.serve("127.0.0.1", 0, config)
    for s in (runtime, server):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    return runtime, server


@pytest.fixture
def vision_front():
    runtime, server = _running("vision")
    yield SimpleNamespace(port=server.server_port, seen=runtime.seen, raw=runtime.raw, server=server)
    for s in (server, runtime):
        s.shutdown()
        s.server_close()


@pytest.fixture
def model_front():
    runtime, server = _running("model")
    yield SimpleNamespace(port=server.server_port, seen=runtime.seen, raw=runtime.raw, server=server)
    for s in (server, runtime):
        s.shutdown()
        s.server_close()


def post(port, body):
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        conn.request("POST", "/v1/chat/completions", body=data,
                     headers={"Authorization": "Bearer k", "Content-Type": "application/json"})
        answer = conn.getresponse()
        return answer.status, answer.read()
    finally:
        conn.close()


def _png(width=4, height=3):
    import numpy as np
    from neuroscifi.artifacts.make import png_write
    return png_write.png(np.zeros((height, width, 3), np.uint8))


def _url(data, kind="png"):
    import base64
    return f"data:image/{kind};base64," + base64.b64encode(data).decode("ascii")


IMAGE = {"type": "image_url", "image_url": {"url": _url(_png())}}
SCHEMA = {"type": "object", "properties": {"x": {"type": "integer"}}, "required": ["x"]}


def test_vllms_structured_output_reaches_llama_server_as_its_json_schema(vision_front):
    body = {"model": "holo-3.1-9b-q8_0", "messages": [{"role": "user", "content": [IMAGE, {"type": "text",
                                                                                          "text": "find it"}]}],
            "chat_template_kwargs": {"enable_thinking": False}, "structured_outputs": {"json": SCHEMA}}
    status, _ = post(vision_front.port, body)
    assert status == 200
    sent = vision_front.seen[-1]
    assert sent["json_schema"] == SCHEMA and "structured_outputs" not in sent
    assert sent["messages"] == body["messages"] and sent["chat_template_kwargs"] == {"enable_thinking": False}
    assert post(vision_front.port, {**body, "structured_outputs": {"json": json.dumps(SCHEMA)}})[0] == 200
    assert vision_front.seen[-1]["json_schema"] == SCHEMA
    plain = {k: v for k, v in body.items() if k != "structured_outputs"}
    assert post(vision_front.port, plain)[0] == 200 and "json_schema" not in vision_front.seen[-1]


@pytest.mark.parametrize("change, word", [
    ({"structured_outputs": {"regex": "a+"}}, b"only structured_outputs.json"),
    ({"structured_outputs": {"json": SCHEMA}, "response_format": {"type": "json_object"}}, b"do not go together"),
    ({"structured_outputs": {"json": SCHEMA}, "json_schema": SCHEMA}, b"do not go together"),
    ({"structured_outputs": {"json": "not json"}}, b"must be a JSON schema"),
    ({"messages": [{"role": "user", "content": [IMAGE, IMAGE, IMAGE]}]}, b"at most 2 images"),
    ({"messages": [{"role": "user", "content": [IMAGE]}, {"role": "user", "content": [IMAGE, IMAGE]}]},
     b"at most 2 images"),
    ({"messages": [{"role": "user", "content": [{"type": "video_url", "video_url": {"url": "data:video/mp4;base64,A"}}]}]},
     b"no video, audio or file"),
    ({"messages": [{"role": "user", "content": [{"type": "input_audio", "input_audio": {"data": "AAAA"}}]}]},
     b"no video, audio or file"),
    ({"messages": [{"role": "user", "content": [{"image_url": {"url": "data:image/png;base64,A"}}]}]},
     b"no video, audio or file"),
    ({"messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "http://10.0.0.1/a.png"}}]}]},
     b"never by an address"),
    ({"messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "file:///etc/passwd"}}]}]},
     b"never by an address"),
])
def test_what_the_spark_refuses_is_refused_before_llama_server(vision_front, change, word):
    body = {"model": "holo-3.1-9b-q8_0", "messages": [{"role": "user", "content": [IMAGE]}], **change}
    status, answer = post(vision_front.port, body)
    assert status == 400 and word in answer and vision_front.seen == []


MANY = {"model": "holo-3.1-9b-q8_0", "messages": [{"role": "user", "content": [IMAGE] * 12 + [
    {"type": "image_url", "image_url": {"url": "http://10.0.0.1/a.png"}},
    {"type": "video_url", "video_url": {"url": "data:video/mp4;base64,AAAA"}}]}]}


@pytest.mark.parametrize("body", [
    json.dumps(MANY).encode() + b"\x00",                 # llama-server's parser stops at the NUL, Python's refuses
    json.dumps(MANY).encode() + b"\xff",                 # bytes no UTF-8 holds
    b"\xef\xbb\xbf" + json.dumps(MANY).encode(),         # a byte-order mark
    json.dumps([MANY]).encode(),                         # not an object
    b'{"messages": []}{"messages": []}',                 # two objects
    b'{"a": ' * 100_000 + b"1" + b"}" * 100_000,         # nesting deeper than Python follows
    b'{"messages": [], "x": "\\ud800"}',                 # a lone surrogate
    b'{"messages": [], "x": "\\uDBFF\\uD800\\uDC00"}',     # a high half, then a pair
    b'{"messages": [], "\\udc00": 1}',                    # a low half alone, in a key
    b'{"messages": [], "x": "\\\\ud83d\\udc00"}',         # a low half after the text of a high half
    b'{"messages": [], "x": "\xed\xa0\x80"}',            # one written as UTF-8 bytes
    b'{"messages": [], "temperature": NaN}',
    json.dumps(MANY).encode().decode().encode("utf-16"),
], ids=["nul", "bad-utf8", "bom", "array", "two", "deep", "surrogate", "surrogate-high-pair", "surrogate-key",
        "surrogate-after-text", "surrogate-bytes", "nan", "utf16"])
def test_a_body_read_otherwise_by_llama_server_never_reaches_it(vision_front, body):
    status, answer = post(vision_front.port, body)
    assert status == 400 and vision_front.raw == [], answer


def test_what_reaches_llama_server_is_the_checked_request_written_again(vision_front):
    body = (b'{"model": "holo-3.1-9b-q8_0",   "messages": [{"role": "user", "content": [{"type": "text", '
            b'"text": "caf\\u00e9"}]}], "messages": [{"role": "user", "content": "the last one '
            + "caf\u00e9 \u0101 \U0001f600".encode() + b' \\uD83D\\uDE00 \\\\ud800"}]}')
    assert post(vision_front.port, body)[0] == 200
    sent = vision_front.raw[-1]
    assert sent == json.dumps(json.loads(body)).encode("ascii")          # every character outside ASCII escaped
    assert json.loads(sent)["messages"] == [
        {"role": "user", "content": "the last one caf\u00e9 \u0101 \U0001f600 \U0001f600 \\ud800"}]


def test_a_lone_surrogate_is_found_in_whatever_the_front_writes():
    """LONE_SURROGATE (front.py) against what Python itself says, over strings made of surrogate halves, their
    escapes' text, backslashes and wide characters, as json.loads gives them (a pair of escapes is one character)."""
    import random
    pieces = ["\\", "u", "d", "8", "c", "x", "\ud83d", "\ude00", "\udc00", "\udbff", "\ud800", "\U0001f600",
              "\u0101", "\u00e9", "\\ud83d", "\\udc00", '"', "\\\\"]
    rng, lone = random.Random(0), 0
    for _ in range(20_000):
        text = "".join(rng.choice(pieces) for _ in range(rng.randint(0, 12)))
        payload = json.loads(json.dumps({text: [text]}))
        try:
            json.dumps(payload, ensure_ascii=False).encode("utf-8")
            expected = False
        except UnicodeEncodeError:
            expected = True
        lone += expected
        assert bool(front.LONE_SURROGATE.search(json.dumps(payload))) == expected, json.dumps(payload)
    assert 5_000 < lone < 15_000


@pytest.mark.parametrize("body", [b"[1]", b'{"messages": []}\x00', b'{"priority": 1}{}', b"x"])
def test_a_model_request_is_read_strictly_too(model_front, body):
    status, _ = post(model_front.port, body)
    assert status == 400 and model_front.raw == []


def test_a_model_requests_priority_is_read_whatever_its_spelling_and_never_passed_on(model_front):
    assert post(model_front.port, b'{"messages": [], "\\u0070riority": 3}')[0] == 200
    assert post(model_front.port, b'{"messages": [], "\\u0070riority": "high"}')[0] == 400
    assert model_front.seen == [{"messages": []}]


def _jpeg(width, height):
    frame = b"\xff\xc0" + (17).to_bytes(2, "big") + b"\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big") + \
        b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + frame + b"\xff\xd9"


def _png_header(width, height, first=b"IHDR"):
    return front.PNG_SIGNATURE + (13).to_bytes(4, "big") + first + width.to_bytes(4, "big") + \
        height.to_bytes(4, "big") + b"\x08\x02\x00\x00\x00" + b"\x00" * 4


def _chunk(kind, body):
    import zlib
    return len(body).to_bytes(4, "big") + kind + body + zlib.crc32(kind + body).to_bytes(4, "big")


def _png_inflating(width, height, raw_bytes, *, pieces=1):
    """A PNG whose IHDR says width x height and whose IDAT chunks inflate to `raw_bytes` bytes."""
    import zlib
    packed = zlib.compress(b"\x00" * raw_bytes, 9)
    step = -(-len(packed) // pieces)
    ihdr = width.to_bytes(4, "big") + height.to_bytes(4, "big") + b"\x08\x02\x00\x00\x00"
    return front.PNG_SIGNATURE + _chunk(b"IHDR", ihdr) + b"".join(
        _chunk(b"IDAT", packed[i:i + step]) for i in range(0, len(packed), step)) + _chunk(b"IEND", b"")


@pytest.mark.parametrize("data, kind, word", [
    (_png_header(100_000, 100_000), "png", b"at most 4194304 pixels (100000x100000"),   # a few bytes, 30 GB decoded
    (_png_header(2049, 2048), "png", b"at most 4194304 pixels"),
    (_png_header(0, 10), "png", b"at most 4194304 pixels"),
    (_png_header(10, 10, first=b"tEXt"), "png", b"a PNG here"),
    (_png_inflating(1, 1, 64 << 20), "png", b"more than its 1x1 pixels hold"),     # 64 KiB inflating to 64 MiB
    (_png_inflating(1, 1, 64 << 20, pieces=40), "png", b"more than its 1x1 pixels hold"),   # in many IDAT chunks
    (_png_inflating(100, 100, 100 * (1 + 100 * 8) + 8 * 100 + 1025), "png", b"more than its 100x100 pixels hold"),
    (_png_header(4, 4) + _chunk(b"IDAT", b"not zlib at all"), "png", b"or damaged"),
    (_jpeg(100, 100), "jpeg", b"a PNG here"),               # the gateway sends PNG only (inference/gateway.py)
    (b"GIF89a\x10\x27\x10\x27\x00\x00\x00", "gif", b"a PNG here"),
    (b"BM" + b"\x00" * 64, "bmp", b"a PNG here"),
    (b"RIFF\x00\x00\x00\x00WAVEfmt ", "png", b"a PNG here"),                       # audio, whatever it says
])
def test_an_image_is_measured_from_its_header_before_llama_server_decodes_it(vision_front, data, kind, word):
    body = {"model": "m", "messages": [{"role": "user", "content": [{"type": "image_url",
                                                                     "image_url": {"url": _url(data, kind)}}]}]}
    status, answer = post(vision_front.port, body)
    assert status == 400 and word in answer and vision_front.raw == [], answer


def test_images_within_the_gateways_limits_pass(vision_front):
    exact = 100 * (1 + 100 * 8) + 8 * 100 + 1024                    # the bound itself, at the deepest format
    for data in (_png(2048, 2048), _png(1, 1), _png_inflating(100, 100, exact), _png_inflating(7, 3, 0)):
        body = {"model": "m", "messages": [{"role": "user", "content": [{"type": "image_url",
                                                                         "image_url": {"url": _url(data)}}]}]}
        assert post(vision_front.port, body)[0] == 200
    assert len(vision_front.raw) == 4
    for bad in (_url(_png())[:-4] + "\n" + _url(_png())[-4:], _url(_png()).rstrip("=") + "A", _url(_png()) + "#"):
        body = {"model": "m", "messages": [{"role": "user", "content": [{"type": "image_url",
                                                                         "image_url": {"url": bad}}]}]}
        assert post(vision_front.port, body) == (400, b'{"error": {"message": "an image\'s base64 cannot be read", '
                                                      b'"type": "Bad Request", "code": 400}}')
    assert front.image_refusal(_url(b"\x00" * (front.MAX_IMAGE_BYTES + 1))) == \
        f"an image is at most {front.MAX_IMAGE_BYTES} bytes"


def test_the_fronts_image_limits_are_the_gateways():
    from neuroscifi.inference import gateway
    assert (front.MAX_IMAGE_PIXELS, front.MAX_IMAGE_BYTES) == (gateway.MAX_IMAGE_PIXELS, gateway.MAX_IMAGE_BYTES)
    assert front.PNG_SIGNATURE == gateway.PNG_SIGNATURE


def _after_requests(server):
    # The client can receive the last byte before relay's finally releases its reservation.
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with server.active_lock:
            if server.active == 0:
                return server.held
        time.sleep(0.005)
    pytest.fail("Mac front did not finish handling the request")


def test_what_reading_requests_costs_at_once_is_capped_and_given_back(vision_front):
    server = vision_front.server
    assert server.config.budget == 480 << 20
    assert [front.KINDS[k]["budget"] for k in ("model", "asr")] == [160 << 20, 0]
    for kind in ("model", "vision"):                  # the largest request fits alone, whatever its characters
        assert front.ASTRAL_FACTOR * front.KINDS[kind]["max_request"] <= front.KINDS[kind]["budget"]
    body = json.dumps({"model": "m", "messages": [{"role": "user", "content": [IMAGE]}]}).encode()
    occupied = (480 << 20) - front.PARSE_FACTOR * len(body)
    with server.held_lock:
        server.held = occupied + 1     # two large requests are being answered
    status, answer = post(vision_front.port, body)
    assert status == 503 and b"holding other large requests" in answer and vision_front.raw == []
    assert _after_requests(server) == occupied + 1
    with server.held_lock:
        server.held = occupied        # room for the bytes, not for parsing them
    status, answer = post(vision_front.port, body)
    assert status == 503 and vision_front.raw == []
    assert _after_requests(server) == occupied
    with server.held_lock:
        server.held = 0
    assert post(vision_front.port, body)[0] == 200 and post(vision_front.port, b"[1]")[0] == 400
    assert _after_requests(server) == 0                                       # each request gave back what it held


def test_a_model_request_of_millions_of_tiny_objects_is_refused_before_it_is_parsed(model_front):
    """8 MiB of [] costs Python about 24 times its size to parse: charged per structural character, it would go
    over the model front's whole budget even alone, and is answered 413 without being parsed."""
    body = b"[" + b",".join([b"[]"] * ((8 << 20) // 3 - 1)) + b"]"
    assert len(body) <= 8 << 20
    status, answer = post(model_front.port, body)
    assert status == 413 and b"more to read than it ever holds" in answer and model_front.raw == []
    assert _after_requests(model_front.server) == 0


def _handler(kind):
    config = front.Config(kind=kind, served_name="m", key=b"k", upstream=front.Upstream(host="127.0.0.1", port=1))
    handler = object.__new__(front.Handler)
    handler.server, refused = SimpleNamespace(config=config, held=0, held_lock=threading.Lock()), []
    handler.error = lambda *a: refused.append(a)
    return handler, refused


def _peak(run, data):
    import tracemalloc
    tracemalloc.start()
    try:
        out = run(bytes(memoryview(data)))                # a copy, so that the body itself is counted
        return out, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("first", ["", "\U0001f600"], ids=["ascii", "astral"])
def test_one_vision_request_costs_the_front_at_most_what_it_is_charged(first):
    """The figures behind PARSE_FACTOR and ASTRAL_FACTOR (front.py): a vision request of two screenshots and a long
    text, its peak measured with tracemalloc, its body included, while the front checks it (each PNG decoded,
    measured, its pixel data inflated) and writes it again."""
    import numpy as np
    from neuroscifi.artifacts.make import png_write
    picture = png_write.png(np.random.default_rng(1).integers(0, 256, (1024, 1024, 3), dtype=np.uint8))
    url = _url(picture)
    filler = first + "x" * ((12 << 20) - 2 * len(url))
    data = json.dumps({"model": "m", "structured_outputs": {"json": {"type": "object"}}, "messages": [
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}}] * 2 +
         [{"type": "text", "text": filler}]}]}, ensure_ascii=False).encode()
    del picture, url, filler
    handler, refused = _handler("vision")
    out, peak = _peak(lambda d: front.Handler.vision(handler, d), data)
    assert front.parse_factor(data) == (front.ASTRAL_FACTOR if first else front.PARSE_FACTOR)
    assert refused == [] and out and peak <= front.parse_factor(data) * len(data), peak / len(data)


@pytest.mark.parametrize("make", [
    lambda n: b"[" + b",".join([b"[]"] * n) + b"]",
    lambda n: b"[" + b",".join([b"{}"] * n) + b"]",
    lambda n: b"[" + b",".join([b'{"a":1}'] * n) + b"]",
    lambda n: b'{"messages":[],' + b",".join(b'"k%d":0' % i for i in range(n)) + b"}",
    lambda n: b"[" + b",".join([b"1.5"] * n) + b"]",
    lambda n: b'{"messages":[],"x":[' + b",".join(b"%d" % (10 ** 30 + i) for i in range(n)) + b"]}",
], ids=["lists", "dicts", "small-dicts", "keys", "floats", "big-ints"])
def test_what_a_body_is_charged_covers_what_parsing_it_costs(make):
    """The figures behind PARSE_FACTOR and TOKEN_BYTES: bodies of nothing but tiny objects cost Python up to 27
    times their size, all within what the front charges for them."""
    data = make(100_000)
    handler, refused = _handler("model")
    tokens = data.count(b",") + data.count(b":") + data.count(b"[") + data.count(b"{") + 1
    _, peak = _peak(lambda d: front.Handler.written(handler, front.Handler.checked(handler, d) or [[]]), data)
    assert peak <= front.parse_factor(data) * len(data) + front.TOKEN_BYTES * tokens, (peak, len(data), tokens)


E, A, L = "\U0001f600".encode(), "\u0101".encode(), "\u00e9".encode()


@pytest.mark.parametrize("first, unit, factor", [
    (b"", b"a", "PARSE_FACTOR"),
    (b"", b"\\u00e9", "PARSE_FACTOR"),                 # Latin-1 escaped: 1 byte a character, written as it came
    (b"", L, "WIDE_FACTOR"),                            # Latin-1 raw: written again 3 times longer, escaped
    (b"", A, "WIDE_FACTOR"),
    (b"", "\u20ac".encode(), "WIDE_FACTOR"),
    (b"", b"\\u0101", "WIDE_FACTOR"),
    (b"\\u01AB", b"a", "WIDE_FACTOR"),                  # one escape above U+00FF widens the whole string
    (b"\\u0101", L, "WIDE_FACTOR"),
    (A, b"a", "WIDE_FACTOR"),
    (b"\\udc00", b"a", "WIDE_FACTOR"),                  # a low half alone (refused when written again)
    (b"", E, "ASTRAL_FACTOR"),
    (b"", b"\\ud83d\\ude00", "ASTRAL_FACTOR"),
    (E, b"a", "ASTRAL_FACTOR"),                         # one character above U+FFFF: 4 bytes a character
    (b"\\uD83D\\uDE00", b"a", "ASTRAL_FACTOR"),
    (E, L, "ASTRAL_FACTOR"),                            # the widest: 9.75 times the body
    (E, A, "ASTRAL_FACTOR"),
    (b"\\ud83d\\ude00", L, "ASTRAL_FACTOR"),
], ids=["ascii", "latin1-escaped", "latin1", "bmp", "bmp-3-bytes", "bmp-escaped", "one-bmp-escaped",
        "one-bmp-escaped-latin1", "one-bmp", "low-half", "astral", "astral-escaped", "one-astral",
        "one-astral-escaped", "one-astral-latin1", "one-astral-bmp", "one-astral-escaped-latin1"])
def test_what_a_body_is_charged_covers_the_widest_character_it_makes_python_hold(first, unit, factor):
    """The figures behind WIDE_FACTOR and ASTRAL_FACTOR: one character above U+00FF makes Python hold every string
    with it in 2 bytes a character, one above U+FFFF in 4, and a raw character outside ASCII is written again as its
    6-byte escape; the front charges each body by the widest it can make, its peak (tracemalloc, the body included)
    within it."""
    data = b'{"messages":[{"role":"user","content":"' + first + unit * ((2 << 20) // len(unit)) + b'"}]}'
    assert front.parse_factor(data) == getattr(front, factor)
    handler, refused = _handler("model")
    tokens = data.count(b",") + data.count(b":") + data.count(b"[") + data.count(b"{") + 1
    out, peak = _peak(lambda d: front.Handler.priority(handler, d), data)
    assert (out is None) == (first == b"\\udc00")
    assert peak <= front.parse_factor(data) * len(data) + front.TOKEN_BYTES * tokens, peak / len(data)


def test_the_vision_kind_relays_chat_only_and_takes_two_screenshots_in_base64():
    kind = front.KINDS["vision"]
    assert kind["routes"] == ("/v1/chat/completions",) and kind["priority"] is False
    from neuroscifi.inference import gateway
    assert kind["max_request"] >= 2 * (gateway.MAX_IMAGE_BYTES * 4 // 3) + (1 << 20)
    assert kind["max_reply"] >= gateway.MAX_RESPONSE
    with pytest.raises(SystemExit, match="--max-images"):
        front.Config(kind="vision", served_name="m", key=b"k", upstream=front.Upstream(host="127.0.0.1", port=1),
                     max_images=0)


# ---- the build, both conversions and the agents --------------------------------------------------------------------------

def runner(tmp_path, *, metal=True):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return vision.VisionServer(provider(), repo=ROOT, supervision=FakeSupervision(home), health=lambda port: True,
                               fetch=archive(tmp_path), metal=metal), home


def test_the_vision_server_is_built_in_its_own_environment_from_the_local_models_source(tmp_path):
    srv, home = runner(tmp_path)
    calls = []
    assert srv.install_runtime(home, run=fake_run(calls), which=lambda n: "/opt/uv") is None
    assert srv.program(home).is_relative_to(home / ".local" / "share" / "neuroscifi" / "venvs" / "vision")
    assert srv.marker(home).name == ".neuroscifi-vision" and srv.runtime_missing(home) == 0
    assert srv.source() == json.loads((FOLDER / "source.json").read_text()) and srv.lock() == FOLDER / "requirements.lock"
    local = model.LlamaServer(common.read(DATA)["model"][0], repo=ROOT, supervision=FakeSupervision(home))
    assert local.runtime_missing(home) == model.RUNTIME_DOWNLOAD          # the local model's build is its own


def _source(tmp_path):
    folder = tmp_path / "models" / SOURCE
    folder.mkdir(parents=True)
    for item in weights.catalog()[SOURCE]["files"]:
        (folder / item["path"]).write_text("weights")
    return folder


def test_both_conversions_run_offline_record_the_first_files_then_delete_the_download(tmp_path, monkeypatch):
    srv, home = runner(tmp_path)
    monkeypatch.setenv("HOME", str(home))
    source_folder = _source(tmp_path)
    target = tmp_path / "models" / "holo-3.1-9b-gguf"
    calls = []
    done = srv.convert(home, source_folder, target, run=fake_run(calls), which=lambda n: "/opt/uv", weights=weights,
                       root=tmp_path / "models")
    assert done["ok"] and sorted(done["first"]) == sorted(vision.MADE), done
    made = [c for c in calls if "--outfile" in c]
    assert len(made) == 2 and made[0][-1] == "--no-mtp" and made[1][-1] == "--mmproj"
    for argv in made:
        assert argv[:2] == ["/usr/bin/env", "-i"] and "HF_HUB_OFFLINE=1" in argv
        assert argv[argv.index("--outfile") + 1].startswith(str(target))
    assert sorted(p.name for p in target.iterdir()) == [f"{Q8}.gguf", f"mmproj-{SOURCE}-f16.gguf"]
    assert not source_folder.exists() and not srv.convert_env(home).exists()
    for entry in vision.MADE:
        assert weights.recorded(entry)["sha256"] == hashlib.sha256(b"gguf").hexdigest()
        assert weights.missing(entry, base=target) == []
    # both made: a second call converts nothing
    again = srv.convert(home, _source(tmp_path), target, run=fake_run([]), which=lambda n: "/opt/uv", weights=weights)
    assert again["ok"] and again["first"] == [] and "meanwhile" in again["detail"]


def test_a_second_file_that_differs_from_its_record_keeps_neither_and_records_nothing_new(tmp_path, monkeypatch):
    srv, home = runner(tmp_path)
    monkeypatch.setenv("HOME", str(home))
    weights.record(MMPROJ, {"size": 4, "sha256": hashlib.sha256(b"else").hexdigest()})
    source_folder = _source(tmp_path)
    target = tmp_path / "models" / "holo-3.1-9b-gguf"
    done = srv.convert(home, source_folder, target, run=fake_run([]), which=lambda n: "/opt/uv", weights=weights)
    assert not done["ok"] and "first conversion made" in done["detail"]
    assert list(target.iterdir()) == [] and source_folder.exists()
    assert weights.recorded(Q8) is None                     # the language file passed, and is not recorded alone


def test_a_failing_conversion_of_the_image_part_names_its_file_and_keeps_the_download(tmp_path, monkeypatch):
    srv, home = runner(tmp_path)
    monkeypatch.setenv("HOME", str(home))
    source_folder = _source(tmp_path)
    target = tmp_path / "models" / "holo-3.1-9b-gguf"
    done = srv.convert(home, source_folder, target, run=fake_run([], fail="--mmproj"), which=lambda n: "/opt/uv",
                       weights=weights)
    assert not done["ok"] and f"mmproj-{SOURCE}-f16.gguf" in done["detail"] and "boom" in done["detail"]
    assert list(target.iterdir()) == [] and source_folder.exists() and weights.recorded(Q8) is None


def test_configure_writes_the_settings_the_key_and_two_agents_of_its_own(tmp_path):
    srv, home = runner(tmp_path)
    found = settings(tmp_path)
    where = {k: found[k] for k in ("model", "file", "projector", "port", "served_name", "files", "ctx", "slots",
                                   "max_len", "image_min_tokens", "image_max_tokens", "max_images")}
    where["key_file"] = tmp_path / "cfg" / "vision_api_key"
    srv.configure(home, where)
    config = json.loads(srv.place("config", home).read_text())
    assert config["service"] == "vision" and config["cap_bytes"] == int(vision.CAP_GIB * GIB)
    assert config["server"].endswith("venvs/vision/server/llama-server") and config["sockets"].endswith("neuroscifi/v")
    assert [c[1] for c in srv.supervision.calls if c[0] == "install"] == ["vision", "vision-front"]
    assert [c[3] for c in srv.supervision.calls if c[0] == "install"] == [None, {"listen": 8826}]     # MS-26
    import plistlib
    agent = plistlib.loads((home / "Library" / "LaunchAgents" / "neuroscifi.vision-front.plist").read_bytes())
    assert agent["Sockets"] == {"listen": {"SockNodeName": "127.0.0.1", "SockServiceName": "8826",
                                           "SockType": "stream", "SockFamily": "IPv4", "SockPassive": True}}
    assert "Sockets" not in plistlib.loads((home / "Library" / "LaunchAgents" / "neuroscifi.vision.plist")
                                           .read_bytes())
    assert srv.supervision.calls[0][2][-4:] == [str(FOLDER / "llama_cpp_launch.py"), "server", "--config",
                                                str(srv.place("config", home))]
    assert (home / "Library" / "LaunchAgents" / "neuroscifi.vision-front.plist").is_file()
    assert oct((tmp_path / "cfg" / "vision_api_key").stat().st_mode & 0o777) == "0o600"
    path = tmp_path / "check.json"
    path.write_text(json.dumps(config))
    assert launch.read_config(path)["max_images"] == 2


# ---- the services path without containers -----------------------------------------------------------------------------

@pytest.fixture
def mac_host(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    real = select.build("darwin")
    fake = machine.Machine(kernel="darwin", adapters="darwin", facts=real.facts, isolation=real.isolation,
                           supervision=real.supervision, providers=FromData(DATA, memory=lambda: 64 * GIB),
                           seams=real.seams)
    calls = []

    def run(argv, timeout):
        calls.append(list(argv))
        if argv[0] == "xcode-select":
            return subprocess.CompletedProcess(argv, 0, "/Library/Developer/CommandLineTools\n", "")
        return subprocess.CompletedProcess(argv, 113 if argv[:2] == ["launchctl", "print"] else 0, "", "")
    host = services.Host(home=home, models=tmp_path / "models", runner=run, disk=lambda path: 500 * 10 ** 9,
                         which=lambda n: None)
    host.calls = calls
    with machine.use(fake):
        yield host


def test_on_a_mac_the_vision_model_says_the_download_the_peak_disk_and_the_time_before_anything(mac_host):
    now = stack.status("vision", mac_host)
    assert now["state"] == "not_installed" and now["provider"] == "llama-cpp-vision"
    assert now["missing"]["weights"] == list(vision.MADE) and now["missing"]["images"] == [native_vision.RUNTIME]
    total = weights.total_bytes(SOURCE)
    assert now["missing"]["download_bytes"] == total + model.CONVERT_DOWNLOAD
    assert "19.0 GB from the internet" in now["detail"] and "at the peak" in now["detail"]
    assert "30 to 60 minutes" in now["detail"] and "two files of about 10.4 GB" in now["detail"]
    refused = stack.ensure("vision", mac_host)
    assert refused["status"] == "needs attention" and "needs your yes" in refused["detail"]
    assert stack.preflight("vision", mac_host)["ok"]
    size = native_vision.sizes(mac_host)
    assert size["file"] and size["download"] == total + model.CONVERT_DOWNLOAD + model.RUNTIME_DOWNLOAD
    assert 30e9 < size["peak"] < 33e9                       # the providers' "about 32 GB of free disk at the peak"


def test_a_mac_without_the_peak_disk_is_told_before_anything_is_fetched(mac_host):
    mac_host.disk = lambda path: 25 * 10 ** 9
    got = stack.preflight("vision", mac_host)
    assert not got["ok"] and got["code"] == "low_disk" and "at the peak" in got["detail"]
    done = stack.fetch("vision", mac_host)
    assert done["status"] == "needs attention" and not any("pip" in a for a in mac_host.calls)


def test_the_sparks_settings_give_four_requests_of_8192_tokens_on_its_port_with_its_key(mac_host):
    found = native_vision.where(mac_host)
    folder = mac_host._home() / ".config" / "neuroscifi" / "inference"
    assert (found["slots"], found["ctx"], found["max_len"], found["port"]) == (4, 32768, 8192, 8826)
    assert (found["image_min_tokens"], found["image_max_tokens"], found["max_images"]) == (64, 4096, 2)
    assert found["key_file"] == f"{folder}/vision_api_key" and found["served_name"] == "holo-3.1-9b-q8_0"
    assert found["metal"] is True and found["error"] is None
    folder.mkdir(parents=True)
    (folder / "vision.env").write_text("NSF_LLAMA_METAL=0\n")
    assert native_vision.where(mac_host)["metal"] is False
    (folder / "vision.env").write_text("NSF_VISION_BIND=0.0.0.0\n")
    now = stack.status("vision", mac_host)
    assert now["state"] == "cannot_run" and "127.0.0.1 only" in now["detail"]
    (folder / "vision.env").write_text("NSF_VISION_MM_LIMIT='{\"image\": 2, \"video\": 1}'\n")
    assert stack.status("vision", mac_host)["state"] == "cannot_run"


def test_installed_and_stopped_it_says_nothing_starts_it_on_demand_here(mac_host, monkeypatch):
    monkeypatch.setattr(native_vision, "_missing", lambda host: {"file": False, "download": 0, "peak": 0, "made": 0})
    monkeypatch.setattr(vision.VisionServer, "runtime_missing", lambda self, home: 0)
    monkeypatch.setattr(vision.VisionServer, "installed", lambda self, home: True)
    monkeypatch.setattr(vision.VisionServer, "read_config", lambda self, home: {"service": "vision"})
    monkeypatch.setattr(vision.VisionServer, "state", lambda self, home, where: {
        "server": "stopped", "front": "stopped", "answers": False, "started": None, "refused": None})
    now = stack.status("vision", mac_host)
    assert now["state"] == "stopped" and now["fix"] == "nsf services start vision"
    assert "does not start on its own" in now["detail"]


def test_the_checks_once_it_answers_hold_it_back_unless_all_four_pass(mac_host, monkeypatch):
    monkeypatch.setattr(native_vision, "status", lambda *a, **k: {"state": "ready", "detail": "the vision model "
                                                                  "runs and answers, on Apple's GPU"})
    monkeypatch.setattr(native_vision, "rows", lambda *a, **k: {r: {"status": "pass", "detail": ""}
                                                                for r in native_vision.ROWS})
    runner = native.runner("vision", mac_host)
    assert native_vision.ensure("vision", mac_host, runner)["status"] == "already done"
    states = iter(["stopped", "ready", "ready", "ready"])
    monkeypatch.setattr(native_vision, "status", lambda *a, **k: {"state": next(states), "detail": "the vision "
                                                                  "model runs and answers, on Apple's GPU",
                                                                  "fix": None, "memory_bytes": 1})
    monkeypatch.setattr(vision.VisionServer, "configure", lambda self, home, where, run=None: {})
    monkeypatch.setattr(vision.VisionServer, "start", lambda self, run: {"ok": True, "detail": "started"})
    done = native_vision.ensure("vision", mac_host, runner)
    assert done["status"] == "done" and "its checks pass (VM1, VM2, VM3, VM4)" in done["detail"]
    states = iter(["stopped", "ready", "ready", "ready"])
    monkeypatch.setattr(native_vision, "rows", lambda *a, **k: {
        **{r: {"status": "pass", "detail": ""} for r in native_vision.ROWS}, "VM2": {"status": "fail", "detail": ""}})
    held = native_vision.ensure("vision", mac_host, runner)
    assert held["status"] == "needs attention" and "VM2 fail" in held["detail"]


def test_the_rows_say_cannot_check_without_a_key_and_never_pass(tmp_path):
    got = native_vision.rows(1, tmp_path / "none", "m", [])
    assert set(got) == set(native_vision.ROWS) and {v["status"] for v in got.values()} == {"cannot_check"}


# ---- the idle policy, the vision level and nsf start --------------------------------------------------------------------

def test_on_a_mac_the_idle_policy_leaves_the_vision_model_to_launchd(mac_host, tmp_path):
    from neuroscifi.resources import idle
    assert not idle.contained("vision") and idle.contained("vllm")
    policy = idle.Idle(tmp_path / "db.sqlite", runner=lambda argv, timeout: pytest.fail(f"ran {argv}"))
    assert not policy.policy_on("vision") and not policy.wanted("vision")
    with idle.using(str(tmp_path / "db.sqlite"), "vision", purpose="look", idle=policy) as reload:
        assert reload is None
    from neuroscifi import start_cli
    line = start_cli.on_demand_line("vision", "the vision model")
    assert "launchd agents" in line and "nsf services status vision" in line


def test_the_vision_level_says_a_stopped_mac_vision_model_is_started_by_its_owner(mac_host, monkeypatch):
    from neuroscifi.nervous.levels import vision as level
    gw = SimpleNamespace(cfg=SimpleNamespace(configured=True), guard=lambda: "loopback",
                         health=lambda: {"state": "down", "reason": "refused"}, db_path=None)
    found = level.VisionLevel({"capture": lambda: None})
    monkeypatch.setattr(found, "gateway", lambda: gw)
    monkeypatch.setattr(found, "_source_reason", lambda env: None)
    assert found.available(SimpleNamespace(kind="desktop")) == level.STOPPED_HERE


# ---- setup's vision step on a Mac -----------------------------------------------------------------------------------------

def _db():
    import sqlite3
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
    db.execute("CREATE TABLE counters(name TEXT PRIMARY KEY, value INTEGER)")
    return db


def _ctx(host, tmp_path, *, consent=False):
    return {"host": host, "consent": consent, "left_out": [], "included": [], "db_path": tmp_path / "db.sqlite"}


def test_setup_says_the_download_the_peak_disk_and_the_time_and_asks_first(mac_host, tmp_path):
    from neuroscifi import setup_cli
    db = _db()
    look = setup_cli._vision_look(None, _ctx(mac_host, tmp_path), db)
    assert look["status"] == "needs attention" and look["reason"] == "no_consent"
    assert "(beta)" in look["detail"] and "of free disk at the peak" in look["detail"]
    assert "30 to 60 minutes" in look["detail"] and "H Company's own weights" in look["detail"]
    plan = setup_cli._vision_look(None, _ctx(mac_host, tmp_path), db, first=True)
    assert plan["act"] == "fetch" and "will download about 19 GB" in plan["todo"]
    assert not any(c[:1] == ["docker"] for c in mac_host.calls)              # no Docker is looked for on a Mac
    mac_host.disk = lambda path: 25 * 10 ** 9
    low = setup_cli._vision_look(None, _ctx(mac_host, tmp_path, consent=True), db)
    assert low["status"] == "needs attention" and low["reason"] == "low_disk"


def _installed(monkeypatch, state):
    monkeypatch.setattr(native_vision, "status", lambda *a, **k: {"state": state, "detail": "d", "fix": None})


def test_setup_configures_the_macs_own_vision_model_and_keeps_settings_the_owner_made(mac_host, tmp_path, monkeypatch):
    from neuroscifi import setup_cli
    from neuroscifi.inference import config as iconfig
    db = _db()
    _installed(monkeypatch, "stopped")
    look = setup_cli._vision_look(None, _ctx(mac_host, tmp_path), db)
    assert look["act"] == "start" and look["now"] == "installed, stopped"
    _installed(monkeypatch, "ready")
    look = setup_cli._vision_look(None, _ctx(mac_host, tmp_path), db)
    folder = mac_host._home() / ".config" / "neuroscifi" / "inference"
    assert look["act"] == "configure" and look["target"] == {"base_url": "http://127.0.0.1:8826/v1",
                                                             "model": "holo-3.1-9b-q8_0",
                                                             "key_file": str(folder / "vision_api_key")}
    iconfig.set_config(db, {"base_url": "http://127.0.0.1:9999/v1", "model": "mine"}, 1.0, provider="vision")
    look = setup_cli._vision_look(None, _ctx(mac_host, tmp_path), db)
    assert look["status"] == "already done" and look["kept"] and "settings you made" in look["detail"]


def test_the_step_on_a_mac_starts_it_checks_it_and_writes_its_settings(mac_host, tmp_path, monkeypatch):
    from neuroscifi import setup_cli
    from neuroscifi.inference import config as iconfig
    db = _db()
    states = iter(["stopped", "ready", "ready"])
    monkeypatch.setattr(native_vision, "status", lambda *a, **k: {"state": next(states), "detail": "d", "fix": None})
    ensured = []
    monkeypatch.setattr(services, "ensure", lambda name, host, **kw: ensured.append((name, kw)) or {
        "service": name, "status": "done", "detail": "ready", "fix": None, "state": "ready"})
    folder = mac_host._home() / ".config" / "neuroscifi" / "inference"
    folder.mkdir(parents=True, mode=0o700)
    (folder / "vision_api_key").write_text("nsfv-k\n")
    os.chmod(folder / "vision_api_key", 0o600)
    report = {"steps": []}
    ctx = {**_ctx(mac_host, tmp_path), "vision": "full", "why": {},
           "progress": SimpleNamespace(begin=lambda name: None, end=lambda result: None)}
    setup_cli._vision(report, SimpleNamespace(dry_run=False), db, ctx)
    step = report["steps"][-1]
    assert step["status"] == "done" and "started and checked" in step["detail"] and "beta" in step["detail"], step
    assert ensured == [("vision", {"consent": True, "progress": ctx["progress"]})]
    cfg = iconfig.get_config(db, "vision")
    assert cfg.base_url == "http://127.0.0.1:8826/v1" and cfg.model == "holo-3.1-9b-q8_0"
    assert cfg.key_file == str(folder / "vision_api_key")
    assert json.loads(setup_cli._vision_note(db) and json.dumps(setup_cli._vision_note(db)))["model"] == \
        "holo-3.1-9b-q8_0"


# ---- removal, the tiny model, the workflow -------------------------------------------------------------------------------

def test_the_removal_takes_its_agents_build_conversion_environment_and_sockets_at_the_default_level():
    from neuroscifi import uninstall_cli
    derived = {e["path"]: e["level"] for e in uninstall_cli.install_entries()}
    for path in (".local/share/neuroscifi/venvs/vision", ".local/share/neuroscifi/venvs/vision-convert",
                 "Library/LaunchAgents/neuroscifi.vision.plist", "Library/LaunchAgents/neuroscifi.vision-front.plist",
                 "Library/Caches/neuroscifi/v", "Library/Logs/neuroscifi/vision-front.log.1"):
        assert derived["{home}/" + path] == uninstall_cli.APP, path
    text = (ROOT / "scripts" / "install" / "install.sh").read_text()
    allowed = text[text.index("rm_safe() {"):]
    for label in ("neuroscifi.vision.plist", "neuroscifi.vision-front.plist"):
        assert f'"$HOME_REAL/Library/LaunchAgents/{label}"' in allowed.split("done", 1)[0]


def test_the_tiny_model_has_holos_tensor_names_and_its_pins_are_filled():
    tiny = _module("nsf_make_tiny_qwen35vl", ROOT / "scripts" / "weights" / "make_tiny_qwen35vl.py")
    names = {re.sub(r"\.\d+\.", ".N.", n) for n, _ in tiny.tensors(TINY["config"])}
    # Holo-3.1-9B's own checkpoint, its names with the layer number taken out (model.safetensors.index.json)
    holo = {"lm_head.weight", "model.language_model.embed_tokens.weight", "model.language_model.norm.weight",
            "model.visual.patch_embed.proj.weight", "model.visual.patch_embed.proj.bias",
            "model.visual.pos_embed.weight", "model.visual.merger.norm.weight", "model.visual.merger.norm.bias",
            "model.visual.merger.linear_fc1.weight", "model.visual.merger.linear_fc1.bias",
            "model.visual.merger.linear_fc2.weight", "model.visual.merger.linear_fc2.bias",
            *(f"model.language_model.layers.N.{n}" for n in (
                "input_layernorm.weight", "post_attention_layernorm.weight", "mlp.gate_proj.weight",
                "mlp.up_proj.weight", "mlp.down_proj.weight", "linear_attn.A_log", "linear_attn.dt_bias",
                "linear_attn.conv1d.weight", "linear_attn.in_proj_qkv.weight", "linear_attn.in_proj_z.weight",
                "linear_attn.in_proj_a.weight", "linear_attn.in_proj_b.weight", "linear_attn.norm.weight",
                "linear_attn.out_proj.weight", "self_attn.q_proj.weight", "self_attn.k_proj.weight",
                "self_attn.v_proj.weight", "self_attn.o_proj.weight", "self_attn.q_norm.weight",
                "self_attn.k_norm.weight")),
            *(f"model.visual.blocks.N.{n}" for n in (
                "norm1.weight", "norm1.bias", "norm2.weight", "norm2.bias", "attn.qkv.weight", "attn.qkv.bias",
                "attn.proj.weight", "attn.proj.bias", "mlp.linear_fc1.weight", "mlp.linear_fc1.bias",
                "mlp.linear_fc2.weight", "mlp.linear_fc2.bias"))}
    assert names == holo
    config = tiny.config(TINY["config"])
    assert config["architectures"] == ["Qwen3_5ForConditionalGeneration"]
    assert config["text_config"]["layer_types"] == ["linear_attention"] * 3 + ["full_attention"]
    assert sum(TINY["config"]["text"]["mrope_section"]) * 2 == TINY["config"]["text"]["head_dim"] // 4
    assert re.fullmatch(r"[0-9a-f]{64}", TINY["safetensors_sha256"])
    for entry in vision.MADE:
        line = TINY["files"][entry]
        assert line["path"] == weights.converted(entry)["file"] and line["size"] > 0
        assert re.fullmatch(r"[0-9a-f]{64}", line["sha256"])
    lines = {f["path"]: f for f in weights.catalog()[SOURCE]["files"]}
    assert set(tiny.TOKENIZER_FILES) <= set(lines)                      # every one checked against the catalog


def test_the_vision_workflow_runs_actions_by_commit_and_the_installers_uv():
    text = (ROOT / ".github" / "workflows" / "macos-vision.yml").read_text()
    uses = re.findall(r"^\s*- uses: (\S+)(.*)$", text, re.M)
    assert uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref) and re.fullmatch(r" # v\d+\.\d+\.\d+", note)
                        for ref, note in uses), uses
    pin = re.search(r"^UV_PIN=(\S+)$", (ROOT / "scripts" / "install" / "install.sh").read_text(), re.M).group(1)
    assert f'version: "{pin}"' in text and "branches: [mac-vision]" in text and "persist-credentials: false" in text
    assert "${{" not in re.sub(r"^\s*(group|SETUP_PYTHON): .*$", "", text, flags=re.M).replace(
        "env:\n          SETUP_PYTHON", "")
    for step in ("build --metal 1", "build --metal 0", "converter", "tiny --work", "serve --work", "probe --work"):
        assert f"scripts/macos_vision_tiny.py {step}" in text


def test_the_tiny_driver_records_cannot_start_rather_than_passed(tmp_path, monkeypatch):
    driver = _module("nsf_vision_tiny", ROOT / "scripts" / "macos_vision_tiny.py")
    monkeypatch.setattr(driver, "_health", lambda timeout: False)
    a = SimpleNamespace(evidence=tmp_path, work=tmp_path)
    assert driver.probe(a) == 3
    assert json.loads((tmp_path / "probe.json").read_text())["verdict"] == "cannot start on the runner"


def test_asked_as_an_on_demand_service_a_mac_answers_with_its_own_check_and_never_asks_docker(mac_host):
    mac_host.docker = lambda: pytest.fail("Docker is not asked on a Mac")
    got = services.on_demand_preflight("vision", mac_host)
    assert got["ok"] and got == services.preflight("vision", mac_host)


def test_the_rows_ask_what_the_vision_level_asks_without_importing_it():
    from neuroscifi.nervous.levels import vision as level
    assert native_vision.SCHEMA == level.HOLO_SCHEMA
    assert native_vision.PROMPT == level.grounding_prompt("the dark button")
    source = (ROOT / "src" / "neuroscifi" / "stack" / "native_vision.py").read_text()
    assert not re.search(r"^\s*(from|import)\s+\S*nervous", source, re.M)
    png = native_vision._screenshot()
    assert level.png_size(png) == (1280, 800) and level.decode_png(png).shape == (800, 1280, 3)


def test_an_error_in_the_conversion_is_a_sentence_not_a_traceback(mac_host, monkeypatch):
    monkeypatch.setattr(weights, "missing", lambda entry, **k: [] if entry == SOURCE else ["x"])
    monkeypatch.setattr(weights, "verify", lambda *a, **k: {"bad": []})
    for error in (ValueError("a path is not under the models root"), weights.WeightsError("the record's folder is "
                                                                                         "open to others")):
        def convert(self, *a, _error=error, **k):
            raise _error
        done = native_vision._make_files("vision", mac_host, type("N", (), {"convert": convert})(), None)
        assert done["status"] == "needs attention"
        assert done["detail"] == f"the vision model's files could not be made: {error}"


def test_on_a_handed_socket_the_vision_front_still_checks_every_request():
    """MS-26: the front binds nothing on a Mac; it serves the socket launchd bound (adopt) and relay() still holds the
    vision rules."""
    import socket
    runtime = ThreadingHTTPServer(("127.0.0.1", 0), Seen)
    runtime.daemon_threads, runtime.seen, runtime.raw = True, [], []
    handed = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    handed.bind(("127.0.0.1", 0))
    handed.listen(16)
    port = handed.getsockname()[1]
    sock = front.adopt(os.dup(handed.fileno()), port)
    handed.close()
    config = front.Config(kind="vision", served_name="m", key=b"k", max_images=2,
                          upstream=front.parse_upstream(f"http://127.0.0.1:{runtime.server_port}"))
    server = front.serve("127.0.0.1", 0, config, sock)
    for s in (runtime, server):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        assert server.server_port == port
        ok = {"model": "m", "messages": [{"role": "user", "content": [IMAGE, {"type": "text", "text": "x"}]}]}
        assert post(port, ok)[0] == 200
        assert post(port, {**ok, "messages": [{"role": "user", "content": [IMAGE] * 3}]})[0] == 400
        assert post(port, json.dumps(MANY).encode() + b"\x00")[0] == 400
        assert len(runtime.raw) == 1
    finally:
        for s in (server, runtime):
            s.shutdown()
            s.server_close()
