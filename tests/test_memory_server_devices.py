"""deploy/memory/server.py's devices (package MS-20): the Mac's options are additive and inert where they are not
passed. Run against a recording stand-in of torch and transformers (no GPU, no torch here), so every call the models
make of the device is seen in order:

  - on `cuda` (the Spark) and on `cpu`, with the options run.sh passes, the calls are exactly those the file made
    before MS-20: tests/data/memory_server/device-calls.json was recorded from server.py at main 6350c7d8 (sha256
    af3e92fb...403e, the freeze's) with this recorder, and is never recorded from the current file;
  - on `mps`: bfloat16, the GPU's own cache release, the memory fraction and the attention switch when asked;
  - --embed-only loads no reranker and opens no reranker socket; --loaded-digest puts X-NSF-Loaded-Sha256 on /health;
  - the new options' bounds are refused in words.

To record the golden again from another file (only on purpose, and reviewed): NSF_DEVICE_CALLS_FROM=<server.py>
NSF_FREEZE_RECORD=1 pytest tests/test_memory_server_devices.py -k golden."""
import contextlib
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
import threading
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "deploy" / "memory" / "server.py"
GOLDEN = ROOT / "tests" / "data" / "memory_server" / "device-calls.json"
KEY = "nsfm-test-server-key-0123456789"
NAMES = {"embed": "qwen3-embedding-0.6b", "rerank": "qwen3-reranker-0.6b"}
WIDTH = 4                      # the hidden size of the stand-in models
YES, NO = 3, 2                 # the stand-in tokenizer's ids of "yes" and "no"


# ---- a recording stand-in of torch and transformers ---------------------------------------------------------------

class Log(list):
    def add(self, *event):
        self.append([str(e) if not isinstance(e, (int, float, list)) else e for e in event])


class DType:
    def __init__(self, name):
        self.name = name

    def __str__(self):
        return f"torch.{self.name}"


class FT:
    """A tensor of nested Python lists (2 or 3 dimensions, or 1), on a named device."""

    def __init__(self, rows, log, device="cpu"):
        self.rows, self.log, self.device = rows, log, device

    def _new(self, rows):
        return FT(rows, self.log, self.device)

    def clone(self):
        return self._new(json.loads(json.dumps(self.rows)))

    def detach(self):
        return self._new(self.rows)

    def float(self):
        return self._new(self.rows)

    def to(self, device):
        self.log.add("tensor.to", device)
        return FT(self.rows, self.log, device)

    def cpu(self):
        self.log.add("tensor.cpu", self.device)
        return FT(self.rows, self.log, "cpu")

    def tolist(self):
        return self.rows

    @property
    def T(self):              # noqa: N802 - torch's name
        return self._new([list(col) for col in zip(*self.rows)])

    def __getitem__(self, index):
        if isinstance(index, list):                     # rows by index
            return self._new([self.rows[i] for i in index])
        rows, column = index                            # [:, j]
        return self._new([row[column] for row in self.rows])

    def __matmul__(self, other):
        return self._new([[sum(a * b for a, b in zip(row, col)) for col in zip(*other.rows)] for row in self.rows])

    def __sub__(self, other):
        return self._new([a - b for a, b in zip(self.rows, other.rows)])


class Out:
    def __init__(self, hidden):
        self.last_hidden_state = hidden


class Param:
    def __init__(self, log, name):
        self.log, self.name = log, name
        self._data = FT([[0.5] * WIDTH] * 5, log)

    @property
    def data(self):
        return self._data

    @data.setter
    def data(self, value):
        self.log.add("param.data", self.name, value.device)
        self._data = value


class Model:
    """An embedding model, or a causal LM whose decoder is one (get_decoder)."""

    def __init__(self, log, name, causal):
        self.log, self.name, self.causal = log, name, causal
        self.params = [Param(log, f"{name}.weight")]
        self.device = "cpu"

    def parameters(self):
        return list(self.params)

    def buffers(self):
        return []

    def to(self, device):
        self.log.add("model.to", self.name, device)
        self.device = device
        return self

    def eval(self):
        self.log.add("model.eval", self.name)
        return self

    def get_output_embeddings(self):
        weight = FT([[float(r + c) / 10 for c in range(WIDTH)] for r in range(5)], self.log, self.device)
        return types.SimpleNamespace(weight=weight)

    def get_decoder(self):
        self.log.add("model.get_decoder", self.name)
        return Model(self.log, self.name + ".decoder", False)

    def __call__(self, *, input_ids, attention_mask):
        self.log.add("forward", self.name, input_ids.device, attention_mask.device, len(input_ids.rows),
                     len(input_ids.rows[0]), attention_mask.rows)
        hidden = [[[float(token + k) for k in range(WIDTH)] for token in row] for row in input_ids.rows]
        return Out(FT(hidden, self.log, input_ids.device))


class Tok:
    pad_token_id = 0

    def __init__(self, log, name):
        self.log, self.name = log, name

    def __call__(self, texts, add_special_tokens, return_attention_mask):
        self.log.add("tokenize", self.name, add_special_tokens, return_attention_mask, len(texts))
        return {"input_ids": [[len(word) for word in text.split()] + [1] for text in texts]}

    def convert_tokens_to_ids(self, token):
        return {"yes": YES, "no": NO}[token]


def stand_ins(log, *, reserved=1 << 30):
    """(torch, transformers) modules that record what the server asks of them."""
    torch = types.ModuleType("torch")
    torch.bfloat16, torch.float32 = DType("bfloat16"), DType("float32")

    @contextlib.contextmanager
    def ctx(name):
        log.add(name)
        yield

    torch.no_grad = lambda: ctx("no_grad")
    torch.inference_mode = lambda: ctx("inference_mode")

    def tensor(rows, device):
        log.add("torch.tensor", device, len(rows), len(rows[0]))
        return FT(rows, log, device)

    torch.tensor = tensor
    torch.sigmoid = lambda t: t._new([1 / (1 + math.exp(-x)) for x in t.rows])
    norm = lambda t, p, dim: t._new([[x / math.sqrt(sum(v * v for v in row)) for x in row] for row in t.rows])  # noqa: E731
    torch.nn = types.SimpleNamespace(functional=types.SimpleNamespace(normalize=norm))

    def gpu(name):
        def call(fn, value=None):
            def inner(*args):
                log.add(f"torch.{name}.{fn}", *args)
                return value
            return inner
        return types.SimpleNamespace(memory_reserved=call("memory_reserved", reserved),
                                     memory_allocated=call("memory_allocated", 0),
                                     empty_cache=call("empty_cache"),
                                     driver_allocated_memory=call("driver_allocated_memory", reserved),
                                     current_allocated_memory=call("current_allocated_memory", 0),
                                     set_per_process_memory_fraction=call("set_per_process_memory_fraction"))
    torch.cuda, torch.mps = gpu("cuda"), gpu("mps")

    transformers = types.ModuleType("transformers")

    def loader(kind, causal=None):
        def from_pretrained(folder, **kwargs):
            shown = {k: str(v) if isinstance(v, DType) else v for k, v in sorted(kwargs.items())}
            log.add(f"{kind}.from_pretrained", Path(folder).name, json.dumps(shown, sort_keys=True))
            name = Path(folder).name
            return Tok(log, name) if causal is None else Model(log, name, causal)
        return types.SimpleNamespace(from_pretrained=from_pretrained)

    transformers.AutoTokenizer = loader("AutoTokenizer")
    transformers.AutoModel = loader("AutoModel", False)
    transformers.AutoModelForCausalLM = loader("AutoModelForCausalLM", True)
    return torch, transformers


def load(path=SERVER):
    spec = importlib.util.spec_from_file_location(f"nsf_memory_server_{abs(hash(str(path)))}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def record(monkeypatch, path, device, **options) -> list:
    """Every call of the device and the libraries while the models load, embed and rerank, in order."""
    log = Log()
    torch, transformers = stand_ins(log)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    server = load(path)
    lines = []
    models = server.Models("/m/qwen3-embedding-0.6b", "/m/qwen3-reranker-0.6b", max_len=2048, device=device,
                           log=lines.append, **options)
    log.add("--- calls")
    vectors, tokens = models.embed(["a short text", "a somewhat longer text to embed here"])
    log.add("embed", json.dumps(vectors), tokens)
    scores, tokens = models.rerank("query: ", ["one", "two words", "three words here"])
    log.add("rerank", json.dumps(scores), tokens)
    log.add("loaded", lines[-1].split(" in ")[0], lines[-1].rsplit(" on ", 1)[-1])
    return list(log)


# ---- the Spark's devices: what they did before MS-20, call for call --------------------------------------------------

def test_the_golden_was_recorded_from_the_frozen_file_or_is_recorded_on_purpose(monkeypatch):
    source = Path(os.environ.get("NSF_DEVICE_CALLS_FROM") or SERVER)
    if os.environ.get("NSF_FREEZE_RECORD") == "1" and os.environ.get("NSF_DEVICE_CALLS_FROM"):
        data = {"recorded_from_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "devices": {device: record(monkeypatch, source, device) for device in ("cuda", "cpu")}}
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
        pytest.fail(f"recorded {GOLDEN.relative_to(ROOT)} from {source}: review it, then run again without "
                    "NSF_FREEZE_RECORD")
    frozen = json.loads((ROOT / "tests" / "machine" / "spark" / "freeze.json").read_text(encoding="utf-8"))
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert golden["recorded_from_sha256"] == "af3e92fbdf4f77216d137fa154bc9bb5de951bbb825090b4a31637881c4a403e"
    assert frozen["files"]["deploy/memory/server.py"]["by"] == "MS-20"       # the freeze names the change


@pytest.mark.parametrize("device", ["cuda", "cpu"])
def test_on_the_sparks_devices_the_models_make_the_calls_they_made_before(monkeypatch, device):
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))["devices"][device]
    assert record(monkeypatch, SERVER, device) == golden


def test_the_spark_device_calls_cover_loading_the_turns_and_the_cache_release(monkeypatch):
    calls = json.loads(GOLDEN.read_text(encoding="utf-8"))["devices"]["cuda"]
    kinds = {call[0] for call in calls}
    assert {"AutoModel.from_pretrained", "AutoModelForCausalLM.from_pretrained", "param.data", "model.to",
            "torch.tensor", "forward", "torch.cuda.memory_reserved", "torch.cuda.empty_cache"} <= kinds
    loads = [json.loads(c[2]) for c in calls if c[0].endswith("from_pretrained") and c[0] != "AutoTokenizer"
             ".from_pretrained"]
    assert all(load["dtype"] == "torch.bfloat16" and "attn_implementation" not in load for load in loads)
    assert not any(call[0].startswith("torch.mps") for call in calls)


# ---- a Mac's device ------------------------------------------------------------------------------------------------

def test_on_apples_gpu_the_models_load_in_bfloat16_and_give_back_its_cache(monkeypatch):
    calls = record(monkeypatch, SERVER, "mps")
    loads = [json.loads(c[2]) for c in calls if c[0] in ("AutoModel.from_pretrained",
                                                         "AutoModelForCausalLM.from_pretrained")]
    assert [load["dtype"] for load in loads] == ["torch.bfloat16"] * 2
    assert all("attn_implementation" not in load for load in loads)
    assert {c[2] for c in calls if c[0] == "param.data"} == {"mps"}
    assert ["torch.mps.empty_cache"] in calls and not any(c[0].startswith("torch.cuda") for c in calls)
    assert not any(c[0] == "torch.mps.set_per_process_memory_fraction" for c in calls)
    assert {c[2] for c in calls if c[0] == "forward"} == {"mps"}
    assert calls[-1] == ["loaded", "models loaded", "mps (bfloat16)"]


def test_the_attention_switch_the_precision_and_the_memory_fraction_reach_the_libraries(monkeypatch):
    calls = record(monkeypatch, SERVER, "mps", attn="eager", precision="float32", mps_fraction=0.25)
    loads = [json.loads(c[2]) for c in calls if c[0] in ("AutoModel.from_pretrained",
                                                         "AutoModelForCausalLM.from_pretrained")]
    assert [(load["attn_implementation"], load["dtype"]) for load in loads] == [("eager", "torch.float32")] * 2
    assert calls[0] == ["torch.mps.set_per_process_memory_fraction", 0.25]      # before anything is loaded
    assert calls[-1][-1] == "mps (float32)"


def test_the_scores_and_vectors_do_not_depend_on_the_device(monkeypatch):
    out = {device: [c for c in record(monkeypatch, SERVER, device) if c[0] in ("embed", "rerank")]
           for device in ("cuda", "mps", "cpu")}
    assert out["cuda"] == out["mps"] == out["cpu"]


def test_embedding_only_loads_no_reranker_and_warms_the_embedding_model_alone(monkeypatch):
    log = Log()
    torch, transformers = stand_ins(log)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    server = load()
    lines = []
    models = server.Models("/m/qwen3-embedding-0.6b", None, max_len=2048, device="mps", log=lines.append)
    assert not any("reranker" in c[1] for c in log if c[0].endswith("from_pretrained"))
    assert {c[1] for c in log if c[0] == "forward"} == {"qwen3-embedding-0.6b"}
    assert models.rerank_model is None and lines[-1].endswith("embedding only, no reranker")
    assert set(models.pad_ids) == {"embed"}


# ---- the command line ---------------------------------------------------------------------------------------------

def run_main(monkeypatch, tmp_path, *extra):
    """main() with the models and the listeners replaced: what it would load and open."""
    server = load()
    key = tmp_path / "api_key"
    key.write_text(KEY + "\n")
    seen = {}

    class Models:
        def __init__(self, embed, rerank, **kwargs):
            seen["models"] = (embed, rerank, kwargs)

    def serve(service, host, embed_port, rerank_port, stop, unix_dir=None, roles=None):
        seen["serve"] = {"roles": roles, "loaded": service.loaded, "batch": (server.BATCH_TOKENS,
                                                                           server.BATCH_SEQUENCES)}

    monkeypatch.setattr(server, "Models", Models)
    monkeypatch.setattr(server, "serve", serve)
    monkeypatch.setattr(server.signal, "signal", lambda *a: None)
    code = server.main(["--embed-model", "/m/e", "--rerank-model", "/m/r", "--embed-name", "e", "--rerank-name", "r",
                        "--key-file", str(key), "--unix-dir", str(tmp_path), *extra])
    return code, seen


def test_the_spark_command_line_loads_and_serves_as_before(monkeypatch, tmp_path, capsys):
    code, seen = run_main(monkeypatch, tmp_path)          # run.sh's own options: nothing of the Mac's
    assert code == 0
    embed, rerank, kwargs = seen["models"]
    assert (embed, rerank) == ("/m/e", "/m/r")
    assert kwargs.pop("log") and kwargs == {"max_len": 2048, "device": "cuda", "attn": None, "precision": None,
                                            "mps_fraction": None}
    assert seen["serve"] == {"roles": ("embed", "rerank"), "loaded": {}, "batch": (4096, 16)}


def test_the_macs_options_reach_the_models_and_the_service(monkeypatch, tmp_path, capsys):
    digest = "ab" * 32
    code, seen = run_main(monkeypatch, tmp_path, "--device", "mps", "--attn", "eager", "--dtype", "float32",
                          "--mps-memory-fraction", "0.2", "--batch-tokens", "2048", "--batch-sequences", "8",
                          "--loaded-digest", f"embed={digest}", "--embed-only")
    assert code == 0
    embed, rerank, kwargs = seen["models"]
    assert rerank is None and kwargs["device"] == "mps" and kwargs["attn"] == "eager"
    assert kwargs["precision"] == "float32" and kwargs["mps_fraction"] == 0.2
    assert seen["serve"] == {"roles": ("embed",), "loaded": {"embed": digest}, "batch": (2048, 8)}


@pytest.mark.parametrize("extra, said", [
    (("--mps-memory-fraction", "0.5"), "with --device mps"),
    (("--device", "mps", "--mps-memory-fraction", "1.5"), "at most 1"),
    (("--batch-tokens", "100"), "--batch-tokens must be between 256 and 4096"),
    (("--batch-sequences", "17"), "--batch-sequences must be between 1 and 16"),
    (("--loaded-digest", "embed=xyz"), "--loaded-digest wants"),
    (("--loaded-digest", "model=" + "a" * 64), "--loaded-digest wants"),
    (("--loaded-digest", "embed=" + "a" * 64, "--loaded-digest", "embed=" + "b" * 64), "once per role"),
])
def test_the_new_options_out_of_bounds_are_refused_in_words(monkeypatch, tmp_path, extra, said):
    with pytest.raises(SystemExit) as refused:
        run_main(monkeypatch, tmp_path, *extra)
    assert said in str(refused.value)


# ---- X5's header and the embedding-only listener ------------------------------------------------------------------

class Fake:
    def embed(self, texts):
        return [[1.0, 0.0] for _ in texts], len(texts)


def serving(tmp_path, roles, loaded):
    server = load()
    service = server.Service(Fake(), KEY, NAMES, max_len=64, log=lambda m: None, loaded=loaded)
    stop = threading.Event()
    folder = tmp_path / "s"
    folder.mkdir(mode=0o700)
    thread = threading.Thread(target=server.serve, args=(service, "127.0.0.1", 0, 0, stop),
                              kwargs={"unix_dir": str(folder), "roles": roles}, daemon=True)
    thread.start()
    return server, folder, stop, thread


def health(path):
    import socket
    sock = socket.socket(socket.AF_UNIX)
    sock.settimeout(10)
    for _ in range(200):
        try:
            sock.connect(path)
            break
        except OSError:
            threading.Event().wait(0.02)
    sock.sendall(b"GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n")
    data = b""
    while b"\r\n\r\n" not in data:
        data += sock.recv(4096)
    sock.close()
    return data.decode()


def test_health_carries_the_launchers_digest_for_its_own_role_only(tmp_path):
    digest = "cd" * 32
    server, folder, stop, thread = serving(tmp_path, ("embed", "rerank"), {"embed": digest})
    try:
        assert f"X-NSF-Loaded-Sha256: {digest}" in health(str(folder / "embed.sock"))
        assert "X-NSF-Loaded-Sha256" not in health(str(folder / "rerank.sock"))
    finally:
        stop.set()
        thread.join(10)


def test_embedding_only_opens_no_reranker_socket(tmp_path):
    server, folder, stop, thread = serving(tmp_path, ("embed",), {})
    try:
        assert "200 OK" in health(str(folder / "embed.sock"))
        assert "X-NSF-Loaded-Sha256" not in health(str(folder / "embed.sock"))
        assert sorted(p.name for p in folder.iterdir()) == ["embed.sock"]
    finally:
        stop.set()
        thread.join(10)
