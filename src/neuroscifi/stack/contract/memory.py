"""The memory models' rows (M1-M5), as inference/gateway.py (embed, rerank) and webcortex/semantic.py use them. M1
and M2 read a reply as Gateway.embed and Gateway.rerank parse it (one item per text, each index once), and are
stricter in one point each, stated in rows.json's `differs`."""
from __future__ import annotations

import math

from . import client
from .client import Result

TEXTS = ["Lake Baikal is the deepest lake on Earth.", "The violin has four strings."]
QUESTION = "How deep is Lake Baikal?"
RELEVANT = "Lake Baikal is 1642 metres deep at its deepest point."
UNRELATED = "The violin has four strings."


def _json(reply):
    try:
        return reply.json()
    except ValueError:
        return None


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _index(item, default, count, taken) -> int | None:
    index = item.get("index", default) if isinstance(item, dict) else None
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < count or taken[index] is not None:
        return None
    return index


def check_m1(ctx) -> Result:
    reply = ctx.post("/v1/embeddings", {"model": ctx.served(), "input": list(TEXTS), "encoding_format": "float"})
    body = _json(reply)
    shape = client.shape(body) if isinstance(body, dict) else {}
    if reply.status != 200:
        return Result("fail", client.gave("asking for vectors", reply.status), shape)
    items = body.get("data") if isinstance(body, dict) else None
    if not isinstance(items, list) or len(items) != len(TEXTS):
        return Result("fail", f"the reply holds {len(items) if isinstance(items, list) else 0} vectors for "
                              f"{len(TEXTS)} texts", shape)
    vectors = [None] * len(TEXTS)
    for position, item in enumerate(items):                       # as Gateway.embed: index, else the position
        index = _index(item, position, len(TEXTS), vectors)
        vector = item.get("embedding") if isinstance(item, dict) else None
        if index is None:
            return Result("fail", "the reply does not give each text its vector once (a wrong or repeated index)",
                          shape)
        if not isinstance(vector, list) or not vector or not all(_number(x) for x in vector):
            return Result("fail", "a vector is not a list of numbers", shape)
        vectors[index] = vector
    if len({len(v) for v in vectors}) != 1:
        return Result("fail", "the vectors have different lengths", shape)
    if any(not any(x != 0 for x in v) for v in vectors):
        return Result("fail", "a vector is all zeros", shape)
    return Result("pass", f"{len(vectors[0])} numbers a vector", shape)


def check_m2(ctx) -> Result:
    from ...webcortex import semantic
    query, documents = semantic._pair(semantic.SemanticConfig(), QUESTION, [RELEVANT, UNRELATED])
    reply = ctx.post("/v1/rerank", {"model": ctx.served(), "query": query, "documents": documents})
    body = _json(reply)
    shape = client.shape(body) if isinstance(body, dict) else {}
    if reply.status != 200:
        return Result("fail", client.gave("asking for scores", reply.status), shape)
    items = body.get("results") if isinstance(body, dict) else None
    if not isinstance(items, list) or len(items) != len(documents):
        return Result("fail", f"the reply holds {len(items) if isinstance(items, list) else 0} scores for "
                              f"{len(documents)} texts", shape)
    scores = [None] * len(documents)
    for item in items:                                            # as Gateway.rerank: each index once
        index = _index(item, None, len(documents), scores)
        if index is None or not _number(item.get("relevance_score")):
            return Result("fail", "the reply does not score each text once (a wrong or repeated index, or a score "
                                  "that is not a number)", shape)
        scores[index] = float(item["relevance_score"])
    if not all(0.0 <= s <= 1.0 for s in scores):
        return Result("fail", "a score is outside 0 to 1", shape)
    if scores[0] <= scores[1]:
        return Result("fail", "the unrelated text scored at least as high as the relevant one", shape)
    ctx.saved["M2"] = scores
    return Result("pass", "", shape)


def check_m3(ctx) -> Result:
    reply = ctx.get("/v1/models")
    body = _json(reply)
    shape = client.shape(body) if isinstance(body, dict) else {}
    if reply.status != 200:
        return Result("fail", client.gave("asking for the list of models (/v1/models)", reply.status), shape)
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, list) or not any(isinstance(m, dict) and isinstance(m.get("id"), str) and m["id"]
                                             for m in data):
        return Result("fail", "the service's list of models (/v1/models) is empty", shape)
    return Result("pass", "", shape)


def check_m4(ctx) -> Result:
    status = ctx.health.status
    return Result("pass") if status == 200 else Result("fail", client.gave("the health check (/health)", status))


def check_m5(ctx) -> Result:
    from ...webcortex import semantic
    relevant, unrelated = ctx.saved["M2"]
    cfg = semantic.SemanticConfig()
    if relevant < cfg.pair_floor:
        return Result("fail", f"the relevant text scored {relevant:.2f}, under {cfg.pair_floor:g}")
    if unrelated >= cfg.floor:
        return Result("fail", f"the unrelated text scored {unrelated:.3f}, not under {cfg.floor:g}")
    return Result("pass")


CHECKS = {"M1": check_m1, "M2": check_m2, "M3": check_m3, "M4": check_m4, "M5": check_m5}
