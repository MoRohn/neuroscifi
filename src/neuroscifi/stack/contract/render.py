"""X6: the model renders the product's own conversations as the reference machine does.

The 40 conversations (conversations.json, written by scripts/contract_conversations.py from what Gateway.chat and
Gateway.structured put on the wire) are sent to the server's /tokenize (vLLM renders a conversation there; llama-server,
which answers an empty list, renders it with /apply-template and tokenizes the text), and the sha256 of each list of token ids is
compared with the reference recorded on the reference machine (reference/<served model id>.json, recorded by
MS-00a). Every conversation's count and digests are listed in the report (`tokenize`), so a reference can be
recorded from it (reference() turns that list into the reference's form).

To explain a difference, not only see it, each item also holds `blocks`: a short digest of every block of
BLOCK token ids. When the reference holds blocks too, the first block that differs is found and its ids, as this
service gave them, are kept in `first_difference` ({"token": its first position, "ids": [...]}); the reference
machine gives its own ids for the same positions by tokenizing the same shipped conversation (`conversation_sha256`
pins its text). Token ids of the shipped conversations are numbers for fixed text written into the package: they
hold no secret and nothing of the owner's. The rendered text itself is not stored (some conversations are tens of
kilobytes; 40 of them would swell every report), only what reproduces it.
"""
from __future__ import annotations

import hashlib
from importlib import resources
import json
import re

from .client import Result

FORMAT = "nsf-contract-conversations/1"
REFERENCE_FORMAT = "nsf-contract-reference/1"
BLOCK = 64
MAX_BLOCKS = 2048            # 131072 ids; a real conversation is a few thousand. Past it: blocks_total says so
RECORDED = ("count", "ids_sha256", "conversation_sha256", "blocks", "blocks_total")
_SERVED = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def canonical(value) -> bytes:
    """The canonical JSON of a value: sorted keys, no spaces, UTF-8."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def blocks(tokens) -> list[str]:
    """The first 16 hex digits of the digest of each BLOCK ids (the last block may be shorter), for at most
    MAX_BLOCKS blocks."""
    return [digest(tokens[i:i + BLOCK])[:16] for i in range(0, min(len(tokens), MAX_BLOCKS * BLOCK), BLOCK)]


def first_difference(mine, theirs) -> int | None:
    """The index of the first block that differs between two lists of block digests (a missing block counts)."""
    for i in range(max(len(mine), len(theirs))):
        if i >= len(mine) or i >= len(theirs) or mine[i] != theirs[i]:
            return i
    return None


def reference(tokenize, model, source) -> dict:
    """A reference/<served model id>.json document from a report's `tokenize` list (MS-00a): `source` is
    {"machine", "date", "commit", "command"} of the recording."""
    return {"format": REFERENCE_FORMAT, "source": dict(source), "model": model,
            "conversations": {item["conversation"]: {k: item[k] for k in RECORDED if k in item}
                              for item in tokenize}}


def conversations() -> list[dict]:
    """The shipped conversations, in order (ValueError when the file breaks its format)."""
    data = json.loads(resources.files("neuroscifi.stack.contract").joinpath("conversations.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("conversations"), list):
        raise ValueError("conversations.json is not in the nsf-contract-conversations/1 format")
    return data["conversations"]


def packaged_reference(served: str) -> dict | None:
    """The reference recorded for a served model id, or None when none ships."""
    if not _SERVED.fullmatch(served or ""):
        return None
    item = resources.files("neuroscifi.stack.contract").joinpath("reference", f"{served}.json")
    try:
        if not item.is_file():
            return None
        data = json.loads(item.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("conversations"), dict) else None


def _templated(ctx, conversation):
    """The token ids of a conversation rendered by the runtime's /apply-template, then tokenized as text with special
    tokens read as such (llama-server); a Result when the runtime cannot."""
    if conversation.get("add_generation_prompt") is False:     # /apply-template always adds the assistant's turn
        return Result("cannot_check", "a conversation without the assistant's turn cannot be rendered through "
                                      "/apply-template")
    body = {k: v for k, v in conversation.items() if k != "add_generation_prompt"}
    reply = ctx.post("/apply-template", body)
    if 400 <= reply.status < 500:
        return Result("cannot_check", f"the service renders no conversation through /tokenize or /apply-template "
                                      f"(HTTP {reply.status})")
    if reply.status != 200:
        return Result("fail", f"/apply-template answered HTTP {reply.status}")
    try:
        prompt = reply.json().get("prompt")
    except (ValueError, AttributeError):
        prompt = None
    if not isinstance(prompt, str) or not prompt:
        return Result("fail", "/apply-template did not answer the rendered conversation")
    reply = ctx.post("/tokenize", {"content": prompt, "add_special": False, "parse_special": True})
    if reply.status != 200:
        return Result("fail", f"/tokenize answered HTTP {reply.status} for the rendered conversation")
    try:
        return reply.json().get("tokens")
    except (ValueError, AttributeError):
        return None


def check_x6(ctx) -> Result:
    served = ctx.served()
    reference = packaged_reference(served) if ctx.reference is None else ctx.reference.get(served)
    recorded = (reference or {}).get("conversations") or {}
    found = []
    for conversation in conversations():
        reply = ctx.post("/tokenize", {"model": served} | conversation["tokenize"])
        if 400 <= reply.status < 500:
            return Result("cannot_check", f"the service does not render conversations through /tokenize "
                                          f"(HTTP {reply.status})")
        if reply.status != 200:
            return Result("fail", f"/tokenize answered HTTP {reply.status}")
        try:
            tokens = reply.json().get("tokens")
        except (ValueError, AttributeError):
            tokens = None
        if tokens == []:
            # llama-server's /tokenize reads text only and answers [] for a conversation: it renders a conversation
            # with /apply-template, whose text its /tokenize then reads with the template's special tokens (DESIGN
            # §6.1). A conversation of the product never renders to nothing, so [] is never taken as its rendering.
            tokens = _templated(ctx, conversation["tokenize"])
            if isinstance(tokens, Result):
                return tokens
        if not isinstance(tokens, list) or not all(isinstance(t, int) and not isinstance(t, bool) for t in tokens):
            return Result("fail", "/tokenize did not answer a list of token ids")
        item = {"conversation": conversation["id"], "count": len(tokens), "ids_sha256": digest(tokens),
                "conversation_sha256": conversation["sha256"], "blocks": blocks(tokens)}
        if len(tokens) > MAX_BLOCKS * BLOCK:                    # the record says the cap cut it
            item["blocks_total"] = -(-len(tokens) // BLOCK)
        known = recorded.get(conversation["id"])
        if isinstance(known, dict) and known.get("conversation_sha256") == item["conversation_sha256"] \
                and known.get("ids_sha256") != item["ids_sha256"] and isinstance(known.get("blocks"), list):
            at = first_difference(item["blocks"], known["blocks"])
            if at is not None:
                item["first_difference"] = {"token": at * BLOCK, "ids": tokens[at * BLOCK:(at + 1) * BLOCK]}
        ctx.tokenize.append(item)
        found.append(item)
    if reference is None:
        return Result("cannot_check", "no reference is recorded for this model")
    differ, unsure = 0, []
    for item in found:
        known = recorded.get(item["conversation"])
        if not isinstance(known, dict):
            unsure.append("the reference lacks a conversation")
        elif known.get("conversation_sha256") != item["conversation_sha256"]:
            unsure.append("the conversation changed since the reference was recorded")
        elif known.get("ids_sha256") != item["ids_sha256"]:
            differ += 1
    if differ:
        return Result("fail", f"{differ} of {len(found)} conversations render differently from the reference")
    if unsure:
        return Result("cannot_check", f"{unsure[0]} ({len(unsure)} of {len(found)} conversations)")
    return Result("pass", f"{len(found)} conversations render as on the reference machine")


CHECKS = {"X6": check_x6}
