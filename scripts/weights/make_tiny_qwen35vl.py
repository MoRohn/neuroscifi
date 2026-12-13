#!/usr/bin/env python3
"""A tiny model of the Mac's vision model's architecture (package mac-vision), for runs on machines that cannot hold
the real one (GitHub's macOS runner has 7 GB of memory and 14 GB of disk).

It is Holo-3.1-9B's own architecture (`Qwen3_5ForConditionalGeneration`: a language part of gated delta-net layers
with a full-attention layer every fourth, an output-gated attention, interleaved multimodal rotary positions; and a
vision encoder of 16-pixel patches merged 2 x 2 into the language part's width) at a small size, with RANDOM weights
from a fixed seed, and Holo's REAL tokenizer, chat template and image preprocessing settings: the files of the pinned
repository (the catalog's `holo-3.1-9b`, each checked against its sha256). It is converted by the SAME pinned
converter, environment and command shape as the real files (llama.cpp v1.1.1's convert_hf_to_gguf.py;
stack.weights.conversion_argv with the catalog's recipes): the language part to an 8-bit file (Q8_0, --no-mtp) and the
image part to a 16-bit file (F16, --mmproj), so:
  - llama-server loads the architecture and its image part, takes a PNG, and holds an answer to a JSON schema with
    its grammar on the runner before any Mac Studio exists (random weights still produce structure under a grammar);
  - the sha256 of both files is pinned (tiny_qwen35vl.json): a conversion on another machine (macOS against Linux)
    that gives another file shows the converter is not reproducible there, which D3's rule depends on.

    make_tiny_qwen35vl.py --work DIR --source LLAMA_CPP_TREE --python CONVERTER_PYTHON [--check] [--record FILE]

DIR gets DIR/holo-3.1-9b/ (the converter reads the source folder's name, as for the real files: config, tokenizer
files, model.safetensors) and the two files the catalog names. The tokenizer files are downloaded from Hugging Face at
the pinned revision, or read from --tokenizer-from FOLDER; either way checked by sha256. --check compares the
safetensors and both files' sha256 with the pins and exits 1 when one differs. The standard library and numpy only
(numpy from the converter's environment)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import time
import urllib.request

HERE = Path(__file__).resolve().parent
PIN = HERE / "tiny_qwen35vl.json"
SOURCE = "holo-3.1-9b"                   # the catalog's entry, and the folder's name (the converter reads it)
TEXT, PROJECTOR = "holo-3.1-9b-q8_0", "holo-3.1-9b-mmproj-f16"     # the catalog's recipes the files are made by
TOKENIZER_FILES = ("chat_template.jinja", "merges.txt", "preprocessor_config.json", "tokenizer.json",
                   "tokenizer_config.json", "video_preprocessor_config.json", "vocab.json")
STD = 0.02
_ONES = re.compile(r"(?:norm\d?|layernorm)\.weight$")


def pin() -> dict:
    return json.loads(PIN.read_text(encoding="utf-8"))


def config(spec) -> dict:
    """Holo-3.1-9B's config.json with the sizes of `spec`: every other field is the real one's."""
    t, v = spec["text"], spec["vision"]
    layers = ["full_attention" if (i + 1) % t["full_attention_interval"] == 0 else "linear_attention"
              for i in range(t["num_hidden_layers"])]
    rope = {"mrope_interleaved": True, "mrope_section": t["mrope_section"], "partial_rotary_factor": 0.25,
            "rope_theta": 10000000, "rope_type": "default"}
    return {"architectures": ["Qwen3_5ForConditionalGeneration"], "dtype": "float32", "image_token_id": 248056,
            "model_type": "qwen3_5",
            "text_config": {"attention_bias": False, "attention_dropout": 0.0, "attn_output_gate": True,
                            "bos_token_id": None, "dtype": "float32", "eos_token_id": 248044,
                            "full_attention_interval": t["full_attention_interval"], "head_dim": t["head_dim"],
                            "hidden_act": "silu", "hidden_size": t["hidden_size"], "initializer_range": STD,
                            "intermediate_size": t["intermediate_size"], "layer_types": layers,
                            "linear_conv_kernel_dim": 4, "linear_key_head_dim": t["linear_key_head_dim"],
                            "linear_num_key_heads": t["linear_num_key_heads"],
                            "linear_num_value_heads": t["linear_num_value_heads"],
                            "linear_value_head_dim": t["linear_value_head_dim"], "mamba_ssm_dtype": "float32",
                            "max_position_embeddings": 262144, "mlp_only_layers": [], "model_type": "qwen3_5_text",
                            "num_attention_heads": t["num_attention_heads"], "num_hidden_layers": t["num_hidden_layers"],
                            "num_key_value_heads": t["num_key_value_heads"], "pad_token_id": None,
                            "partial_rotary_factor": 0.25, "rms_norm_eps": 1e-06, "rope_parameters": rope,
                            "router_aux_loss_coef": 0.001, "tie_word_embeddings": False, "use_cache": True,
                            "vocab_size": t["vocab_size"]},
            "tie_word_embeddings": False, "transformers_version": "5.6.2", "video_token_id": 248057,
            "vision_config": {"deepstack_visual_indexes": [], "depth": v["depth"], "dtype": "float32",
                              "hidden_act": "gelu_pytorch_tanh", "hidden_size": v["hidden_size"], "in_channels": 3,
                              "initializer_range": STD, "intermediate_size": v["intermediate_size"],
                              "model_type": "qwen3_5_vision", "num_heads": v["num_heads"],
                              "num_position_embeddings": v["num_position_embeddings"],
                              "out_hidden_size": t["hidden_size"], "patch_size": 16, "spatial_merge_size": 2,
                              "temporal_patch_size": 2},
            "vision_end_token_id": 248054, "vision_start_token_id": 248053}


def tensors(spec) -> list[tuple[str, tuple]]:
    """(name, shape) of every tensor, in the order they are written (the real checkpoint's names)."""
    t, v = spec["text"], spec["vision"]
    h, hd, n = t["hidden_size"], t["head_dim"], t["vocab_size"]
    q, kv, inter = t["num_attention_heads"] * hd, t["num_key_value_heads"] * hd, t["intermediate_size"]
    keys = t["linear_num_key_heads"] * t["linear_key_head_dim"]
    values = t["linear_num_value_heads"] * t["linear_value_head_dim"]
    heads = t["linear_num_value_heads"]
    out = [("model.language_model.embed_tokens.weight", (n, h))]
    for i in range(t["num_hidden_layers"]):
        p = f"model.language_model.layers.{i}."
        out += [(p + "input_layernorm.weight", (h,)), (p + "post_attention_layernorm.weight", (h,))]
        if (i + 1) % t["full_attention_interval"] == 0:
            out += [(p + "self_attn.q_proj.weight", (2 * q, h)), (p + "self_attn.k_proj.weight", (kv, h)),
                    (p + "self_attn.v_proj.weight", (kv, h)), (p + "self_attn.o_proj.weight", (h, q)),
                    (p + "self_attn.q_norm.weight", (hd,)), (p + "self_attn.k_norm.weight", (hd,))]
        else:
            out += [(p + "linear_attn.A_log", (heads,)), (p + "linear_attn.dt_bias", (heads,)),
                    (p + "linear_attn.conv1d.weight", (2 * keys + values, 1, 4)),
                    (p + "linear_attn.in_proj_qkv.weight", (2 * keys + values, h)),
                    (p + "linear_attn.in_proj_z.weight", (values, h)),
                    (p + "linear_attn.in_proj_a.weight", (heads, h)), (p + "linear_attn.in_proj_b.weight", (heads, h)),
                    (p + "linear_attn.norm.weight", (t["linear_value_head_dim"],)),
                    (p + "linear_attn.out_proj.weight", (h, values))]
        out += [(p + "mlp.gate_proj.weight", (inter, h)), (p + "mlp.up_proj.weight", (inter, h)),
                (p + "mlp.down_proj.weight", (h, inter))]
    out.append(("model.language_model.norm.weight", (h,)))
    vh, vi = v["hidden_size"], v["intermediate_size"]
    out += [("model.visual.patch_embed.proj.weight", (vh, 3, 2, 16, 16)), ("model.visual.patch_embed.proj.bias", (vh,)),
            ("model.visual.pos_embed.weight", (v["num_position_embeddings"], vh))]
    for i in range(v["depth"]):
        p = f"model.visual.blocks.{i}."
        out += [(p + "norm1.weight", (vh,)), (p + "norm1.bias", (vh,)), (p + "norm2.weight", (vh,)),
                (p + "norm2.bias", (vh,)), (p + "attn.qkv.weight", (3 * vh, vh)), (p + "attn.qkv.bias", (3 * vh,)),
                (p + "attn.proj.weight", (vh, vh)), (p + "attn.proj.bias", (vh,)),
                (p + "mlp.linear_fc1.weight", (vi, vh)), (p + "mlp.linear_fc1.bias", (vi,)),
                (p + "mlp.linear_fc2.weight", (vh, vi)), (p + "mlp.linear_fc2.bias", (vh,))]
    merged = 4 * vh
    out += [("model.visual.merger.norm.weight", (vh,)), ("model.visual.merger.norm.bias", (vh,)),
            ("model.visual.merger.linear_fc1.weight", (merged, merged)), ("model.visual.merger.linear_fc1.bias", (merged,)),
            ("model.visual.merger.linear_fc2.weight", (h, merged)), ("model.visual.merger.linear_fc2.bias", (h,)),
            ("lm_head.weight", (n, h))]
    return out


def write_safetensors(path, spec, seed) -> str:
    """The random checkpoint (one file, bfloat16): norm weights are ones, biases zeros, every other weight N(0, 0.02)
    from numpy's PCG64 with `seed`, drawn tensor by tensor in tensors()' order. Returns its sha256."""
    import numpy as np
    from make_tiny_qwen3moe import bf16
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
            if _ONES.search(name):
                data = bf16(np.ones(shape, dtype=np.float32)).tobytes()
            elif name.endswith(".bias"):
                data = bf16(np.zeros(shape, dtype=np.float32)).tobytes()
            else:
                data = bf16(rng.standard_normal(shape, dtype=np.float32) * np.float32(STD)).tobytes()
            fh.write(data)
            digest.update(data)
    return digest.hexdigest()


def tokenizer_files(folder, *, given=None) -> None:
    """Holo's tokenizer, chat template and preprocessing files of the pinned revision into `folder`, from `given` or
    from Hugging Face, each checked against the catalog's sha256 (SystemExit when one differs)."""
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
            raise SystemExit(f"make_tiny_qwen35vl.py: {name} is not the pinned revision's (size or sha256)")
        target.write_bytes(data)


def convert(python, source_tree, folder, out, entry) -> list[str]:
    """The converter's command for `entry` (stack.weights.conversion_argv: the real files' recipe, options included),
    with the tiny model's model name."""
    from neuroscifi.stack import weights
    argv = weights.conversion_argv(entry, python=python, converter=Path(source_tree) / "convert_hf_to_gguf.py",
                                   source=folder, out=out)
    argv[argv.index("--model-name") + 1] = "Tiny-Qwen35VL-Random"
    done = subprocess.run(argv, cwd="/", stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "HOME": str(Path(folder).parent), "HF_HUB_OFFLINE": "1",
                               "TRANSFORMERS_OFFLINE": "1", "TMPDIR": str(Path(folder).parent),
                               "PYTHONDONTWRITEBYTECODE": "1"})
    if done.returncode != 0:
        raise SystemExit(f"make_tiny_qwen35vl.py: the converter gave exit status {done.returncode} for {entry}:\n"
                         + "\n".join(done.stderr.splitlines()[-20:]))
    return argv


def main(argv=None) -> int:
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(HERE.parents[1] / "src"))
    from make_tiny_qwen3moe import _sha256
    from neuroscifi.stack import weights
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--work", type=Path, required=True, help="the folder the model is made in (not a RAM disk)")
    ap.add_argument("--source", type=Path, required=True, help="the pinned llama.cpp source tree (its converter)")
    ap.add_argument("--python", type=Path, required=True, help="the converter environment's python")
    ap.add_argument("--tokenizer-from", type=Path, help="a folder holding the tokenizer files (checked by sha256)")
    ap.add_argument("--check", action="store_true", help="exit 1 when a sha256 differs from tiny_qwen35vl.json's")
    ap.add_argument("--record", type=Path, help="also write the record (JSON) to this file")
    a = ap.parse_args(argv)
    spec = pin()
    folder = a.work / SOURCE
    folder.mkdir(parents=True, exist_ok=True)
    tokenizer_files(folder, given=a.tokenizer_from)
    (folder / "config.json").write_text(json.dumps(config(spec["config"]), indent=2) + "\n", encoding="utf-8")
    began = time.monotonic()
    weights_sha = write_safetensors(folder / "model.safetensors", spec["config"], spec["seed"])
    record = {"format": "nsf-tiny-qwen35vl/1", "seed": spec["seed"], "safetensors_sha256": weights_sha, "files": {},
              "python": sys.version.split()[0], "platform": sys.platform}
    for entry in (TEXT, PROJECTOR):
        out = a.work / weights.converted(entry)["file"]
        out.unlink(missing_ok=True)
        command = convert(a.python, a.source, folder, out, entry)
        record["files"][entry] = {"path": out.name, "size": out.stat().st_size, "sha256": _sha256(out),
                                  "converter_command": [Path(command[3]).name, *command[4:]]}
    record["seconds"] = round(time.monotonic() - began, 1)
    print(json.dumps(record, indent=1))
    if a.record:
        a.record.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    if a.check:
        wrong = [what for what, mine, theirs in [
            ("the random checkpoint (safetensors)", weights_sha, spec["safetensors_sha256"]),
            *[(f"{entry}'s converted file ({key})", record["files"][entry][key], spec["files"][entry][key])
              for entry in (TEXT, PROJECTOR) for key in ("path", "size", "sha256")]] if mine != theirs]
        for what in wrong:
            print(f"make_tiny_qwen35vl.py: {what} differs from tiny_qwen35vl.json's pin", file=sys.stderr)
        return 1 if wrong else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
