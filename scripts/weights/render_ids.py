#!/usr/bin/env python3
"""The token ids of the product's 40 contract conversations (src/neuroscifi/stack/contract/conversations.json) as
Hugging Face transformers renders them with a model folder's own tokenizer and chat template: the X6 reference of a
model that has no recorded one (the tiny model of MS-24t: transformers is the renderer the Spark's vLLM uses).

    <converter env>/bin/python -I render_ids.py --tokenizer FOLDER --out FILE

Writes {"transformers": version, "conversations": {id: [ids]}}; run in the conversion's environment (it holds
transformers 4.57.6 and nothing of the caller's), offline."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

CONVERSATIONS = Path(__file__).resolve().parents[2] / "src" / "neuroscifi" / "stack" / "contract" / "conversations.json"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--tokenizer", type=Path, required=True, help="the folder with the tokenizer files")
    ap.add_argument("--out", type=Path, required=True, help="the JSON file to write (must not exist)")
    a = ap.parse_args(argv)
    os.environ["HF_HUB_OFFLINE"] = os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import transformers
    tok = transformers.AutoTokenizer.from_pretrained(str(a.tokenizer), local_files_only=True)
    out = {}
    for conversation in json.loads(CONVERSATIONS.read_text(encoding="utf-8"))["conversations"]:
        asked = conversation["tokenize"]
        ids = tok.apply_chat_template(asked["messages"], tools=asked.get("tools"), tokenize=True,
                                      add_generation_prompt=asked["add_generation_prompt"])
        ids = ids["input_ids"] if hasattr(ids, "keys") else ids
        out[conversation["id"]] = [int(i) for i in ids]
    with open(a.out, "x", encoding="utf-8") as fh:
        json.dump({"transformers": transformers.__version__, "conversations": out}, fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
