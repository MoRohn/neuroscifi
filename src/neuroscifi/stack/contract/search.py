"""The search engine's rows (Q1-Q4), as webcortex/providers/searxng.py uses SearXNG. Q1 is the one request of the
probe that reaches the internet (SearXNG asks its engines); --offline skips it."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlencode

from . import client
from .client import Result

QUERY = "weather"                    # a fixed, harmless query


def _json(reply):
    try:
        return reply.json()
    except ValueError:
        return None


def _config(ctx):
    reply = ctx.get("/config", key=False)
    data = _json(reply)
    return reply, (data if isinstance(data, dict) else None)


def check_q1(ctx) -> Result:
    from ...webcortex.providers import searxng
    from ...webcortex.types import Query
    provider = searxng.SearXNGProvider(f"http://127.0.0.1:{ctx.port}")
    params = provider.params(Query(text=QUERY), {"categories": "general"}, None)
    reply = ctx.http.get("/search?" + urlencode(params), headers={"Accept": "application/json"},
                         deadline=ctx.deadline)
    data = _json(reply)
    shape = client.shape(data) if isinstance(data, dict) else {}
    if reply.status != 200:
        return Result("fail", client.gave("a search", reply.status), shape)
    if not isinstance(data, dict):                                # SearXNGProvider._get refuses it
        return Result("fail", "the search's reply is not readable (not a JSON object)", shape)
    results = data.get("results")
    if not isinstance(results, list):                            # stricter (rows.json `differs`)
        return Result("fail", "the search's reply holds no list of results", shape)
    if not isinstance(data.get("unresponsive_engines"), list):   # stricter (rows.json `differs`)
        return Result("fail", "the search's reply does not say which engines failed to answer (no list of "
                              "unresponsive engines), so the product cannot stop asking a failing engine", shape)
    usable = sum(1 for r in results if isinstance(r, dict) and isinstance(r.get("url"), str) and r["url"])
    return Result("pass", f"{usable} of {len(results)} results have a web address", shape)


def check_q2(ctx) -> Result:
    reply, data = _config(ctx)
    shape = client.shape(data) if data else {}
    if reply.status != 200:
        return Result("fail", client.gave("asking for the search engine's settings (/config)", reply.status), shape)
    engines = data.get("engines") if data else None
    if not isinstance(engines, list) or not engines:
        return Result("fail", "the search engine's settings (/config) list no engine to ask", shape)
    return Result("pass", "", shape)


def check_q3(ctx) -> Result:
    status = ctx.health.status
    return Result("pass") if status == 200 else Result("fail", client.gave("the health check (/healthz)", status))


def check_q4(ctx) -> Result:
    from ...webcortex.providers import searxng
    reply, data = _config(ctx)
    if reply.status != 200 or data is None:
        return Result("fail", client.gave("asking for the search engine's settings (/config)", reply.status))
    if data.get("version") != searxng.VERSION_TAG:
        return Result("fail", "the search engine reports another version than the pinned one")
    folder = Path(ctx.config_dir) if ctx.config_dir else searxng.default_config_dir()
    if not folder.is_dir():
        return Result("cannot_check", "the search engine's configuration folder is not on this computer")
    if not searxng.Container(config_dir=folder).honest():
        return Result("fail", "the search engine's patched files do not match their record")
    return Result("pass")


CHECKS = {"Q1": check_q1, "Q2": check_q2, "Q3": check_q3, "Q4": check_q4}
