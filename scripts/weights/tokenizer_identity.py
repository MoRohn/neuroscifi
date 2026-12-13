#!/usr/bin/env python3
"""Tokenizer identity of the Mac's 8-bit model file (package MS-23): whether the Mac reads text with the same tokens as
the DGX Spark. Two checks, each printing one JSON report and ending 0 when it holds, 1 when it does not, 2 when it
cannot be checked.

  tokenizer_identity.py files [--fp8 DIR --bf16 DIR]
      The tokenizer files of the Spark's FP8 checkpoint and of the BF16 weights the Mac converts, by the catalog's
      sha256 (stack/catalog.json pins every file of both revisions). A file whose pins differ is compared by content
      when both folders are given (each file checked against its pin first): merges.txt of the FP8 checkpoint starts
      with a "#version: 0.2" line the BF16 one lacks, which no tokenizer reads as a merge; any other difference fails.

  tokenizer_identity.py gguf FILE --tokenizer DIR
      The vocabulary a GGUF file carries (tokenizer.ggml.tokens, .merges, the special token ids) against the folder's
      tokenizer.json and tokenizer_config.json, by token id: every token of tokenizer.json (its vocabulary and added
      tokens) has the same id in the file, every other id of the file is padding, the merges are the same list in the
      same order, and the end-of-text and padding ids are the same tokens. Run on the tiny model in CI (MS-24t) and on
      the real file wherever it is made.

Standard library only (the GGUF header is read here, not by gguf-py), so it runs before any environment is made."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "src" / "neuroscifi" / "stack" / "catalog.json"
FP8, BF16 = "qwen3-30b-a3b-instruct-2507-fp8", "qwen3-30b-a3b-instruct-2507-bf16"
TOKENIZER_FILES = ("tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "generation_config.json")
HEADER = "#version:"            # a merges file's optional first line (tokenizers skips it)


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _pins(entry) -> dict:
    models = json.loads(CATALOG.read_text(encoding="utf-8"))["models"]
    return {f["path"]: f for f in models[entry]["files"]}


def _without_header(path) -> bytes:
    data = Path(path).read_bytes()
    if data.startswith(HEADER.encode()):
        data = data.split(b"\n", 1)[1] if b"\n" in data else b""
    return data


def check_files(fp8_dir=None, bf16_dir=None) -> dict:
    fp8, bf16 = _pins(FP8), _pins(BF16)
    rows, ok = [], True
    for name in TOKENIZER_FILES:
        a, b = fp8.get(name), bf16.get(name)
        if a is None or b is None:
            rows.append({"file": name, "status": "fail", "detail": "the catalog does not pin it in both entries"})
            ok = False
            continue
        if a["sha256"] == b["sha256"]:
            rows.append({"file": name, "status": "same", "sha256": a["sha256"]})
            continue
        if not (fp8_dir and bf16_dir):
            rows.append({"file": name, "status": "cannot_check", "detail": "the pins differ; give --fp8 and --bf16 to "
                                                                         "compare the contents"})
            ok = None if ok else ok
            continue
        pa, pb = Path(fp8_dir) / name, Path(bf16_dir) / name
        bad = [str(p) for p, pin in ((pa, a), (pb, b)) if not p.is_file() or _sha256(p) != pin["sha256"]]
        if bad:
            rows.append({"file": name, "status": "fail", "detail": f"not the catalog's file: {', '.join(bad)}"})
            ok = False
            continue
        if name == "merges.txt" and _without_header(pa) == _without_header(pb):
            rows.append({"file": name, "status": "same_merges", "detail": "the same merges; the files differ only by "
                         f"the optional {HEADER} first line, which is no merge", "fp8_sha256": a["sha256"],
                         "bf16_sha256": b["sha256"]})
            continue
        rows.append({"file": name, "status": "fail", "detail": "the contents differ"})
        ok = False
    return {"check": "files", "fp8": FP8, "bf16": BF16, "ok": ok, "files": rows}


# ---- a GGUF file's metadata ------------------------------------------------------------------------------------------

_SCALARS = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}
STRING, ARRAY = 8, 9


class _Reader:
    def __init__(self, fh):
        self.fh = fh

    def take(self, fmt):
        size = struct.calcsize(fmt)
        data = self.fh.read(size)
        if len(data) != size:
            raise ValueError("the GGUF file ends early")
        return struct.unpack(fmt, data)[0]

    def string(self) -> str:
        n = self.take("<Q")
        if n > 1 << 24:
            raise ValueError("a GGUF string is longer than any tokenizer's")
        return self.fh.read(n).decode("utf-8", "surrogateescape")

    def value(self, kind):
        if kind == STRING:
            return self.string()
        if kind == ARRAY:
            inner, n = self.take("<I"), self.take("<Q")
            if n > 1 << 24:
                raise ValueError("a GGUF array is longer than any tokenizer's")
            return [self.value(inner) for _ in range(n)]
        if kind not in _SCALARS:
            raise ValueError(f"a GGUF value of unknown type {kind}")
        return self.take(_SCALARS[kind])


def gguf_metadata(path) -> dict:
    """The key-value metadata of a GGUF file (version 2 or 3); the tensors are not read."""
    with open(path, "rb") as fh:
        r = _Reader(fh)
        if fh.read(4) != b"GGUF":
            raise ValueError("not a GGUF file")
        version = r.take("<I")
        if version not in (2, 3):
            raise ValueError(f"GGUF version {version} is not read here")
        r.take("<Q")                    # the tensor count
        count = r.take("<Q")
        out = {}
        for _ in range(count):
            key = r.string()
            out[key] = r.value(r.take("<I"))
        return out


def check_gguf(path, tokenizer_dir) -> dict:
    meta = gguf_metadata(path)
    folder = Path(tokenizer_dir)
    tok = json.loads((folder / "tokenizer.json").read_text(encoding="utf-8"))
    config = json.loads((folder / "tokenizer_config.json").read_text(encoding="utf-8"))
    tokens = meta.get("tokenizer.ggml.tokens")
    merges = meta.get("tokenizer.ggml.merges")
    problems = []
    if not isinstance(tokens, list) or not isinstance(merges, list):
        return {"check": "gguf", "file": str(path), "ok": None, "detail": "the file carries no vocabulary"}
    wanted = dict(tok["model"]["vocab"])
    for added in tok.get("added_tokens", []):
        wanted[added["content"]] = added["id"]
    for text, i in sorted(wanted.items(), key=lambda kv: kv[1]):
        if i >= len(tokens) or tokens[i] != text:
            problems.append(f"id {i} is {tokens[i]!r} in the file, {text!r} in tokenizer.json" if i < len(tokens)
                            else f"id {i} ({text!r}) is past the file's {len(tokens)} tokens")
            if len(problems) >= 5:
                break
    used = set(wanted.values())
    padding = [i for i in range(len(tokens)) if i not in used]
    unpadded = [i for i in padding if not (tokens[i].startswith("[PAD") and tokens[i].endswith("]"))]
    if unpadded:
        problems.append(f"{len(unpadded)} ids of the file are neither in tokenizer.json nor padding (first {unpadded[0]})")
    theirs = [m if isinstance(m, str) else " ".join(m) for m in tok["model"]["merges"]]
    if theirs != merges:
        first = next((i for i, (a, b) in enumerate(zip(theirs, merges)) if a != b), min(len(theirs), len(merges)))
        problems.append(f"the merges differ ({len(merges)} in the file, {len(theirs)} in tokenizer.json; first "
                        f"difference at {first})")
    specials = {}
    for key, name in (("eos_token", "tokenizer.ggml.eos_token_id"), ("pad_token", "tokenizer.ggml.padding_token_id")):
        text = config.get(key)
        text = text.get("content") if isinstance(text, dict) else text
        found = meta.get(name)
        specials[key] = {"text": text, "id_in_file": found}
        if text is not None and (found is None or found >= len(tokens) or tokens[found] != text):
            problems.append(f"the file's {name} ({found}) is not {text!r}")
    return {"check": "gguf", "file": str(path), "ok": not problems, "tokens": len(tokens),
            "tokenizer_json_tokens": len(wanted), "padding": len(padding), "merges": len(merges),
            "model": meta.get("tokenizer.ggml.model"), "pre": meta.get("tokenizer.ggml.pre"), "specials": specials,
            "problems": problems}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    sub = ap.add_subparsers(dest="what", required=True)
    f = sub.add_parser("files", help="the FP8 and BF16 tokenizer files, by the catalog's sha256")
    f.add_argument("--fp8", type=Path, help="a folder with the FP8 checkpoint's tokenizer files")
    f.add_argument("--bf16", type=Path, help="a folder with the BF16 weights' tokenizer files")
    g = sub.add_parser("gguf", help="a GGUF file's vocabulary against tokenizer.json, by token id")
    g.add_argument("file", type=Path)
    g.add_argument("--tokenizer", type=Path, required=True, help="the folder with tokenizer.json and "
                                                                 "tokenizer_config.json")
    a = ap.parse_args(argv)
    try:
        report = check_files(a.fp8, a.bf16) if a.what == "files" else check_gguf(a.file, a.tokenizer)
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"check": a.what, "ok": None, "detail": f"{type(error).__name__}: {error}"}))
        return 2
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0 if report["ok"] else 2 if report["ok"] is None else 1


if __name__ == "__main__":
    sys.exit(main())
