"""The answer model's rows (L1-L12) and X3, as inference/gateway.py uses the service. Each request is the smallest
that shows the shape: a few tokens, temperature 0. The request of each row is built in one place; with random weights
(the tiny test model of MS-24t, `random_weights`) L4 and L5 ask their structure of the runtime's grammar."""
from __future__ import annotations

import json
import time

from . import client
from .client import Result

HEALTH_PROBE = "Reply with the single word: ready"      # Gateway.health(probe=True)
L4_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["colour"],
             "properties": {"colour": {"type": "string", "enum": ["blue", "grey"]}}}
L4_PROMPT = "On a clear day at noon, is the sky blue or grey? Answer in one word."
L5_PROMPT = "Use knowledge_query to look up the James Webb Space Telescope."
CHAT = "/v1/chat/completions"
X3_TOKENS = 512          # long enough to be seen running before the probe hangs up
RANDOM_OPENING = "<tool_call>\n"      # random weights: the opening of a hermes tool call, given (L5)
RANDOM_TOKENS = 320                   # random weights: room for a schema's longest string (knowledge_query: 200)


def _chat(ctx, **extra) -> dict:
    return {"model": ctx.served(), "messages": [{"role": "user", "content": HEALTH_PROBE}], "max_tokens": 8,
            "temperature": 0, "stream": False} | extra


def _stream_chat(ctx, **extra) -> dict:
    return _chat(ctx, stream=True, stream_options={"include_usage": True}) | extra


def _tool_specs() -> list[dict]:
    from ...inference import tools
    return [tool.spec() for tool in tools.TOOLS]


def _l5_payload(ctx, stream) -> dict:
    """The tools offered as Gateway.chat offers them (tool_choice auto). With random weights (the tiny test model,
    MS-24t) nothing would ever choose a tool, so the call is required of the runtime instead: tool_choice names
    knowledge_query (the one-function form of "required"), one call, and the answer is opened with the hermes tag a
    real model writes itself (`<tool_call>` and its newline, as the last assistant message the runtime continues).
    The runtime's own grammar then holds the call to the tool's schema, and its own parser must turn it into
    tool_calls: what the row checks."""
    extra = {"stream": True, "stream_options": {"include_usage": True}} if stream else {}
    payload = {"model": ctx.served(), "messages": [{"role": "user", "content": L5_PROMPT}], "max_tokens": 64,
               "temperature": 0, "stream": bool(stream), "tools": _tool_specs(), "tool_choice": "auto"} | extra
    if ctx.random_weights:
        payload |= {"messages": [{"role": "user", "content": L5_PROMPT},
                                 {"role": "assistant", "content": RANDOM_OPENING}],
                    "tool_choice": {"type": "function", "function": {"name": "knowledge_query"}},
                    "parallel_tool_calls": False, "max_tokens": RANDOM_TOKENS}
    return payload


def _json(reply):
    try:
        return reply.json()
    except ValueError:
        return None


def _choice(body):
    try:
        choice = body["choices"][0]
        return choice if isinstance(choice, dict) else None
    except (TypeError, KeyError, IndexError):
        return None


def _status(reply, shape=None, what="the request") -> Result:
    return Result("fail", client.gave(what, reply.status), shape or {})


def _read_sse(opened):
    """(chunks, done): the JSON chunks of an event stream and whether `data: [DONE]` was its last data line."""
    chunks, done = [], False
    for line in opened.lines():
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            done = True
            continue
        done = False
        try:
            chunks.append(json.loads(data))
        except ValueError:
            chunks.append(None)
    return chunks, done


def check_l1(ctx) -> Result:
    reply = ctx.get("/v1/models")
    body = _json(reply)
    shape = client.shape(body) if isinstance(body, dict) else {}
    if reply.status != 200:
        return _status(reply, shape, "asking for the list of models (/v1/models)")
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, list) or not data:
        return Result("fail", "the service's list of models (/v1/models) is empty", shape)
    if not all(isinstance(m, dict) and isinstance(m.get("id"), str) and m["id"] for m in data):
        return Result("fail", "the service's list of models (/v1/models) has an entry without a name", shape)
    return Result("pass", "", shape)


def check_l2(ctx) -> Result:
    reply = ctx.post(CHAT, _chat(ctx))
    body = _json(reply)
    shape = client.shape(body) if isinstance(body, dict) else {}
    if reply.status != 200:
        return _status(reply, shape)
    choice = _choice(body)
    message = choice.get("message") if choice else None
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        return Result("fail", "the answer holds no text", shape)
    if not isinstance(choice.get("finish_reason"), str) or not choice["finish_reason"]:
        return Result("fail", "the answer does not say why it stopped (its finish_reason is missing)", shape)
    ctx.saved["L2"] = body
    return Result("pass", "", shape)


def check_l8(ctx) -> Result:
    body = ctx.saved.get("L2") or {}
    usage = body.get("usage")
    shape = {"usage": client.shape(usage)} if isinstance(usage, dict) else {}
    if not isinstance(usage, dict):
        return Result("fail", "the answer does not say how many words (tokens) it used (no usage)", shape)
    for name in ("prompt_tokens", "completion_tokens"):
        value = usage.get(name)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return Result("fail", f"the answer's count of words (tokens) lacks a whole number {name}", shape)
    details = usage.get("prompt_tokens_details")
    cached = isinstance(details, dict) and isinstance(details.get("cached_tokens"), int)
    return Result("pass", "" if cached else "the answer does not say how many prompt tokens came from the cache",
                  shape)


def check_l3(ctx) -> Result:
    opened = ctx.stream(CHAT, _stream_chat(ctx))
    try:
        if opened.status != 200:
            return Result("fail", client.gave("asking for a streamed answer", opened.status))
        chunks, done = _read_sse(opened)
    finally:
        opened.close()
    shape = client.shape(next((c for c in chunks if isinstance(c, dict)), {}))
    if any(c is None or not isinstance(c, dict) for c in chunks):
        return Result("fail", "a piece of the streamed answer is not readable (not a JSON object)", shape)
    content = finish = False
    for chunk in chunks:
        for choice in chunk.get("choices") or []:
            delta = choice.get("delta") if isinstance(choice, dict) else None
            if isinstance(delta, dict) and isinstance(delta.get("content"), str) and delta["content"]:
                content = True
            if isinstance(choice, dict) and choice.get("finish_reason"):
                finish = True
    for ok, missing in ((content, "carries no text"),
                        (finish, "does not say why it stopped (its finish_reason is missing)"),
                        (done, "does not end with the closing line the client waits for (data: [DONE])")):
        if not ok:
            return Result("fail", f"the streamed answer {missing}", shape)
    return Result("pass", "", shape)


def check_l4(ctx) -> Result:
    from ...inference.gateway import parse_json
    from ...inference.jsonschema import validate
    fmt = {"type": "json_schema", "json_schema": {"name": "nsf_contract_l4", "schema": L4_SCHEMA, "strict": True}}
    payload = _chat(ctx, messages=[{"role": "user", "content": L4_PROMPT}], max_tokens=32, response_format=fmt)
    if ctx.random_weights:              # the grammar allows some white space, which random weights may spend
        payload["max_tokens"] = RANDOM_TOKENS
    reply = ctx.post(CHAT, payload)
    body = _json(reply)
    shape = client.shape(body) if isinstance(body, dict) else {}
    if reply.status != 200:
        return _status(reply, shape)
    choice = _choice(body)
    content = (choice.get("message") or {}).get("content") if choice else None
    try:
        value = parse_json(content) if isinstance(content, str) else None
    except (ValueError, TypeError):
        value = None
    if value is None:
        return Result("fail", "the answer is not the JSON the request asked for", shape)
    if validate(value, L4_SCHEMA):
        return Result("fail", "the answer's JSON does not keep to the form (schema) the request gave", shape)
    return Result("pass", "", shape)


def _tool_call_ok(calls, content):
    from ...inference import tools
    from ...inference.jsonschema import validate
    if isinstance(content, str) and "<tool_call>" in content:
        return "the request to use a tool came back as plain text in the answer, which the client cannot act on"
    if not calls:
        return "the answer does not ask to use a tool"
    fn = calls[0].get("function") if isinstance(calls[0], dict) else None
    known = {tool.name: tool for tool in tools.TOOLS}
    if not isinstance(fn, dict) or fn.get("name") not in known:
        return "the answer asks for a tool that was not offered"
    try:
        args = json.loads(fn.get("arguments") or "")
    except (TypeError, ValueError):
        return "the tool's arguments are not readable (not JSON)"
    if not isinstance(args, dict) or validate(args, known[fn["name"]].parameters):
        return "the tool's arguments do not keep to the tool's form (schema)"
    return None


def check_l5(ctx) -> Result:
    reply = ctx.post(CHAT, _l5_payload(ctx, False))
    body = _json(reply)
    shape = client.shape(body) if isinstance(body, dict) else {}
    if reply.status != 200:
        return _status(reply, shape, "offering the tools")
    message = (_choice(body) or {}).get("message")
    message = message if isinstance(message, dict) else {}
    calls = message.get("tool_calls") if isinstance(message.get("tool_calls"), list) else []
    wrong = _tool_call_ok(calls, message.get("content"))
    if wrong:
        return Result("fail", wrong, shape)
    opened = ctx.stream(CHAT, _l5_payload(ctx, True))
    try:
        if opened.status != 200:
            return Result("fail", client.gave("offering the tools in a streamed answer", opened.status), shape)
        chunks, _ = _read_sse(opened)
    finally:
        opened.close()
    text, slots = "", {}
    for chunk in chunks:
        for choice in (chunk or {}).get("choices") or [] if isinstance(chunk, dict) else []:
            delta = choice.get("delta") if isinstance(choice, dict) else None
            if not isinstance(delta, dict):
                continue
            text += delta.get("content") if isinstance(delta.get("content"), str) else ""
            for part in delta.get("tool_calls") or []:
                if not isinstance(part, dict):
                    continue
                slot = slots.setdefault(part.get("index", 0), {"function": {"name": "", "arguments": ""}})
                fn = part.get("function") if isinstance(part.get("function"), dict) else {}
                slot["function"]["name"] += fn.get("name") or ""
                slot["function"]["arguments"] += fn.get("arguments") or ""
    wrong = _tool_call_ok([slots[i] for i in sorted(slots, key=str)], text)
    if wrong:
        return Result("fail", f"in a streamed answer: {wrong}", shape)
    return Result("pass", "", shape)


def check_l6(ctx) -> Result:
    reply = ctx.post(CHAT, _chat(ctx, chat_template_kwargs={"enable_thinking": False}))
    return Result("pass") if reply.status == 200 else _status(reply, what="a request with thinking turned off")


def check_l7(ctx) -> Result:
    reply = ctx.post(CHAT, _chat(ctx, priority=10))
    if reply.status != 200:
        return _status(reply, what="a request with priority 10")
    wrong = ctx.post(CHAT, _chat(ctx, priority="x"))
    if wrong.status not in (400, 422):
        return Result("fail", f"a priority that is not a number gave code {wrong.status} instead of a refusal (400), "
                              "so the service may not read priorities at all")
    return Result("pass")


def check_l9(ctx) -> Result:
    if not ctx.key:
        return Result("fail", ctx.key_problem or "the model's key file is missing or empty")
    reply = ctx.http.get("/v1/models", headers={"Authorization": f"Bearer {ctx.key}"}, deadline=ctx.deadline)
    if reply.status in (401, 403):
        return Result("fail", client.KEY_REFUSED)
    return Result("pass")


def check_l10(ctx) -> Result:
    opened = ctx.stream(CHAT, _stream_chat(ctx, max_tokens=64))
    try:
        if opened.status != 200:
            return Result("fail", client.gave("asking for a streamed answer", opened.status))
        next(iter(opened.lines()), None)
    finally:
        opened.close()
    window = ctx.limits.l10_window
    limit = time.monotonic() + window
    budget_first = ctx.deadline < limit             # the run's budget ends before the window: not this row's fault
    ctx.deadline = min(ctx.deadline, limit)
    try:
        reply = ctx.post(CHAT, _chat(ctx))
    except client.NoAnswer:
        if budget_first:
            raise                                       # the runner reports it as the budget running out
        return Result("fail", f"the next request was not answered within {window:g} s after a client went away")
    return Result("pass") if reply.status == 200 else _status(reply, what="the next request after a client went "
                                                                          "away")


def check_l11(ctx) -> Result:
    status = ctx.health.status
    return Result("pass") if status == 200 else Result("fail", client.gave("the health check (/health)", status))


def _metric_names(reply) -> set:
    from ...resources import monitor
    return set(monitor.prometheus(reply.body.decode("utf-8", "replace")))


def check_l12(ctx) -> Result:
    from ...resources import monitor
    reply = ctx.get("/metrics", key=False)
    if reply.status != 200:
        return _status(reply, what="asking for the service's figures (/metrics)")
    names = _metric_names(reply)
    wanted = {"vllm:num_requests_running", "vllm:num_requests_waiting", "vllm:kv_cache_usage_perc",
              "vllm:request_success_total", "process_start_time_seconds"}
    wanted |= {name for _, name in monitor.VLLM_COUNTERS}
    wanted |= {name + suffix for _, name in monitor.VLLM_STAGES for suffix in ("_sum", "_count")}
    missing = sorted(wanted - names)
    if missing:
        return Result("fail", f"the service's figures (/metrics) lack {len(missing)} of the {len(wanted)} that "
                              "nsf resources reads")
    return Result("pass")


def _running(ctx):
    from ...resources import monitor
    reply = ctx.get("/metrics", key=False)
    samples = monitor.prometheus(reply.body.decode("utf-8", "replace")) if reply.status == 200 else {}
    rows = samples.get("vllm:num_requests_running")
    return None if not rows else sum(value for _, value in rows)


def check_x3(ctx) -> Result:
    """Open a long streamed answer, see it counted as running, hang up, and see the count come back down. A request
    never seen counted proves nothing: cannot_check, not pass."""
    before = _running(ctx)
    if before is None:
        return Result("cannot_check", "the service does not report how many requests it is working on "
                                      "(vllm:num_requests_running)")
    window, poll = ctx.limits.x3_window, ctx.limits.poll
    opened = ctx.stream(CHAT, _stream_chat(ctx, max_tokens=X3_TOKENS))
    seen = False
    try:
        if opened.status != 200:
            return Result("fail", client.gave("asking for a streamed answer", opened.status))
        next(iter(opened.lines()), None)
        for _ in range(max(1, int(window / poll))):
            now = _running(ctx)
            if now is not None and now > before:
                seen = True
                break
            time.sleep(poll)
    finally:
        opened.close()
    if not seen:
        return Result("cannot_check", "the service never counted the test request as running, so whether it stops "
                                      "it cannot be seen")
    for _ in range(max(1, int(window / poll))):
        now = _running(ctx)
        if now is not None and now <= before:
            return Result("pass")
        time.sleep(poll)
    return Result("fail", f"the model kept working on a request for {window:g} s after its client went away (its "
                          "count of running requests stayed up)")


CHECKS = {"L1": check_l1, "L2": check_l2, "L3": check_l3, "L4": check_l4, "L5": check_l5, "L6": check_l6,
          "L7": check_l7, "L8": check_l8, "L9": check_l9, "L10": check_l10, "L11": check_l11, "L12": check_l12,
          "X3": check_x3}
