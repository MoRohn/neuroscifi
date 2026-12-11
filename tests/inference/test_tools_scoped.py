"""The widened tool registry (scoped grants, hooks, a stop check and a round budget): a caller that uses none of them
sees exactly the old outcomes, and a caller that uses them can refuse, predict, verify and stop."""
import json
from types import SimpleNamespace

from neuroscifi.inference import tools
from neuroscifi.inference.gateway import ChatResult

PARAMS = {"type": "object", "additionalProperties": False, "required": ["path"],
          "properties": {"path": {"type": "string", "maxLength": 100}}}


def call(name, arguments, cid="c1"):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": arguments}}


class Script:
    """A scripted gateway: each chat call answers the next reply; the requests are kept."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def chat(self, messages, *, purpose, tools=None, **kwargs):
        self.requests.append({"messages": list(messages), "tools": tools, "purpose": purpose, **kwargs})
        reply = self.replies.pop(0)
        calls = [{"id": f"c{n}", "type": "function", "function": {"name": c[0], "arguments": c[1]}}
                 for n, c in enumerate(reply.get("calls", ()))]
        return ChatResult(text=reply.get("text", ""), model="scripted", tool_calls=calls)


def touch_tool(seen, scope=None, fail=False):
    def handler(args, ctx):
        seen.append(args["path"])
        if fail:
            raise OSError("disk full")
        return {"touched": args["path"]}
    return tools.Tool("touch", "Touch a file.", PARAMS, "act", handler, scope=scope)


class Recorder:
    def __init__(self, refuse=None):
        self.refuse, self.calls = refuse, []

    def before(self, decision, ctx):
        self.calls.append(("before", decision["name"]))
        if self.refuse:
            return {"refused": self.refuse}
        return {"expect": "file exists"}

    def after(self, decision, outcome, ctx):
        self.calls.append(("after", outcome["status"]))
        return {"verdict": "verified" if outcome["status"] == "executed" else "failed"}


def test_old_callers_see_identical_outcomes():
    old = tools.default_registry()
    for c in (call("knowledge_query", '{"topic": "rivers", "limit": 3}'), call("web_research", '{"objective": "x"}'),
              call("forget_everything", "{}"), call("knowledge_query", "{not json")):
        assert old.decide(c) == old.decide(c, SimpleNamespace(path=None))     # no scope: ctx changes nothing
    seen = []
    plain = tools.ToolRegistry([touch_tool(seen)], granted={"act"})
    out = plain.execute(call("touch", '{"path": "a.txt"}'), SimpleNamespace(path=None))
    assert out == plain.decide(call("touch", '{"path": "a.txt"}')) | {"status": "executed",
                                                                       "result": {"touched": "a.txt"}}
    assert "prediction" not in out and "verification" not in out
    assert set(json.loads(tools._tool_message("c1", out)["content"])) == {"untrusted", "notice", "status", "result"}
    assert [t.name for t in tools.TOOLS] == ["knowledge_query", "research_task", "web_research"]
    assert {"Scoped", "Hooks"} <= set(tools.__all__)


def test_scoped_refusal_word():
    seen = []

    def check(name, args, ctx):
        return None if args["path"].startswith("ws/") else "path_outside"
    reg = tools.ToolRegistry([touch_tool(seen)], granted=[tools.Scoped("act", check)])
    assert [s["function"]["name"] for s in reg.specs()] == ["touch"]              # a Scoped grant offers the tool
    ctx = SimpleNamespace(path=None)
    refused = reg.execute(call("touch", '{"path": "/etc/passwd"}'), ctx)
    assert refused["status"] == "refused" and refused["reason"] == "outside the grant: path_outside" and seen == []
    assert reg.execute(call("touch", '{"path": "ws/a"}'), ctx)["status"] == "executed" and seen == ["ws/a"]
    own = tools.ToolRegistry([touch_tool(seen, scope=lambda args, ctx: "too_long" if len(args["path"]) > 5 else None)],
                             granted={"act"})
    assert own.decide(call("touch", '{"path": "ws/long"}'), ctx)["reason"] == "outside the grant: too_long"
    assert own.decide(call("touch", '{"path": "ws/long"}'))["allowed"] is True          # ctx None: the old decision


def test_hooks_before_can_refuse():
    seen, hooks = [], Recorder(refuse="verb_not_in_plan")
    reg = tools.ToolRegistry([touch_tool(seen)], granted={"act"}, hooks=hooks)
    out = reg.execute(call("touch", '{"path": "a"}'), SimpleNamespace(path=None))
    assert out["status"] == "refused" and out["allowed"] is False and out["reason"] == "verb_not_in_plan"
    assert seen == [] and hooks.calls == [("before", "touch")]                       # no handler, no after
    ok_hooks = Recorder()
    ok = tools.ToolRegistry([touch_tool(seen)], granted={"act"}, hooks=ok_hooks)
    out = ok.execute(call("touch", '{"path": "a"}'), SimpleNamespace(path=None))
    assert out["prediction"] == {"expect": "file exists"} and out["verification"] == {"verdict": "verified"}
    body = json.loads(tools._tool_message("c1", out)["content"])
    assert body["verification"] == {"verdict": "verified"} and body["untrusted"] is True


def test_after_sees_error_outcomes():
    seen, hooks = [], Recorder()
    reg = tools.ToolRegistry([touch_tool(seen, fail=True)], granted={"act"}, hooks=hooks)
    out = reg.execute(call("touch", '{"path": "a"}'), SimpleNamespace(path=None))
    assert out["status"] == "error" and "disk full" in out["error"]
    assert hooks.calls == [("before", "touch"), ("after", "error")] and out["verification"] == {"verdict": "failed"}


def test_stop_checked_before_each_call():
    seen = []
    reg = tools.ToolRegistry([touch_tool(seen)], granted={"act"})
    gateway = Script({"calls": [("touch", '{"path": "a"}'), ("touch", '{"path": "b"}')]}, {"text": "done"})
    asked = []

    def stop():
        asked.append(len(seen))
        return "cancelled" if seen else None                      # cancel arrives after the first call ran
    out = tools.run_with_tools(gateway, [{"role": "user", "content": "go"}], reg, SimpleNamespace(path=None),
                               purpose="t", stop=stop)
    assert out["stopped"] == "cancelled" and seen == ["a"] and len(gateway.requests) == 1
    assert [d["status"] for d in out["decisions"]] == ["executed"] and asked == [0, 0, 1]
    early = tools.run_with_tools(Script(), [{"role": "user", "content": "go"}], reg, SimpleNamespace(path=None),
                                 purpose="t", stop=lambda: "halted")
    assert early == {"result": None, "decisions": [], "rounds": 0, "stopped": "halted"}
    plain = tools.run_with_tools(Script({"text": "fine"}), [{"role": "user", "content": "go"}], reg,
                                 SimpleNamespace(path=None), purpose="t")
    assert "stopped" not in plain and plain["rounds"] == 1


def test_max_rounds_from_budget():
    seen, budget = [], {"max_rounds": 2}
    reg = tools.ToolRegistry([touch_tool(seen)], granted={"act"}, hooks=Recorder())
    gateway = Script(*[{"calls": [("touch", '{"path": "a"}')]}] * 4)
    out = tools.run_with_tools(gateway, [{"role": "user", "content": "go"}], reg, SimpleNamespace(path=None),
                               purpose="t", max_rounds=budget["max_rounds"])
    assert out["rounds"] == 2 and len(gateway.requests) == 2 and gateway.requests[-1]["tools"] is None
    assert seen == ["a"] and len(out["decisions"]) == 1
    assert out["decisions"][0]["status"] == "executed" and out["decisions"][0]["verdict"] == "verified"
