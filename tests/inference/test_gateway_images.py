"""The gateway's one image path (Gateway.look, the `vision` endpoint) and the refusal of images everywhere else
(inference/gateway.py module docstring; NERVOUS lane N4v): PNG only with its header checked, the declared size, the
pixel and byte caps, loopback only whatever remote_allowed says, the text screened as any text, the image counted in
the budget, the ledger holding the image's digest and size and never its bytes, and chat/embed/rerank refusing an
image part exactly as before."""
import base64
import hashlib
import sqlite3
import struct
import zlib

import pytest

from fake_openai import make_gateway
from neuroscifi.inference import config as iconfig
from neuroscifi.inference import gateway as gw_mod
from neuroscifi.inference.gateway import Gateway, InferenceError
from neuroscifi.inference.ledger import COLUMNS, Ledger
from neuroscifi.instance.errors import ValidationError


def png(width, height, colour=(200, 30, 30)) -> bytes:
    """A plain RGB PNG (filter 0 rows) built here, independent of the code under test."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    row = b"\x00" + bytes(colour) * width
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


def vision(fake, key_file, tmp_path, **changes):
    g = make_gateway(fake, key_file, tmp_path, **changes)
    g.provider = "vision"
    return g


def remote_resolver(host, *args):
    return [(2, 1, 6, "", ("93.184.216.34", 0))]


def private_resolver(host, *args):
    return [(2, 1, 6, "", ("192.168.1.20", 0))]


IMAGE = png(64, 48)
SCHEMA = {"type": "object", "properties": {"x": {"type": "integer", "minimum": 0, "maximum": 1000},
                                           "y": {"type": "integer", "minimum": 0, "maximum": 1000}},
          "required": ["x", "y"]}


def test_look_sends_one_png_and_one_text_with_thinking_off_and_the_schema(fake, key_file, tmp_path):
    fake.replies.append({"content": '{"x": 500, "y": 250}'})
    result = vision(fake, key_file, tmp_path).look(IMAGE, "Where is the red square?", purpose="vision_locate",
                                                   width=64, height=48, json_schema=SCHEMA)
    assert result.text == '{"x": 500, "y": 250}'
    body = fake.requests[-1]
    part, text = body["messages"][0]["content"]
    assert part == {"type": "image_url", "image_url": {"url": "data:image/png;base64,"
                                                              + base64.b64encode(IMAGE).decode()}}
    assert text == {"type": "text", "text": "Where is the red square?"}
    assert body["chat_template_kwargs"] == {"enable_thinking": False} and body["temperature"] == 0.0
    assert body["structured_outputs"] == {"json": SCHEMA} and body["max_tokens"] == 64 and body["stream"] is False


def test_the_ledger_holds_the_digest_and_size_never_the_bytes(fake, key_file, tmp_path):
    vision(fake, key_file, tmp_path).look(IMAGE, "describe", purpose="vision_describe")
    row = Ledger(tmp_path / "x.inference.sqlite").recent()[0]
    assert row["provider"] == "vision" and row["status"] == "ok"
    assert (row["image_sha256"], row["image_width"], row["image_height"]) == \
        (hashlib.sha256(IMAGE).hexdigest(), 64, 48)
    assert {"image_sha256", "image_width", "image_height"} <= set(COLUMNS)
    raw = (tmp_path / "x.inference.sqlite").read_bytes()
    assert IMAGE[16:40] not in raw and base64.b64encode(IMAGE)[:40] not in raw
    with sqlite3.connect(tmp_path / "x.inference.sqlite") as db:
        for (value,) in db.execute("SELECT group_concat(coalesce(error,'') || coalesce(purpose,'')) FROM calls"):
            assert "iVBOR" not in (value or "")


@pytest.mark.parametrize("data, why", [
    (b"GIF89a" + b"\0" * 40, "not a PNG"),
    (b"\xff\xd8\xff\xe0" + b"\0" * 40, "not a PNG"),
    (IMAGE[:20], "header"),
    (IMAGE[:16] + b"\0\0\0\0" + IMAGE[20:], "CRC"),
    (IMAGE[:29] + b"\0\0\0\0" + IMAGE[33:], "CRC"),
    ("not bytes", "not bytes"),
])
def test_only_a_png_with_a_sound_header_is_sent(fake, key_file, tmp_path, data, why):
    with pytest.raises(InferenceError) as err:
        vision(fake, key_file, tmp_path).look(data, "describe", purpose="t")
    assert err.value.code == "unsupported_content" and why in str(err.value)
    assert fake.requests == [] and fake.paths == []


def test_a_png_header_with_no_size_is_refused():
    head = struct.pack(">IIBBBBB", 0, 10, 8, 2, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + head + \
        struct.pack(">I", zlib.crc32(b"IHDR" + head) & 0xFFFFFFFF)
    with pytest.raises(InferenceError, match="no size"):
        gw_mod.png_size(data)


def test_the_declared_size_must_be_the_image_size(fake, key_file, tmp_path):
    with pytest.raises(InferenceError) as err:
        vision(fake, key_file, tmp_path).look(IMAGE, "describe", purpose="t", width=640, height=480)
    assert err.value.code == "unsupported_content" and "64x48" in str(err.value) and fake.requests == []


def test_the_pixel_and_byte_caps(fake, key_file, tmp_path, monkeypatch):
    big = png(2049, 2048)                     # 4,196,352 pixels: one column over the cap
    assert 2048 * 2048 == gw_mod.MAX_IMAGE_PIXELS
    with pytest.raises(InferenceError) as err:
        vision(fake, key_file, tmp_path).look(big, "describe", purpose="t")
    assert err.value.code == "unsupported_content" and "4196352 pixels" in str(err.value)
    assert gw_mod.check_image(png(2048, 2048)) == (2048, 2048)
    monkeypatch.setattr(gw_mod, "MAX_IMAGE_BYTES", len(IMAGE) - 1)
    with pytest.raises(InferenceError, match="bytes"):
        vision(fake, key_file, tmp_path).look(IMAGE, "describe", purpose="t")
    assert fake.requests == []


def test_the_image_is_counted_in_the_budget():
    assert [gw_mod.estimate_image_tokens(w, h) for w, h in ((1280, 800), (1920, 1080), (412, 915), (32, 32), (33, 1))] \
        == [1000, 2040, 377, 1, 2]


def test_a_budget_too_small_for_the_image_sends_nothing(fake, key_file, tmp_path):
    big = png(1280, 800)
    g = vision(fake, key_file, tmp_path, max_context_tokens=1024)
    with pytest.raises(InferenceError) as err:
        g.look(big, "describe", purpose="t", max_tokens=32)
    assert err.value.code == "context_overflow" and "1280x800: 1000" in str(err.value) and fake.requests == []
    fake.replies.append({"content": "fine"})
    assert vision(fake, key_file, tmp_path, max_context_tokens=1100).look(big, "x", purpose="t",
                                                                          max_tokens=32).text == "fine"


@pytest.mark.parametrize("resolver", [remote_resolver, private_resolver])
def test_an_image_never_leaves_this_machine_whatever_the_setting(resolver):
    for allowed in (False, True):
        cfg = iconfig.InferenceConfig(base_url="https://vision.example.org/v1", model="m", remote_allowed=allowed,
                                      remote_private_memory=allowed)
        g = Gateway(cfg, resolver=resolver)
        g.provider = "vision"
        with pytest.raises(InferenceError) as err:
            g.look(IMAGE, "describe", purpose="t")
        assert err.value.code == "remote_not_authorised"


def test_the_vision_row_refuses_remote_allowed(db_and_now):
    db, now = db_and_now
    with pytest.raises(ValidationError, match="loopback"):
        iconfig.set_config(db, {"base_url": "http://127.0.0.1:8826/v1", "remote_allowed": True}, now,
                           provider="vision")
    with pytest.raises(ValidationError, match="loopback"):
        iconfig.set_config(db, {"remote_private_memory": True}, now, provider="vision")
    cfg = iconfig.set_config(db, {"base_url": "http://127.0.0.1:8826/v1", "model": "holo-3.1-9b"}, now,
                             provider="vision")
    assert cfg.configured and not cfg.remote_allowed
    assert iconfig.meta_key("vision") == "inference:vision" and "vision" in iconfig.PROVIDERS
    assert iconfig.set_config(db, {"remote_allowed": True}, now, provider="embed").remote_allowed


def test_nsf_llm_config_sets_the_vision_row_and_refuses_remote_for_it(tmp_path, capsys):
    import json
    import time
    from neuroscifi.cli import main
    from neuroscifi.instance import store
    path = tmp_path / "i.sqlite"
    store.create(path, time.time()).close()
    assert main(["llm", "config", "--db", str(path), "--provider", "vision", "--url", "http://127.0.0.1:8826/v1",
                 "--model", "holo-3.1-9b"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["provider"] == "vision" and shown["base_url"] == "http://127.0.0.1:8826/v1"
    assert main(["llm", "config", "--db", str(path), "--provider", "vision", "--remote-allowed"]) == 2
    assert "loopback" in capsys.readouterr().err
    assert main(["llm", "config", "--db", str(path)]) == 0
    assert json.loads(capsys.readouterr().out).get("base_url") != "http://127.0.0.1:8826/v1"   # chat untouched


def test_the_text_part_is_checked_and_screened_as_any_text(fake, key_file, tmp_path, monkeypatch):
    seen = []
    g = vision(fake, key_file, tmp_path)
    original = g.screen

    def screen(messages, authorization=None):
        seen.append(messages)
        return original(messages, authorization)
    monkeypatch.setattr(g, "screen", screen)
    g.look(IMAGE, "the Save button", purpose="t")
    assert seen == [[{"role": "user", "content": [{"type": "text", "text": "the Save button"}]}]]
    with pytest.raises(ValueError):
        g.look(IMAGE, "   ", purpose="t")


@pytest.mark.parametrize("provider", ["chat", "embed", "rerank"])
def test_every_other_endpoint_refuses_look(fake, key_file, tmp_path, provider):
    g = make_gateway(fake, key_file, tmp_path)
    g.provider = provider
    with pytest.raises(InferenceError) as err:
        g.look(IMAGE, "describe", purpose="t")
    assert err.value.code == "unsupported_content" and fake.requests == [] and fake.paths == []


@pytest.mark.parametrize("provider", ["chat", "embed", "rerank", "vision"])
def test_an_image_part_in_chat_is_still_refused_on_every_endpoint(fake, key_file, tmp_path, provider):
    g = make_gateway(fake, key_file, tmp_path)
    g.provider = provider
    part = {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(IMAGE).decode()}}
    with pytest.raises(InferenceError) as err:
        g.chat([{"role": "user", "content": [part, {"type": "text", "text": "what is this"}]}], purpose="t")
    assert err.value.code == "unsupported_content" and fake.requests == []
    with pytest.raises(InferenceError) as err:
        g.screen([{"role": "user", "content": [part]}])
    assert err.value.code == "unsupported_content"


def test_embed_and_rerank_send_text_only(fake, key_file, tmp_path):
    """The memory calls build their own text payloads: no path there carries an image (they still refuse a
    non-string input before anything is sent)."""
    g = make_gateway(fake, key_file, tmp_path)
    g.provider = "embed"
    with pytest.raises(ValueError):
        g.embed([IMAGE], purpose="t")
    g.provider = "rerank"
    with pytest.raises(ValueError):
        g.rerank("q", [IMAGE], purpose="t")
    assert fake.requests == []


def test_a_refused_look_writes_its_outcome_without_the_image(fake, key_file, tmp_path):
    fake.replies.append({"status": 400, "body": {"error": {"message": "bad image"}}})
    with pytest.raises(InferenceError):
        vision(fake, key_file, tmp_path).look(IMAGE, "describe", purpose="vision_describe")
    row = Ledger(tmp_path / "x.inference.sqlite").recent()[0]
    assert row["status"] == "http_error" and row["image_width"] == 64 and row["image_sha256"]


def test_the_vision_gateway_is_started_on_demand_through_the_idle_policy(fake, key_file, tmp_path, monkeypatch):
    """from_db gives the vision endpoint the instance's path, and its calls go through idle.using under the
    `vision` service (an on-demand start; the answer model's is `vllm`); a refused start is the call's refusal."""
    calls = []
    from contextlib import contextmanager

    @contextmanager
    def using(db_path, name, **kwargs):
        calls.append((db_path, name))
        yield {"action": "refused", "why": "not enough memory to load the vision model: ..."}
    monkeypatch.setattr(gw_mod.idle, "using", using)
    g = vision(fake, key_file, tmp_path)
    g.db_path = tmp_path / "x.sqlite"
    with pytest.raises(InferenceError) as err:
        g.look(IMAGE, "describe", purpose="vision_describe")
    assert err.value.code == "unavailable" and "not enough memory" in str(err.value)
    assert calls == [(tmp_path / "x.sqlite", "vision")] and fake.requests == []
    assert gw_mod.IDLE_SERVICES == {"chat": "vllm", "vision": "vision"}


@pytest.fixture
def db_and_now(tmp_path):
    import time
    from neuroscifi.instance import store
    db = store.create(tmp_path / "i.sqlite", time.time())
    try:
        yield db, time.time()
    finally:
        db.close()
