"""What the loop's tests share (lane N5): an individual with an action task, a worker's services, a clock, and a
scripted gateway that stands in for the answer model (no model server is ever called). The gateway answers the plan
call with a fixed plan and each step round with the next scripted turn: a turn is a list of tool calls, a text
answer, or a function of the messages so far (to read a handle from the percept it was shown)."""
from dataclasses import dataclass, field
import json
import uuid

from neuroscifi.inference.gateway import ChatResult, InferenceError
from neuroscifi.instance import store
from neuroscifi.nervous import grants, runner

T0 = 1_800_000_000.0
HOLDER = "nsf-test:4242:1"
QUESTION_LIMIT = 3


def _intake_stand_in():
    """Lane N6's `nervous/intake.py` is not on this branch: a stand-in with the same `open_action_question` (the
    scope `web:action:<task id>`, None once QUESTION_LIMIT action questions are open). Used only when the real module
    cannot be imported, so the merged tree tests the real one."""
    import sys
    import types
    try:
        from neuroscifi.nervous import intake  # noqa: F401
        return
    except ImportError:
        pass
    from neuroscifi.webcortex import knowledge
    module = types.ModuleType("neuroscifi.nervous.intake")
    module.ACTION_SCOPE = "web:action:"

    def open_action_question(db, task_id, question, now):
        scope = module.ACTION_SCOPE + task_id
        held = db.execute("SELECT 1 FROM pending WHERE scope=? AND resolved_at IS NULL", (scope,)).fetchone()
        if held is None and db.execute("SELECT count(*) FROM pending WHERE resolved_at IS NULL AND scope LIKE ?",
                                       (module.ACTION_SCOPE + "%",)).fetchone()[0] >= QUESTION_LIMIT:
            return None
        return knowledge.open_question(db, scope, question, now)
    module.open_action_question = open_action_question
    sys.modules[module.__name__] = module
    import neuroscifi.nervous as package
    package.intake = module


_intake_stand_in()


class Clock:
    def __init__(self, t=T0 + 10):
        self.t = float(t)

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


@dataclass
class Services:
    db_path: object
    clock: Clock = field(default_factory=Clock)
    holder: str = HOLDER


def individual(tmp_path, name="i.sqlite"):
    path = tmp_path / name
    return store.create(path, T0), path


def grant(db, now=T0, **spec):
    return grants.grant(db, spec, now, by="owner_cli")


def act_task(db, objective, *, origin="cli", ceiling="persistent", ceiling_reason="cue", status="queued", **budget):
    """An action task row as intake writes it (lane N6): mode `act`, the budget, and the objective's ceiling in the
    checkpoint."""
    task_id = str(uuid.uuid4())
    body = {"max_steps": 30, "max_seconds": 300, "max_tokens": 24000, "max_rounds": 16, "max_replans": 1} | budget
    held = json.dumps({"ceiling": ceiling, "ceiling_reason": ceiling_reason})
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, budget, usage, checkpoint, created_at, "
                   "updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (task_id, objective, "act", status, origin, json.dumps(body), "{}", held, T0, T0))
    return task_id


def call(name, **arguments):
    return {"name": name, "arguments": json.dumps(arguments)}


def act(intention, how, target=None, value=None, expect=None):
    out = {"intention": intention, "how": how, "target": target, "value": value}
    if expect is not None:
        out["expect"] = expect
    return call("act", **out)


def percepts(messages):
    """Every percept the model was shown, oldest first (the first prompt's, then each tool answer's)."""
    out = []
    for m in messages:
        if m["role"] not in ("user", "tool") or not isinstance(m.get("content"), str):
            continue
        try:
            body = json.loads(m["content"])
        except ValueError:
            continue
        data = body.get("data") if isinstance(body, dict) else None
        if isinstance(data, dict) and isinstance(data.get("percept"), dict):
            out.append(data["percept"])
        for key in ("verification", "result"):
            item = body.get(key) if isinstance(body, dict) else None
            if isinstance(item, dict) and isinstance(item.get("percept"), dict):
                out.append(item["percept"])
    return out


def handle(messages, name, role=None):
    """The handle of the entity named `name` in the latest percept the model was shown."""
    for p in reversed(percepts(messages)):
        found = [e["h"] for e in p["entities"] if e.get("name") == name and (role is None or e["role"] == role)]
        if found:
            return found[0]
    raise AssertionError(f"no entity {name!r} in what the model saw")


class Scripted:
    """The answer model: `plan` (or a list of plans, one per plan call) and the step turns. Every request is kept."""

    def __init__(self, plan, turns=(), *, tokens=(10, 5), fail_plan=None):
        self.plans = list(plan) if isinstance(plan, list) else [plan]
        self.turns = list(turns)
        self.tokens = tokens
        self.fail_plan = fail_plan
        self.requests = []
        self.plan_calls = 0

    def _result(self, text="", calls=()):
        tool_calls = [{"id": f"call{len(self.requests)}_{i}", "type": "function",
                       "function": {"name": c["name"], "arguments": c["arguments"]}} for i, c in enumerate(calls)]
        return ChatResult(text=text, model="scripted", tool_calls=tool_calls, prompt_tokens=self.tokens[0],
                          completion_tokens=self.tokens[1])

    def structured(self, messages, schema, *, name, purpose, **kwargs):
        self.requests.append({"purpose": purpose, "messages": list(messages), **kwargs})
        self.plan_calls += 1
        if self.fail_plan is not None:
            raise InferenceError(self.fail_plan, "scripted failure")
        plan = self.plans[min(self.plan_calls - 1, len(self.plans) - 1)]
        return plan, [self._result(json.dumps(plan))]

    def chat(self, messages, *, purpose, tools=None, **kwargs):
        self.requests.append({"purpose": purpose, "messages": list(messages), "tools": tools, **kwargs})
        if not self.turns:
            return self._result("Done.")
        turn = self.turns.pop(0)
        if callable(turn):
            turn = turn(messages)
        if isinstance(turn, str):
            return self._result(turn)
        return self._result("", turn if tools else ())

    def text(self):
        """Everything the model was sent, as one string."""
        return json.dumps([r["messages"] for r in self.requests], ensure_ascii=False)


class World:
    """The state behind the fake web levels: one text field whose value an operation sets. `behaviour[level]` is
    `ok` (the value is set), `noop` (performed, nothing changes) or `error`; `on_perform(level)` runs first."""

    def __init__(self, port=8080, **behaviour):
        self.value, self.url = "", f"http://127.0.0.1:{port}/form"
        self.domain = f"127.0.0.1:{port}"
        self.behaviour = behaviour
        self.performs = []
        self.on_perform = None
        self.extra = ()                 # more textbox names in the percept
        self.unavailable = None         # what `available` answers (None: available)
        self.calls = []                 # ("make" | "available" | "perceive" | "perform" | "close", level)
        self.contexts, self.envs, self.ops = [], [], []
        self.undo = None                # the undo note a perform returns


def fake_web(world):
    """[structure, input] provider factories for a `web` environment over `world` (no browser)."""
    from neuroscifi.nervous import environments
    from neuroscifi.nervous import percept as pc
    from neuroscifi.nervous.levels import Effect, Operation, Target, structure_web

    class FakeStructure:
        level, environments, kind = "structure", ("web",), "fill"

        def __init__(self, context=None):
            self.context = context
            world.calls.append(("make", self.level))
            world.contexts.append(dict(context or {}))

        def available(self, env):
            world.calls.append(("available", self.level))
            return world.unavailable

        def perceive(self, env):
            world.calls.append(("perceive", self.level))
            b = pc.Builder("web", env.id, env.device)
            h = b.entity("name", "textbox", "Your name", world.value)
            b.affordance(h, ["edit"], ["structure", "input"])
            for i, name in enumerate(world.extra):
                b.affordance(b.entity(f"extra{i}", "textbox", name, ""), ["edit"], ["structure", "input"])
            b.fact("url", world.url)
            return b.build(env_class=environments.class_of(b), at=T0)

        def ground(self, intention, how, target, value, p):
            if how != "enter_text" or not p.entities:
                return None
            source = structure_web.value_source(value, intention, p)
            if source is None or source[0] not in ("param", "text"):
                return None
            kind_of_value, ref, literal = source
            h = target if target is not None else p.entities[0].h
            return Operation(self.kind, self.level, intention.verb, how, intention.i, (Target("url", world.url),),
                             {"handle": h, "value": literal, "page": world.url}, kind_of_value, ref, target=h,
                             predicates=({"p": "value_equals", "target": {"h": h}, "value": literal},),
                             idempotent=True)

        def perform(self, op, env, *, stop):
            world.calls.append(("perform", self.level))
            world.performs.append(self.level)
            world.envs.append(env)
            world.ops.append(op)
            if world.on_perform is not None:
                world.on_perform(self.level)
            mode = world.behaviour.get(self.level, "ok")
            if mode == "error":
                return Effect("error", "timeout", 1)
            if mode == "ok":
                world.value = op.args["value"]
            return Effect("performed", None, 1, {}, world.undo)

        def close(self):
            world.calls.append(("close", self.level))

    class FakeInput(FakeStructure):
        level, kind = "input", "type_text"

    return [FakeStructure, FakeInput]


def run(db, path, task_id, gateway, *, clock=None, resume=False, factories=None, policy=None, ablate=()):
    services = Services(path, clock or Clock())
    return runner.run(db, task_id, services, resume=resume, gateway=gateway, factories=factories, policy=policy,
                      ablate=ablate)


def rows(db, table):
    cur = db.execute(f"SELECT * FROM {table}")
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def events(db, task_id):
    return [(k, json.loads(d)) for k, d in db.execute("SELECT kind, detail FROM web_events WHERE task_id=? ORDER BY id",
                                                      (task_id,))]


def dump(db):
    """Every text of every row of every table, for the secret scans."""
    out = []
    for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        for row in db.execute(f'SELECT * FROM "{table}"'):
            out.append(json.dumps(row, default=str, ensure_ascii=False))
    return "\n".join(out)
