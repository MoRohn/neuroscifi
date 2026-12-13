#!/usr/bin/env python3
"""A tiny model of the Mac's language model's architecture (package MS-24t), for runs on machines that cannot hold the
real one (GitHub's macOS runner has 7 GB of memory and 14 GB of disk).

It is Qwen3-30B-A3B-Instruct-2507's own architecture (`qwen3_moe`: experts, a router, q/k norms, grouped-query
attention) at a small size, with RANDOM weights from a fixed seed, and Qwen's REAL tokenizer and chat template: the
tokenizer files of the pinned 16-bit repository (the catalog's `qwen3-30b-a3b-instruct-2507-bf16`, each checked
against its sha256). It is converted to an 8-bit GGUF file (Q8_0) by the SAME pinned converter, environment and
command shape as the real file (llama.cpp v1.1.1's convert_hf_to_gguf.py; stack.weights.conversion_argv), so:
  - the GGUF holds Qwen's vocabulary and template exactly as the real file will (tokenizer_identity.py checks it);
  - llama-server loads the architecture, renders the template, parses hermes tool calls and enforces a schema grammar
    on the runner before any Mac Studio exists (random weights still produce structure under a grammar);
  - the sha256 of the file is pinned (tiny_qwen3moe.json): a conversion on another machine (macOS against Linux) that
    gives another file shows the converter is not reproducible there, which is what D3's "a later conversion must
    produce the same hash" depends on.

    make_tiny_qwen3moe.py --work DIR --source LLAMA_CPP_TREE --python CONVERTER_PYTHON [--check] [--record FILE]

DIR gets DIR/tiny-qwen3moe/ (config, tokenizer files, model.safetensors) and DIR/tiny-qwen3moe-q8_0.gguf. The
tokenizer files are downloaded from Hugging Face at the pinned revision, or read from --tokenizer-from FOLDER; either
way checked by sha256. --check compares the safetensors and GGUF sha256 with the pins in tiny_qwen3moe.json and exits
1 when one differs. The standard library and numpy only (numpy from the converter's environment: run this script with
that environment's python, or any python that has numpy 2.2)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import time
import urllib.request

HERE = Path(__file__).resolve().parent
PIN = HERE / "tiny_qwen3moe.json"
FOLDER = "tiny-qwen3moe"                 # the converter derives metadata from the folder's name: always this one
OUT = "tiny-qwen3moe-q8_0.gguf"
SOURCE = "qwen3-30b-a3b-instruct-2507-bf16"
TOKENIZER_FILES = ("generation_config.json", "merges.txt", "tokenizer.json", "tokenizer_config.json", "vocab.json")
SEED = 20261212
STD = 0.02


def pin() -> dict:
    return json.loads(PIN.read_text(encoding="utf-8"))


def config(spec) -> dict:
    """Qwen3-30B-A3B-Instruct-2507's config.json with the sizes of `spec`: every other field is the real one's."""
    return {"architectures": ["Qwen3MoeForCausalLM"], "attention_bias": False, "attention_dropout": 0.0,
            "bos_token_id": 151643, "decoder_sparse_step": 1, "eos_token_id": 151645, "head_dim": spec["head_dim"],
            "hidden_act": "silu", "hidden_size": spec["hidden_size"], "initializer_range": STD,
            "intermediate_size": spec["intermediate_size"], "max_position_embeddings": 262144,
            "max_window_layers": spec["num_hidden_layers"], "mlp_only_layers": [], "model_type": "qwen3_moe",
            "moe_intermediate_size": spec["moe_intermediate_size"], "norm_topk_prob": True,
            "num_attention_heads": spec["num_attention_heads"], "num_experts": spec["num_experts"],
            "num_experts_per_tok": spec["num_experts_per_tok"], "num_hidden_layers": spec["num_hidden_layers"],
            "num_key_value_heads": spec["num_key_value_heads"], "output_router_logits": False,
            "rms_norm_eps": 1e-06, "rope_scaling": None, "rope_theta": 10000000, "router_aux_loss_coef": 0.001,
            "sliding_window": None, "tie_word_embeddings": False, "torch_dtype": "bfloat16",
            "transformers_version": "4.51.0", "use_cache": True, "use_sliding_window": False,
            "vocab_size": spec["vocab_size"]}


def tensors(spec) -> list[tuple[str, tuple]]:
    """(name, shape) of every tensor, in the order they are written (the real checkpoint's names)."""
    h, hd, v = spec["hidden_size"], spec["head_dim"], spec["vocab_size"]
    q, kv, e, m = spec["num_attention_heads"] * hd, spec["num_key_value_heads"] * hd, spec["num_experts"], \
        spec["moe_intermediate_size"]
    out = [("model.embed_tokens.weight", (v, h))]
    for i in range(spec["num_hidden_layers"]):
        p = f"model.layers.{i}."
        out += [(p + "input_layernorm.weight", (h,)), (p + "post_attention_layernorm.weight", (h,)),
                (p + "self_attn.q_proj.weight", (q, h)), (p + "self_attn.k_proj.weight", (kv, h)),
                (p + "self_attn.v_proj.weight", (kv, h)), (p + "self_attn.o_proj.weight", (h, q)),
                (p + "self_attn.q_norm.weight", (hd,)), (p + "self_attn.k_norm.weight", (hd,)),
                (p + "mlp.gate.weight", (e, h))]
        for x in range(e):
            out += [(p + f"mlp.experts.{x}.gate_proj.weight", (m, h)), (p + f"mlp.experts.{x}.up_proj.weight", (m, h)),
                    (p + f"mlp.experts.{x}.down_proj.weight", (h, m))]
    return out + [("model.norm.weight", (h,)), ("lm_head.weight", (v, h))]


def bf16(values):
    """float32 -> bfloat16 bits, rounded to nearest even (what torch's .to(torch.bfloat16) does)."""
    import numpy as np
    bits = values.astype(np.float32).view(np.uint32)
    return ((bits + np.uint32(0x7FFF) + ((bits >> np.uint32(16)) & np.uint32(1))) >> np.uint32(16)).astype("<u2")


def write_safetensors(path, spec, seed) -> str:
    """The random checkpoint (one file, bfloat16): norms are ones, every other weight N(0, 0.02) from numpy's PCG64
    with `seed`, drawn tensor by tensor in tensors()' order. Returns its sha256."""
    import numpy as np
    rng = np.random.Generator(np.random.PCG64(seed))
    names = tensors(spec)
    header, offset = {}, 0
    for name, shape in names:
        size = 2 * int(np.prod(shape))
        header[name] = {"dtype": "BF16", "shape": list(shape), "data_offsets": [offset, offset + size]}
        offset += size
    header["__metadata__"] = {"format": "pt"}
    head = json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    head += b" " * (-len(head) % 8)
    digest = hashlib.sha256()
    with open(path, "wb") as fh:
        for part in (struct.pack("<Q", len(head)), head):
            fh.write(part)
            digest.update(part)
        for name, shape in names:
            if name.endswith("norm.weight"):
                data = bf16(np.ones(shape, dtype=np.float32)).tobytes()
            else:
                data = bf16(rng.standard_normal(shape, dtype=np.float32) * np.float32(STD)).tobytes()
            fh.write(data)
            digest.update(data)
    return digest.hexdigest()


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tokenizer_files(folder, *, given=None) -> None:
    """Qwen's tokenizer files of the pinned 16-bit revision into `folder`, from `given` or from Hugging Face, each
    checked against the catalog's sha256 (SystemExit when one differs)."""
    sys.path.insert(0, str(HERE.parents[1] / "src"))
    from neuroscifi.stack import weights
    entry = weights.catalog()[SOURCE]
    lines = {f["path"]: f for f in entry["files"]}
    for name in TOKENIZER_FILES:
        target = Path(folder) / name
        if given:
            data = (Path(given) / name).read_bytes()
        else:
            request = urllib.request.Request(weights.url(entry, name), headers={"User-Agent": weights.USER_AGENT})
            with urllib.request.urlopen(request, timeout=60) as answer:
                data = answer.read(lines[name]["size"] + 1)
        if len(data) != lines[name]["size"] or hashlib.sha256(data).hexdigest() != lines[name]["sha256"]:
            raise SystemExit(f"make_tiny_qwen3moe.py: {name} is not the pinned revision's (size or sha256)")
        target.write_bytes(data)


def convert(python, source_tree, folder, out) -> list[str]:
    """The converter's command: the shape stack.weights.conversion_argv gives the real file, with the tiny model's
    folder and name."""
    argv = [str(python), "-E", "-s", str(Path(source_tree) / "convert_hf_to_gguf.py"), str(folder), "--outfile",
            str(out), "--outtype", "q8_0", "--model-name", "Tiny-Qwen3MoE-Random"]
    done = subprocess.run(argv, cwd="/", stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "HOME": str(Path(folder).parent), "HF_HUB_OFFLINE": "1",
                               "TRANSFORMERS_OFFLINE": "1", "TMPDIR": str(Path(folder).parent)})
    if done.returncode != 0:
        raise SystemExit(f"make_tiny_qwen3moe.py: the converter gave exit status {done.returncode}:\n"
                         + "\n".join(done.stderr.splitlines()[-20:]))
    return argv


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--work", type=Path, required=True, help="the folder the model is made in (not a RAM disk)")
    ap.add_argument("--source", type=Path, required=True, help="the pinned llama.cpp source tree (its converter)")
    ap.add_argument("--python", type=Path, required=True, help="the converter environment's python")
    ap.add_argument("--tokenizer-from", type=Path, help="a folder holding the tokenizer files (checked by sha256)")
    ap.add_argument("--check", action="store_true", help="exit 1 when a sha256 differs from tiny_qwen3moe.json's")
    ap.add_argument("--record", type=Path, help="also write the record (JSON) to this file")
    a = ap.parse_args(argv)
    spec = pin()
    folder = a.work / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    out = a.work / OUT
    tokenizer_files(folder, given=a.tokenizer_from)
    (folder / "config.json").write_text(json.dumps(config(spec["config"]), indent=2) + "\n", encoding="utf-8")
    began = time.monotonic()
    weights_sha = write_safetensors(folder / "model.safetensors", spec["config"], spec["seed"])
    out.unlink(missing_ok=True)
    command = convert(a.python, a.source, folder, out)
    record = {"format": "nsf-tiny-qwen3moe/1", "seed": spec["seed"], "safetensors_sha256": weights_sha,
              "gguf": {"path": OUT, "size": out.stat().st_size, "sha256": _sha256(out)},
              "converter_command": [Path(command[3]).name, *command[4:]], "seconds": round(time.monotonic() - began, 1),
              "python": sys.version.split()[0], "platform": sys.platform}
    print(json.dumps(record, indent=1))
    if a.record:
        a.record.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    if a.check:
        wrong = [what for what, mine, theirs in (
            ("the random checkpoint (safetensors)", weights_sha, spec["safetensors_sha256"]),
            ("the converted file (GGUF)", record["gguf"]["sha256"], spec["gguf"]["sha256"]),
            ("the converted file's size", record["gguf"]["size"], spec["gguf"]["size"])) if mine != theirs]
        for what in wrong:
            print(f"make_tiny_qwen3moe.py: {what} differs from tiny_qwen3moe.json's pin", file=sys.stderr)
        return 1 if wrong else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
