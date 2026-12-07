"""The 40 conversations of row X6 (src/neuroscifi/stack/contract/conversations.json), from what the product's own
callers put on the wire.

    python scripts/contract_conversations.py            print the JSON
    python scripts/contract_conversations.py --write    write it to src/neuroscifi/stack/contract/conversations.json

An in-process capture server (127.0.0.1, an ephemeral port) stands in for the model. A Gateway is built on it with a
key file in a temporary folder, and the real callers' own message builders and schemas run through the real
Gateway.chat and Gateway.structured: `nsf llm ask` (inference/cli.py _ask) with tools and without, the second round
of run_with_tools after a tool result (_tool_message), the memory-answer check, the pair check, the research answer
and its critique, the voice simplification, the Presence scene, the research-kind choice, the health probe, the
reflection and change-history summaries, and the schema repair. What reached the server is recorded: the messages,
the tools when sent, chat_template_kwargs when sent. The time is fixed, tool call ids are fixed, and no database is
used. The server is stopped and joined before the output is made.

After a change here or in a caller's prompt, the shipped file must be written again (tests/test_service_contract.py
says so), and the X6 reference must be recorded again on the reference machine (MS-00a).
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "neuroscifi" / "stack" / "contract" / "conversations.json"
NOW = 1_800_000_000.0                  # 2027-01-15, fixed
DAY = 86400.0

READ_QUESTIONS = ("What do I already know about the James Webb Space Telescope?",
                  "Look up what is remembered about Lake Baikal's depth.",
                  "Which version of NumPy did the last research find?",
                  "What do you know about the river Danube?",
                  "Is there anything known about the Rosetta mission?",
                  "Summarise what is stored about the violin's history.")
RESEARCH_QUESTIONS = ("Research when the next solar eclipse visible in Europe is.",
                      "Find out how tall the Burj Khalifa is.",
                      "Start a research task about the population of Iceland.",
                      "Look into what the Voyager probes measure today.")
PLAIN_QUESTIONS = ("What is the capital of Portugal?", "Explain in one sentence what a prime number is.",
                   "How many minutes are in a day?")


class _Capture(BaseHTTPRequestHandler):
    """The model's stand-in: lists one model, records every chat request and answers from the queue."""

    def log_message(self, *args):          # quiet
        return

    def _send(self, body: bytes, kind="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):                      # noqa: N802 - the base class's naming
        self._send(json.dumps({"object": "list", "data": [{"id": "capture", "object": "model",
                                                           "owned_by": "vllm"}]}).encode())

    def do_POST(self):                     # noqa: N802
        payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
        self.server.payloads.append(payload)
        reply = self.server.queue.pop(0) if self.server.queue else {"content": "Ready."}
        message = {"role": "assistant", "content": reply.get("content"), "tool_calls": reply.get("tool_calls") or []}
        finish = "tool_calls" if reply.get("tool_calls") else "stop"
        if not payload.get("stream"):
            self._send(json.dumps({"id": "c", "object": "chat.completion", "model": "capture",
                                   "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                                   "usage": {"prompt_tokens": 1, "completion_tokens": 1}}).encode())
            return
        chunks = [{"choices": [{"index": 0, "delta": {"content": reply.get("content") or ""}, "finish_reason": None}]},
                  {"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]}]
        body = "".join(f"data: {json.dumps(c | {'model': 'capture'})}\n\n" for c in chunks) + "data: [DONE]\n\n"
        self._send(body.encode(), "text/event-stream")


def _call(name, arguments) -> dict:
    return {"id": f"call-{name}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments, sort_keys=True)}}


def _report(question, statements) -> dict:
    """A research report of two sources and their findings, in the shape reasoning.bundle reads."""
    sources = [{"n": 1, "title": "Encyclopaedia entry", "domain": "example.org", "published_at": NOW - 40 * DAY,
                "retrieved_at": NOW - DAY, "kind": "web"},
               {"n": 2, "title": "Survey report", "domain": "example.net", "published_at": NOW - 90 * DAY,
                "retrieved_at": NOW - DAY, "kind": "web"}]
    findings = [{"statement": text, "citations": [n], "verification": {"state": "supported"},
                 "published_at": NOW - 40 * DAY} for n, text in enumerate(statements, 1)]
    return {"question": question, "as_of": NOW, "sources": sources, "findings": findings, "verdict": None}


def generate() -> dict:
    """The conversations, from a capture server this function starts, uses and stops."""
    from neuroscifi.inference import cli as inference_cli, config as iconfig, tools
    from neuroscifi.inference.gateway import Gateway
    from neuroscifi.presence import scene_spec
    from neuroscifi.stack.contract import render
    from neuroscifi.voice import bridge
    from neuroscifi.webcortex import consolidate, evolution, kind_choice, memory_gate, reasoning, reflection

    out = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Capture)
    server.daemon_threads = True
    server.payloads, server.queue = [], []
    thread = threading.Thread(target=server.serve_forever, name="contract-capture", daemon=True)
    thread.start()
    folder = tempfile.mkdtemp(prefix="nsf-capture-")
    key_path = Path(folder) / "api_key"
    try:
        key_path.write_text("capture-key\n", encoding="utf-8")
        os.chmod(key_path, 0o600)
        cfg = iconfig.InferenceConfig(base_url=f"http://127.0.0.1:{server.server_port}/v1", key_file=str(key_path),
                                      tools=True, max_retries=0)
        gw = Gateway(cfg, key=iconfig.read_key(cfg))

        def capture(kind, file, symbol, run, *, replies=(), pick=0):
            server.payloads.clear()
            server.queue[:] = list(replies)
            run()
            payload = server.payloads[pick]
            tokenize = {"messages": payload["messages"]}
            for name in ("tools", "chat_template_kwargs"):
                if name in payload:
                    tokenize[name] = payload[name]
            tokenize["add_generation_prompt"] = True
            number = sum(1 for c in out if c["kind"] == kind) + 1
            out.append({"id": f"{kind}-{number:02d}", "kind": kind, "source": {"file": file, "symbol": symbol},
                        "tokenize": tokenize, "sha256": render.digest(tokenize)})
            return payload

        ask_file = "src/neuroscifi/inference/cli.py"
        real_gateway = inference_cli._gateway
        inference_cli._gateway = lambda db, a: gw
        try:
            def ask(text, *, tools=False, research=False):
                args = SimpleNamespace(text=text, tools=tools, allow_research=research, stream=False)
                return lambda: inference_cli._ask(None, args, NOW)
            first = [capture("tools", ask_file, "_ask", ask(q, tools=True)) for q in READ_QUESTIONS]
            first += [capture("tools", ask_file, "_ask", ask(q, research=True)) for q in RESEARCH_QUESTIONS]
            for q in PLAIN_QUESTIONS:
                capture("plain", ask_file, "_ask", ask(q))
        finally:
            inference_cli._gateway = real_gateway

        # The second round of run_with_tools: the tool's result goes back as _tool_message. The handlers give what
        # the real ones give an individual without web knowledge (knowledge_query) or a newly queued task.
        results = {"knowledge_query": {"items": [], "note": "no web knowledge in this individual"},
                   "web_research": {"id": "0f2b7c1e-4d3a-4f6b-9a8c-2e1d0c9b8a7f", "status": "queued",
                                    "deduplicated": False}}

        def second(payload, granted):
            registry = tools.ToolRegistry([replace(t, handler=lambda args, ctx, n=t.name: results.get(n, {}))
                                           for t in tools.TOOLS], granted=granted)
            return lambda: tools.run_with_tools(gw, payload["messages"], registry, tools.Context(None, NOW),
                                                purpose="cli_ask")
        tools_file = "src/neuroscifi/inference/tools.py"
        for payload, question in zip(first[:6], READ_QUESTIONS):
            call = _call("knowledge_query", {"topic": question.rstrip("?.")[-60:].strip()})
            capture("tools", tools_file, "run_with_tools", second(payload, {tools.READ}),
                    replies=[{"content": None, "tool_calls": [call]}], pick=1)
        for payload, question in zip(first[6:], RESEARCH_QUESTIONS):
            call = _call("web_research", {"objective": question})
            capture("tools", tools_file, "run_with_tools", second(payload, {tools.READ, tools.SUBMIT}),
                    replies=[{"content": None, "tool_calls": [call]}], pick=1)

        # ---- structured output: the callers' own messages and schemas ----
        question, statement = "How deep is Lake Baikal?", "Lake Baikal is 1642 metres deep at its deepest point."
        capture("schema", "src/neuroscifi/webcortex/memory_gate.py", "confirm",
                lambda: memory_gate.confirm(None, None, question, [{"id": "k1", "statement": statement}], gateway=gw),
                replies=[{"content": '{"answers": true}'}])
        judge, _ = consolidate._pair_judge(None, gateway=gw)
        capture("schema", "src/neuroscifi/webcortex/consolidate.py", "_pair_judge",
                lambda: judge("The Danube is 2850 km long.", "The Danube runs for 1770 miles."),
                replies=[{"content": '{"same_property": true}'}])
        reports = [_report("How deep is Lake Baikal?", ["Lake Baikal is 1642 metres deep.",
                                                        "Lake Baikal holds about a fifth of the fresh surface water "
                                                        "on Earth."]),
                   _report("When was the Rosetta mission launched?", ["Rosetta was launched on 2 March 2004.",
                                                                      "Rosetta reached its comet in 2014."])]
        for report in reports:
            b = reasoning.bundle(report, report["question"])
            accepted = [{"text": f"{c['text']}", "citations": c["sources"], "claims": [c["id"]]} for c in b["claims"]]
            capture("schema", "src/neuroscifi/webcortex/reasoning.py", "_critique",
                    lambda b=b, accepted=accepted: reasoning._critique(gw, b, accepted),
                    replies=[{"content": '{"issues": [], "gaps": []}'}])
        for report in reports:
            capture("schema", "src/neuroscifi/webcortex/reasoning.py", "apply",
                    lambda report=report: reasoning.apply(None, json.loads(json.dumps(report)), None,
                                                          question=report["question"], now=NOW, gateway=gw),
                    replies=[{"content": '{"sentences": [], "gaps": []}'}])
        real_gateway_for = reasoning.gateway_for
        reasoning.gateway_for = lambda db, services, task_id=None: gw
        try:
            capture("schema", "src/neuroscifi/voice/bridge.py", "Bridge._simplify_with_model",
                    lambda: bridge.Bridge._simplify_with_model(None, None, {"id": "t1", "objective": question},
                                                               json.loads(json.dumps(reports[0]))))
        finally:
            reasoning.gateway_for = real_gateway_for
        capture("schema", "src/neuroscifi/presence/scene_spec.py", "propose",
                lambda: scene_spec.propose(None, None, "rising tide", gateway=gw))
        for objective, facts in (("Is coffee bad for the heart?", {"remembered": 2, "stale": 0, "disputed": 1,
                                                                    "answered": False, "two_sides": False,
                                                                    "asked_before": False}),
                                 ("What time is sunset in Lisbon today?", {"remembered": 0, "stale": 0,
                                                                           "disputed": 0, "answered": False,
                                                                           "two_sides": False,
                                                                           "asked_before": False})):
            capture("schema", "src/neuroscifi/webcortex/kind_choice.py", "decide",
                    lambda objective=objective, facts=facts: kind_choice.decide(
                        gw, objective, facts, {"mode": "quick_lookup", "why": {}}, timeout=5.0))

        # ---- plain: no tools, no schema ----
        capture("plain", "src/neuroscifi/inference/gateway.py", "Gateway.health", lambda: gw.health(probe=True))
        for lines in (["Three research tasks finished.", "One source was unreachable twice."],
                      ["A claim about Lake Baikal was confirmed by a second source."]):
            section = {name: [] for name in reflection.SECTIONS}
            section["learned"] = [{"text": line, "refs": []} for line in lines]
            capture("plain", "src/neuroscifi/webcortex/reflection.py", "_summary",
                    lambda section=section: reflection._summary(None, {"id": 1, "report": section}, NOW, gw))
        for key, events in (("lake baikal depth", [("2026-11-02", "first", "Lake Baikal is 1642 metres deep."),
                                                   ("2026-12-01", "evidence", "A second source agrees.")]),
                            ("numpy version", [("2026-10-10", "first", "NumPy 2.3 is the latest release."),
                                               ("2026-11-20", "superseded", "NumPy 2.4 is the latest release.")])):
            result = {"subjects": [{"key": key, "timeline": [{"date": d, "kind": k, "text": t}
                                                             for d, k, t in events]}],
                      "summary": {"text": "template"}}
            capture("plain", "src/neuroscifi/webcortex/evolution.py", "_phrase",
                    lambda result=result: evolution._phrase(None, result, gw))
        not_json = {"content": "Yes, the fact answers the question."}
        capture("plain", "src/neuroscifi/inference/gateway.py", "Gateway.structured",
                lambda: memory_gate.confirm(None, None, question, [{"id": "k1", "statement": statement}],
                                            gateway=gw), replies=[not_json, not_json], pick=1)
        capture("plain", "src/neuroscifi/inference/gateway.py", "Gateway.structured",
                lambda: judge("Mount Etna is 3357 m high.", "Etna rises 11014 feet."),
                replies=[{"content": "Both state its height."}, not_json], pick=1)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
        key_path.unlink(missing_ok=True)
        os.rmdir(folder)
    order = ("tools", "schema", "plain")
    return {"format": "nsf-contract-conversations/1", "generated_by": "scripts/contract_conversations.py",
            "conversations": sorted(out, key=lambda c: (order.index(c["kind"]), c["id"]))}


def text(data) -> str:
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help=f"write {OUT.relative_to(ROOT)}")
    a = parser.parse_args(argv)
    out = text(generate())
    if a.write:
        OUT.write_text(out, encoding="utf-8")
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
