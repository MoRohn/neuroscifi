"""The `vision` level (NERVOUS SPEC section 9.5, live from lane N4v; the provider protocol of section 9.1): a local
vision model (Holo-3.1-9B, deploy/vision) reads a screenshot. It never acts.

- `locate`, the level's one operation: an instruction and a screenshot give a point in the screenshot's ORIGINAL
  pixels (`status` "point"), or `infeasible` (the model said the target is not there), or `malformed` (no point could
  be read from the answer). A point becomes an `input`-level operation by `input_operation` (pointer or touch at
  `args.x`/`args.y`, which input_web's `act_input` already takes); the input level acts, under its own authority
  check, never this one.
- `describe` (used by `perceive`, for a screen with no structure to read): the model says what the screen shows.
  Its words become text blocks, which are always untrusted (`hygiene.clean` scans them; a flagged block is withheld
  from the model summary). The one entity is the screen itself, role `vision.screen`: every entity of a vision
  percept is a model's reading, not a structure, and its confidence is the vision prior of SPEC 12.2, 0.40, which is
  not calibrated.
- The client contract is the vision report's (.omc/handoffs/nervous/vision/probe/vision_client.py, profile `holo`):
  the model's own grounding prompt with its JSON schema written as the Python dict's repr (as measured), the
  server's structured output for that schema, thinking off, temperature 0, 64 tokens; `parse_point` and `to_pixels`
  (the answer is normalised to [0, 1000] over the image sent; it is converted with the ORIGINAL width and height,
  because the model's grid covers the whole image whatever its size). A screenshot under one megapixel is enlarged
  by an integer factor k = ceil(sqrt(1e6 / (w*h))) before it is sent (the report: a 412x915 phone page grounded
  67.4 % as sent and 99.3 % enlarged). Pillow is not a dependency, so the enlargement is nearest-neighbour (each
  pixel repeated k x k times) on a PNG decoded and encoded here with zlib and numpy (all five row filters, 8-bit
  grey, grey+alpha, RGB and RGBA, no interlace); the report's figure was measured with Lanczos.
- The model is reached only through `inference.gateway.Gateway.look`, the gateway's one image path (the `vision`
  endpoint, loopback only, a checked PNG, the text screened, the image's digest and size in the ledger, never its
  bytes). The vision server is on demand (resources/idle.py): the first call starts it when the memory check allows.

The provider context (a mapping or object, every key optional): `gateway` (a vision Gateway, or a callable giving
one) or `db` and `db_path` (to build `Gateway.from_db(db, db_path, provider="vision")`); `screencap` (mobile: a
callable `screencap(env)` giving PNG bytes or {"png", "facts"}, built by the mobile level); `capture` (desktop: the
same shape; NO test wires it to the owner's session, and without it the desktop is unavailable); for web the
structure_web session of (grant, task) and its context keys (`root`, `task`, `timeout`, `stop`, ...): the page's own
screenshot (`page.screenshot(scale="css")`, so its pixels are the page's CSS pixels that `page.mouse` takes), never
the owner's desktop; `model_dir` (where the weights are looked for; default NSF_VISION_MODEL_DIR or
~/.local/share/neuroscifi/models/holo-3.1-9b); `clock`; `wake` (False: the gateway it builds leaves no wake
request when the server is down, as `nsf nervous probe` asks).
"""

from __future__ import annotations

from dataclasses import dataclass
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import time
import zlib

import numpy as np

from .. import environments, percept, sidecar
from . import Effect, Operation, Target

LEVEL = "vision"
ENVIRONMENTS = ("web", "mobile", "desktop")
MODEL = "holo-3.1-9b"
MIN_PIXELS = 1_000_000          # the enlargement rule: a smaller screenshot is enlarged to at least this
MAX_DECODE_PIXELS = 16_777_216
MAX_INSTRUCTION = 200
CONFIDENCE = 0.40               # SPEC 12.2's vision prior; not calibrated
LOCATE_TOKENS = 64
DESCRIBE_TOKENS = 256
MAX_LINES = 40
SCREEN_ROLE = "vision.screen"
INPUT_KINDS = {"activate": "pointer_click", "enter_text": "type_text", "press_key": "key_press"}
TOUCH_KINDS = {"pointer_click": "touch_tap"}
# the verbs whose hows the input level can carry out at a located point (VERB_HOWS: activate, enter_text, press_key)
SCREEN_VERBS = ("communicate", "create", "edit", "navigate", "organize", "select", "transform")

NOT_SERVED = "the vision level reads web, phone and desktop screens only"
NOT_CONFIGURED = ("no vision model is configured (nsf llm config --provider vision --url http://127.0.0.1:8826/v1 "
                  "--model holo-3.1-9b --key-file ~/.config/neuroscifi/inference/vision_api_key)")
NOT_LOCAL = "the vision model's endpoint is not on this machine, and a screenshot never leaves it"
NO_PHONE_CAPTURE ="no phone screen capture is wired for this environment (the mobile level gives it)"
NO_DESKTOP_CAPTURE = "no desktop screen capture is wired: the owner's screen is never captured unless one is given"
WEIGHTS_ABSENT = "the vision model's weights are not on this machine (nsf services fetch vision)"
NOT_RUNNING = "the vision model is not running and nothing here can start it (bash deploy/vision/run.sh start)"
OWNER_UNLOADED = "the owner unloaded the vision model (nsf resources load vision starts it again)"
STOPPED_HERE = "the vision model is stopped, and on this computer nothing starts it on demand (nsf services start vision)"

# ---- the client contract (vision report, profile `holo`) -------------------------------------------------------------
HOLO_SCHEMA = {
    "properties": {
        "x": {"description": "X coordinate as integer in [0, 1000]", "maximum": 1000, "minimum": 0, "title": "X",
              "type": "integer"},
        "y": {"description": "Y coordinate as integer in [0, 1000]", "maximum": 1000, "minimum": 0, "title": "Y",
              "type": "integer"},
    },
    "required": ["x", "y"], "title": "VisualLocalizerOutput", "type": "object",
}
# Source: https://hub.hcompany.ai/models-api/element-localization.md (the prompt built from the pydantic schema dict)
HOLO_PROMPT = ("Localize an element on the GUI image according to the provided target and output a click position.\n"
               " * You must output a valid JSON following the format: {schema}\n Your target is:\n{instruction}")
DESCRIBE_PROMPT = ("Describe this screen for someone who cannot see it. First say in one line what application or "
                   "page it is, then list each control and each piece of text a person could act on or read, one "
                   "per line, as: kind: label. Write nothing else.")

_THINK = re.compile(r"<think>.*?</think>", re.S)
_PAIR = re.compile(r"[\[\(]\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*[\]\)]")
_QUAD = re.compile(r"\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*,\s*"
                   r"(-?\d+(?:\.\d+)?)\s*\]")


def grounding_prompt(instruction: str) -> str:
    return HOLO_PROMPT.replace("{schema}", str(HOLO_SCHEMA)).replace("{instruction}", instruction)


def parse_point(text) -> tuple[str, tuple[float, float] | None]:
    """("point", (nx, ny)) normalised to [0, 1000], ("infeasible", None) or ("malformed", None)."""
    if not isinstance(text, str):
        return "malformed", None
    t = _THINK.sub("", text).strip()
    try:
        o = json.loads(t)
        point = (float(o["x"]), float(o["y"]))
        if all(math.isfinite(v) for v in point):
            return ("infeasible", None) if point == (-1.0, -1.0) else ("point", point)
    except (ValueError, KeyError, TypeError):
        pass
    q = _QUAD.search(t)
    if q:
        x0, y0, x1, y1 = map(float, q.groups())
        if (x0, y0) == (-1, -1):
            return "infeasible", None
        return "point", ((x0 + x1) / 2, (y0 + y1) / 2)
    pairs = _PAIR.findall(t)
    if pairs:
        x, y = map(float, pairs[-1])
        if (x, y) == (-1, -1):
            return "infeasible", None
        return "point", (x, y)
    return "malformed", None


def to_pixels(norm_xy, width, height) -> tuple[float, float]:
    """A [0, 1000]-normalised point -> a pixel point of a width x height image, clamped to the image. Called with the
    ORIGINAL screenshot's size, whatever size was sent."""
    nx, ny = norm_xy
    return (min(max(nx, 0.0), 1000.0) / 1000.0 * width, min(max(ny, 0.0), 1000.0) / 1000.0 * height)


def factor(width: int, height: int, min_pixels: int = MIN_PIXELS) -> int:
    """The integer enlargement factor: 1 at or above `min_pixels`, else ceil(sqrt(min_pixels / (w*h)))."""
    if width * height >= min_pixels:
        return 1
    return math.ceil(math.sqrt(min_pixels / (width * height)))


# ---- PNG, decoded and encoded here (no Pillow; nervous may not import artifacts) --------------------------------------
SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}       # colour type -> samples per pixel (8-bit only)


class ImageError(ValueError):
    """A screenshot this module cannot read (not a PNG it supports, or a damaged one)."""


def _chunks(data: bytes):
    if not isinstance(data, (bytes, bytearray)) or data[:8] != SIGNATURE:
        raise ImageError("not a PNG")
    at = 8
    while at + 12 <= len(data):
        length, = struct.unpack(">I", data[at:at + 4])
        kind = bytes(data[at + 4:at + 8])
        end = at + 12 + length
        if end > len(data):
            raise ImageError("a PNG chunk runs past the end of the file")
        body = bytes(data[at + 8:at + 8 + length])
        if zlib.crc32(kind + body) & 0xFFFFFFFF != struct.unpack(">I", data[end - 4:end])[0]:
            raise ImageError("a PNG chunk's CRC does not match")
        yield kind, body
        if kind == b"IEND":
            return
        at = end
    raise ImageError("the PNG has no IEND chunk")


def png_size(data: bytes) -> tuple[int, int]:
    """(width, height) from the IHDR chunk."""
    if not isinstance(data, (bytes, bytearray)) or data[:8] != SIGNATURE or data[12:16] != b"IHDR" or len(data) < 33:
        raise ImageError("not a PNG")
    w, h = struct.unpack(">II", data[16:24])
    if w <= 0 or h <= 0:
        raise ImageError("the PNG has no size")
    return w, h


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = np.abs(p - a), np.abs(p - b), np.abs(p - c)
    return np.where((pa <= pb) & (pa <= pc), a, np.where(pb <= pc, b, c))


def _unfilter(raw: bytes, h: int, rowbytes: int, bpp: int) -> np.ndarray:
    """Undo the PNG row filters of h rows of (1 + rowbytes) bytes; (h, rowbytes) uint8. None/Sub/Up row by row;
    Average and Paeth (each byte needs its left, upper and upper-left neighbour) along anti-diagonals in int16
    (adapted from artifacts/adapters/png.py, which nervous may not import)."""
    arr = np.frombuffer(raw, np.uint8).reshape(h, rowbytes + 1)
    ft = arr[:, 0]
    if (ft > 4).any():
        raise ImageError("a PNG row uses an unknown filter")
    filt = arr[:, 1:]
    out = np.empty((h, rowbytes), np.uint8)
    if not np.isin(ft, (3, 4)).any():
        prev = np.zeros(rowbytes, np.uint8)
        for y in range(h):
            if ft[y] == 0:
                out[y] = filt[y]
            elif ft[y] == 2:
                np.add(filt[y], prev, out=out[y])
            else:
                out[y] = np.cumsum(filt[y].reshape(-1, bpp), axis=0, dtype=np.uint8).reshape(-1)
            prev = out[y]
        return out
    npix = rowbytes // bpp
    rec = np.zeros((h + 1, npix + 1, bpp), np.int16)
    f = filt.reshape(h, npix, bpp)
    t_all = ft.astype(np.int16)
    for d in range(h + npix - 1):
        y = np.arange(max(0, d - npix + 1), min(h - 1, d) + 1)
        x = d - y
        a, b, c = rec[y + 1, x], rec[y, x + 1], rec[y, x]
        t = t_all[y][:, None]
        pred = np.where(t == 1, a, np.where(t == 2, b, np.where(t == 3, (a + b) >> 1,
                                                                  np.where(t == 4, _paeth(a, b, c), 0))))
        rec[y + 1, x + 1] = (f[y, x] + pred) & 0xFF
    out[:] = rec[1:, 1:].reshape(h, rowbytes)
    return out


def decode_png(data: bytes) -> np.ndarray:
    """The pixels (h, w, channels) uint8 of an 8-bit, non-interlaced grey, grey+alpha, RGB or RGBA PNG."""
    ihdr, idat = None, []
    for kind, body in _chunks(data):
        if kind == b"IHDR":
            if ihdr is not None or len(body) != 13:
                raise ImageError("the PNG header is damaged")
            ihdr = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
    if ihdr is None or not idat:
        raise ImageError("the PNG has no header or no pixels")
    w, h, depth, ctype, _compression, _filter, interlace = ihdr
    if depth != 8 or ctype not in CHANNELS or interlace != 0:
        raise ImageError("only 8-bit, non-interlaced grey, RGB and RGBA PNGs are read here")
    if w <= 0 or h <= 0 or w * h > MAX_DECODE_PIXELS:
        raise ImageError("the PNG is empty or too large to read here")
    ch = CHANNELS[ctype]
    expected = h * (1 + w * ch)
    inflate = zlib.decompressobj()
    try:
        raw = inflate.decompress(b"".join(idat), expected + 1)
    except zlib.error:
        raise ImageError("the PNG's pixel data is damaged") from None
    if len(raw) != expected:
        raise ImageError("the PNG's pixel data has the wrong length")
    return _unfilter(raw, h, w * ch, ch).reshape(h, w, ch)


def encode_png(pixels: np.ndarray) -> bytes:
    """An 8-bit PNG of (h, w, 1|2|3|4) uint8 pixels, every row unfiltered."""
    if pixels.ndim != 3 or pixels.dtype != np.uint8 or pixels.shape[2] not in (1, 2, 3, 4):
        raise ImageError("pixels are (h, w, channels) uint8")
    h, w, ch = pixels.shape
    ctype = {1: 0, 2: 4, 3: 2, 4: 6}[ch]
    rows = np.concatenate([np.zeros((h, 1), np.uint8), pixels.reshape(h, w * ch)], axis=1)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    return (SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows.tobytes(), 6)) + chunk(b"IEND", b""))


def enlarge(png: bytes, min_pixels: int = MIN_PIXELS) -> tuple[bytes, int, int]:
    """(the PNG to send, its width, its height): the screenshot itself at or above `min_pixels`, else every pixel
    repeated factor() x factor() times (nearest neighbour)."""
    w, h = png_size(png)
    k = factor(w, h, min_pixels)
    if k == 1:
        return bytes(png), w, h
    pixels = decode_png(png)
    return encode_png(np.repeat(np.repeat(pixels, k, axis=0), k, axis=1)), w * k, h * k


# ---- the model calls -------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Location:
    """A located point in the screenshot's own pixels (SPEC 9.5): w = h = 1 (the model gives a point), and the
    confidence the vision prior (not calibrated)."""
    x: int
    y: int
    w: int = 1
    h: int = 1
    confidence: float = CONFIDENCE


def locate(gateway, png: bytes, instruction: str, *, timeout=None, min_pixels: int = MIN_PIXELS) -> dict:
    """The whole contract in one call: {"status": point|infeasible|malformed, "location": Location or None, "norm",
    "raw", "width", "height", "sent": [w, h], "ms", "prompt_tokens"}. Raises the gateway's InferenceError."""
    if not isinstance(instruction, str) or not instruction.strip():
        raise ValueError("an instruction names what to find")
    w, h = png_size(png)
    sent, sw, sh = enlarge(png, min_pixels)
    started = time.monotonic()
    result = gateway.look(sent, grounding_prompt(instruction.strip()[:MAX_INSTRUCTION]), purpose="vision_locate",
                          width=sw, height=sh, json_schema=HOLO_SCHEMA, max_tokens=LOCATE_TOKENS, timeout=timeout)
    status, norm = parse_point(result.text)
    location = None
    if status == "point":
        px, py = to_pixels(norm, w, h)
        location = Location(min(int(px), w - 1), min(int(py), h - 1))
    return {"status": status, "location": location, "norm": norm, "raw": result.text[:200], "width": w,
            "height": h, "sent": [sw, sh], "ms": int((time.monotonic() - started) * 1000),
            "prompt_tokens": result.prompt_tokens}


def describe(gateway, png: bytes, *, question: str = DESCRIBE_PROMPT, timeout=None,
             min_pixels: int = MIN_PIXELS) -> dict:
    """{"lines": [the model's non-empty lines, at most MAX_LINES], "tokens", "ms"}. The lines are UNTRUSTED: a
    model's reading of a screen whose text anyone may have written; they enter a percept only as text blocks."""
    sent, sw, sh = enlarge(png, min_pixels)
    started = time.monotonic()
    result = gateway.look(sent, question, purpose="vision_describe", width=sw, height=sh, max_tokens=DESCRIBE_TOKENS,
                          timeout=timeout)
    lines = [line.strip() for line in (result.text or "").splitlines() if line.strip()][:MAX_LINES]
    return {"lines": lines, "tokens": (result.prompt_tokens or 0) + (result.completion_tokens or 0),
            "ms": int((time.monotonic() - started) * 1000)}


def input_operation(op: Operation, effect: Effect, *, env_kind: str = "web", value_source: str = "none",
                    value_ref: str | None = None, value: str | None = None) -> Operation | None:
    """The `input`-level operation a performed `locate` turns into: a pointer click (a touch on a phone), typing
    after a click, or a key after a click, at the located point (`args.x`, `args.y`, the screenshot's pixels). None
    when the locate found no point. The input level checks and performs it; vision never acts."""
    facts = effect.facts or {}
    if op.kind != "locate" or effect.result != "performed" or facts.get("status") != "point" \
            or op.how not in INPUT_KINDS:
        return None
    kind = INPUT_KINDS[op.how]
    if env_kind == "mobile":
        kind = TOUCH_KINDS.get(kind, kind)
    args = {"x": int(facts["x"]), "y": int(facts["y"]), "located_by": LEVEL,
            "instruction": op.args.get("instruction"), "confidence": facts.get("confidence", CONFIDENCE)}
    for key in ("page", "package", "application"):
        if key in op.args:
            args[key] = op.args[key]
    if value_source in ("param", "entity"):
        args["value"] = value
    if value_source == "key":
        args["key"] = value_ref
    try:
        return Operation(kind, "input", op.verb, op.how, op.intention, op.targets, args, value_source, value_ref,
                         needs_network=op.needs_network, predicates=op.predicates, idempotent=False)
    except ValueError:
        return None


# ---- the provider ----------------------------------------------------------------------------------------------------
def _opt(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


class VisionUnavailable(LookupError):
    """The vision level cannot read this screen now; the message says why."""


class VisionLevel:
    """The `vision` level in a web, phone or desktop environment."""
    level = LEVEL
    environments = ENVIRONMENTS

    def __init__(self, context=None):
        self._context = context
        self._held: dict = {}
        self._built = None

    # context
    def _clock(self) -> float:
        clock = _opt(self._context, "clock")
        return float(clock()) if callable(clock) else time.time()

    def gateway(self):
        """The vision Gateway: the context's, or one built from the individual's settings; None without either."""
        given = _opt(self._context, "gateway")
        if given is not None:
            return given() if callable(given) and not hasattr(given, "look") else given
        if self._built is None:
            db, db_path = _opt(self._context, "db"), _opt(self._context, "db_path")
            if db is None:
                return None
            from ...inference.gateway import Gateway
            self._built = Gateway.from_db(db, db_path, provider="vision")
            if _opt(self._context, "wake") is False:      # a probe asks and leaves no wake request behind
                self._built.wake = False
        return self._built

    def _model_dir(self) -> Path:
        given = _opt(self._context, "model_dir") or os.environ.get("NSF_VISION_MODEL_DIR")
        return Path(given) if given else Path.home() / ".local" / "share" / "neuroscifi" / "models" / MODEL

    # availability
    def _source_reason(self, env) -> str | None:
        if env.kind == "web":
            from .structure_web import StructureWeb
            return StructureWeb(self._context).available(env)
        if env.kind == "mobile":
            return None if callable(_opt(self._context, "screencap")) else NO_PHONE_CAPTURE
        return None if callable(_opt(self._context, "capture")) else NO_DESKTOP_CAPTURE

    def available(self, env) -> str | None:
        try:
            if env.kind not in ENVIRONMENTS:
                return NOT_SERVED
            reason = self._source_reason(env)
            if reason is not None:
                return reason
            gw = self.gateway()
            if gw is None or not gw.cfg.configured:
                return NOT_CONFIGURED
            from ...inference.gateway import InferenceError
            try:
                where = gw.guard()
            except InferenceError as error:
                return f"the vision model's endpoint cannot be used: {error}"
            if where != "loopback":        # asked before anything is sent: a screenshot never leaves this machine
                return NOT_LOCAL
            health = gw.health()
            if health["state"] == "ready":
                return None
            if health["state"] == "degraded":
                return f"the vision model's endpoint answers but {health['reason']}"
            if health["state"] == "unauthorised":
                return f"the vision model refused this program's key: {health['reason']}"
            from ...resources import idle
            if not idle.contained("vision"):   # a Mac: its launchd agents run it, never a call (mac-vision)
                return STOPPED_HERE
            if not (self._model_dir() / "config.json").is_file():
                return WEIGHTS_ABSENT
            db_path = getattr(gw, "db_path", None)
            if db_path is None:
                return NOT_RUNNING
            entry = idle.Idle(db_path).read()["services"].get("vision") or {}
            if entry.get("state") == "unloaded" and entry.get("by") != "idle policy":
                return OWNER_UNLOADED
            return None                    # not running: the first call starts it (on demand)
        except Exception as error:         # available never raises
            return f"the vision level cannot be checked here ({type(error).__name__})"

    # capture
    def _session(self, env):
        from . import structure_web as _web
        key = (env.grant_id, _opt(self._context, "task"))
        held = self._held.get(key)
        if held is not None and not held.dead:
            return held
        if held is not None:
            _web.release(held)
        session = _web.session_for(env, self._context)
        self._held[key] = session
        return session

    def capture(self, env, *, stop=None) -> tuple[bytes, dict]:
        """(PNG bytes, facts of the environment) from the environment's own capture source."""
        if env.kind == "web":
            from . import structure_web as _web
            session = self._session(env)

            def shot(s):
                return {"png": s.page.screenshot(type="png", scale="css"), "url": s.page.url,
                        "title": s.page.title()}
            out = session.run(shot, stop=stop or _opt(self._context, "stop"),
                              timeout=float(_opt(self._context, "timeout", _web.TIMEOUT)))
            return bytes(out["png"]), {"url": _web._redact_url(out["url"]), "title": out["title"]}
        source = _opt(self._context, "screencap" if env.kind == "mobile" else "capture")
        if not callable(source):
            raise VisionUnavailable(NO_PHONE_CAPTURE if env.kind == "mobile" else NO_DESKTOP_CAPTURE)
        out = source(env)
        if isinstance(out, dict):
            png, facts = out.get("png"), dict(out.get("facts") or {})
        else:
            png, facts = out, {}
        allowed = percept.FACT_KEYS[env.kind]
        return bytes(png), {k: v for k, v in facts.items() if k in allowed and isinstance(v, str)}

    def perceive(self, env) -> percept.Percept:
        """`describe`: the screen read by the model. Raises VisionUnavailable when it cannot be read."""
        reason = self.available(env)
        if reason is not None:
            raise VisionUnavailable(reason)
        started = time.monotonic()
        png, facts = self.capture(env)
        w, h = png_size(png)
        from ...inference.gateway import InferenceError
        try:
            read = describe(self.gateway(), png)
        except InferenceError as error:
            raise VisionUnavailable(f"the vision model did not read the screen: {error.code}") from None
        b = percept.Builder(env.kind, env.id, env.device)
        screen = b.entity("vision/screen", SCREEN_ROLE, f"the screen as a vision model read it ({w}x{h}; a "
                          "model's reading, not structure: lower confidence)", box=(0, 0, w, h))
        b.affordance(screen, SCREEN_VERBS, ("input", LEVEL))
        for i, line in enumerate(read["lines"]):
            b.block(f"vision/reading/{i}", line)
        for key in sorted(facts):
            b.fact(key, facts[key])
        capture, truncated = None, False
        root, task = _opt(self._context, "root"), _opt(self._context, "task")
        at = self._clock()
        if root is not None and task is not None:
            body = json.dumps({"png": base64.b64encode(png).decode("ascii"), "width": w, "height": h,
                               "sha256": hashlib.sha256(png).hexdigest()})
            capture, truncated = sidecar.write(root, task, "screenshot", body, at)
        ms = int((time.monotonic() - started) * 1000)
        return b.build(env_class=environments.class_of(b), at=at, capture=capture, truncated=truncated,
                       cost={"ms": ms, "bytes": len(png), "tokens": int(read["tokens"])})

    def ground(self, intention, how, target, value, p) -> Operation | None:
        """A `locate` of the intention's object on the screen, for a how the input level can then carry out; None
        when the percept is not a vision percept of a served environment or there is nothing to look for."""
        if p.env_kind not in ENVIRONMENTS or how not in INPUT_KINDS:
            return None
        screen = next((e for e in p.entities if e.role == SCREEN_ROLE and e.box is not None), None)
        instruction = " ".join((intention.object or "").split())[:MAX_INSTRUCTION]
        if screen is None or not instruction:
            return None
        args = {"instruction": instruction, "size": [screen.box[2], screen.box[3]]}
        targets: list = []
        if p.env_kind == "web" and str(p.facts.get("url") or "").startswith(("http://", "https://")):
            args["page"] = p.facts["url"]
            targets.append(Target("url", p.facts["url"]))
        elif p.env_kind == "mobile" and p.facts.get("package"):
            args["package"] = p.facts["package"]
            targets.append(Target("package", p.facts["package"]))
        elif p.env_kind == "desktop" and p.facts.get("application"):
            args["application"] = p.facts["application"]
            targets.append(Target("application", p.facts["application"]))
        try:
            return Operation("locate", LEVEL, intention.verb, how, intention.i, tuple(targets), args,
                             target=screen.h, idempotent=True)
        except ValueError:
            return None

    def perform(self, op, env, *, stop) -> Effect:
        """`locate` on a fresh screenshot: facts {"status", "x", "y", "width", "height", "sent", "confidence",
        "source", "image_sha256", "prompt_tokens"}; an infeasible or malformed answer is the error `not_found`
        with its status. Nothing is acted on."""
        started = time.monotonic()

        def ms():
            return int((time.monotonic() - started) * 1000)
        if stop() or op.level != LEVEL or op.kind != "locate":
            return Effect("not_performed", None, 0)
        reason = self.available(env)
        if reason is not None:
            return Effect("not_performed", None, 0, {"reason": reason})
        from ...inference.gateway import InferenceError
        try:
            png, _facts = self.capture(env, stop=stop)
        except Exception:
            return Effect("error", "crashed", ms())
        if stop():
            return Effect("not_performed", None, ms())
        try:
            found = locate(self.gateway(), png, op.args.get("instruction") or "",
                           timeout=_opt(self._context, "timeout"))
        except InferenceError as error:
            return Effect("error", "timeout" if error.code == "timeout" else "refused_by_server", ms(),
                          {"status": error.code})
        except (ImageError, ValueError):
            return Effect("error", "not_found", ms(), {"status": "malformed"})
        facts = {"status": found["status"], "width": found["width"], "height": found["height"],
                 "sent": found["sent"], "source": "a vision model's reading", "confidence": CONFIDENCE,
                 "image_sha256": hashlib.sha256(png).hexdigest(), "prompt_tokens": found["prompt_tokens"],
                 "model_ms": found["ms"]}
        if found["status"] != "point":
            return Effect("error", "not_found", ms(), facts)
        return Effect("performed", None, ms(), facts | {"x": found["location"].x, "y": found["location"].y})

    def close(self) -> None:
        if self._held:
            from . import structure_web as _web
            for session in list(self._held.values()):
                _web.release(session)
            self._held.clear()


PROVIDERS = [VisionLevel]

__all__ = ["CONFIDENCE", "DESCRIBE_PROMPT", "HOLO_PROMPT", "HOLO_SCHEMA", "INPUT_KINDS", "ImageError", "Location",
           "MIN_PIXELS", "NOT_CONFIGURED", "NOT_LOCAL", "NOT_RUNNING", "NO_DESKTOP_CAPTURE", "NO_PHONE_CAPTURE", "OWNER_UNLOADED",
           "PROVIDERS", "SCREEN_ROLE", "STOPPED_HERE", "VisionLevel", "VisionUnavailable", "WEIGHTS_ABSENT", "decode_png", "describe",
           "encode_png", "enlarge", "factor", "grounding_prompt", "input_operation", "locate", "parse_point",
           "png_size", "to_pixels"]
