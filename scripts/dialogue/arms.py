"""The arms the conversation evaluation compares, each a Conversation with one person that says what it would do with a
message: route it to research, answer it, or (ORIGINAL by voice) say a fixed sentence.

  original   what commit 7f3d4163 does: every typed message becomes a research task; a voice remark is parsed by that
             commit's own command grammar (read from git, run as it was) and a remark gets the fixed chatter sentence.
             Deterministic: no model, no web.
  friendly   the same local model with a plain "friendly, helpful assistant" prompt and the same conversation history.
  plain      the bare model, no system prompt (the ability baseline of T4).
  neuro      neuroscifi.dialogue.turn.answer; the ablations switch parts off through its `options`.

Every model call goes through a Meter: counted, timed, logged, at most two at a time, and stopped at a budget."""
from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types

sys.path.insert(0, str(Path(__file__).resolve().parent))
import world  # noqa: E402

ORIGINAL_COMMIT = "7f3d4163"
FRIENDLY_SYSTEM = "You are a friendly, helpful assistant."
FRIENDLY_TEMPERATURE = 0.7          # what turn.py uses for ordinary talk
REPLY_TOKENS = 1500                 # turn.py's longest reply
REPLY_TIMEOUT = 90.0
MAX_AT_ONCE = 2                     # the owner's limit for this programme
CHATTER = ("That doesn't sound like a question, so I didn't start a web search. Ask me a question, or say research "
           "followed by a topic.")
UNCLEAR = "Ask me a question, or say help to hear what I can do."
ABLATIONS = {"neuro": {}, "neuro-noguard": {"guard": False}, "neuro-nocues": {"cues": False},
             "neuro-nolearned": {"learned": False}, "neuro-nointuition": {"intuition": False},
             "neuro-nohistory": {"history": False}, "neuro-nojudge": {"judge": False}}
ARMS = ("original", "original-voice", "friendly", "plain", *ABLATIONS)


class Budget(Exception):
    """The run reached its call budget; what is done is kept and the run can be resumed."""


class Meter:
    """Counts and times every model call; at most MAX_AT_ONCE in flight; raises Budget past `limit`."""

    def __init__(self, *, limit=None, log=None, spent=0):
        self.limit, self.log, self.n = limit, Path(log) if log else None, spent
        self.lock, self.slots, self.local = threading.Lock(), threading.BoundedSemaphore(MAX_AT_ONCE), threading.local()

    def attach(self, gateway, arm, sink=None):
        """Count `gateway`'s calls; each is also appended to `sink` (a list), whatever thread made it."""
        real = gateway.chat

        def chat(messages, **kw):
            with self.lock:
                if self.limit is not None and self.n >= self.limit:
                    raise Budget(f"call budget of {self.limit} reached")
                self.n += 1
            asked, ok = time.monotonic(), False
            started = asked
            try:
                with self.slots:
                    started = time.monotonic()
                    result = real(messages, **kw)
                ok = True
                return result
            finally:
                # seconds: the call itself; waited: time queued behind this harness's own two-at-a-time limit
                row = {"arm": arm, "purpose": kw.get("purpose"), "seconds": round(time.monotonic() - started, 3),
                       "waited": round(started - asked, 3), "ok": ok, "at": round(time.time(), 1)}
                for scope in getattr(self.local, "scopes", ()):
                    scope.append(row)
                if sink is not None:
                    with self.lock:
                        sink.append(row)
                if self.log:
                    with self.lock, open(self.log, "a") as f:
                        f.write(json.dumps(row) + "\n")
        gateway.chat = chat          # structured() calls self.chat, so it is counted too
        return gateway

    @contextmanager
    def scope(self):
        """The calls made by this thread inside the block."""
        rows = []
        self.local.scopes = [*getattr(self.local, "scopes", ()), rows]
        try:
            yield rows
        finally:
            self.local.scopes = [s for s in self.local.scopes if s is not rows]


def spent(log) -> int:
    path = Path(log)
    return sum(1 for _ in open(path)) if path.exists() else 0


# ---- ORIGINAL ----------------------------------------------------------------------------------------------------

_ORIGINAL = {}


def original_commands():
    """The voice command grammar exactly as it was at ORIGINAL_COMMIT (standard library only), loaded from git."""
    if "m" not in _ORIGINAL:
        root = Path(__file__).resolve().parents[2]
        source = subprocess.run(["git", "-C", str(root), "show", f"{ORIGINAL_COMMIT}:src/neuroscifi/voice/commands.py"],
                                check=True, capture_output=True, text=True).stdout
        module = types.ModuleType("original_voice_commands")
        module.__file__ = f"{ORIGINAL_COMMIT}:src/neuroscifi/voice/commands.py"
        sys.modules[module.__name__] = module
        exec(compile(source, module.__file__, "exec"), module.__dict__)
        _ORIGINAL["m"] = module
    return _ORIGINAL["m"]


def original_route(text, *, voice=False) -> dict:
    """What 7f3d4163 does with `text`: typed, a research task; spoken, its command grammar decides. (The bridge's
    project/resume wordings for chatter are not reproduced: they start a project or resume, never conversation.)"""
    if not voice:
        return {"route": "research", "reply": None}
    kind = original_commands().parse(text).kind
    if kind == "research":
        return {"route": "research", "reply": None}
    if kind == "chatter":
        return {"route": "fixed", "reply": CHATTER}
    if kind == "unclear":
        return {"route": "fixed", "reply": UNCLEAR}
    return {"route": "command:" + kind, "reply": None}


# ---- conversations -----------------------------------------------------------------------------------------------

class Conversation:
    """One person talking to one arm, in a throwaway individual of its own (never the owner's file)."""

    def __init__(self, arm, *, meter=None, root=None, person=None, url=None, copy_of=None):
        """`copy_of`: start from a copy of another conversation's individual (a probe that must leave no trace)."""
        from neuroscifi.dialogue import store
        self.arm, self.meter, self.person = arm, meter, person or store.OWNER
        self.folder = tempfile.mkdtemp(prefix="c", dir=root)
        if copy_of is None:
            self.db, self.path = world.individual(**({"url": url} if url else {}), folder=self.folder)
        else:
            import sqlite3
            from neuroscifi.instance import store as instance_store
            self.path = Path(self.folder) / "i.sqlite"
            target = sqlite3.connect(self.path)
            try:
                copy_of.db.backup(target)
            finally:
                target.close()
            self.db = instance_store.connect(self.path)
        self.history = []                           # (said, reply) for friendly and plain
        self.calls = []                             # every call of this conversation's gateway, any thread
        self._gateway = None

    @property
    def gateway(self):
        if self._gateway is None:
            from neuroscifi.inference.gateway import Gateway
            from neuroscifi.instance import store as instance_store
            gw = Gateway.from_db(self.db, instance_store.database_path(self.db))
            self._gateway = self.meter.attach(gw, self.arm, sink=self.calls) if self.meter else gw
        return self._gateway

    def close(self):
        try:
            self.db.close()
        finally:
            shutil.rmtree(self.folder, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def plant(self, said, reply, at, *, person=None):
        """An earlier exchange, as if it had happened at `at` (the same words for every arm)."""
        if self.arm.startswith("neuro"):
            from neuroscifi.dialogue import store
            from neuroscifi.instance import store as instance_store
            who = person or self.person
            with instance_store.write(self.db):
                store.add_turn(self.db, person=who, thread=store.thread_for(self.db, who, at), surface="console",
                               said=said, reply=reply, situation="casual", detail={"planted": True}, now=at)
        else:
            self.history.append((said, reply))

    def say(self, text, now, *, person=None, voice=False) -> dict:
        started, first = time.monotonic(), len(self.calls)
        out = self._say(text, now, person=person or self.person, voice=voice)
        rows = self.calls[first:]                   # one conversation speaks one message at a time
        out |= {"said": text, "seconds": round(time.monotonic() - started, 3), "calls": len(rows), "call_log": rows}
        if out.get("reply") is not None:
            self.history.append((text, out["reply"]))
        return out

    def _say(self, text, now, *, person, voice):
        if self.arm in ("original", "original-voice"):
            return original_route(text, voice=voice or self.arm == "original-voice")
        if self.arm in ("friendly", "plain"):
            messages = [{"role": "system", "content": FRIENDLY_SYSTEM}] if self.arm == "friendly" else []
            for said, reply in self.history:
                messages += [{"role": "user", "content": said}, {"role": "assistant", "content": reply}]
            from neuroscifi.inference.gateway import InferenceError
            try:
                result = self.gateway.chat(messages + [{"role": "user", "content": text}], purpose=f"eval_{self.arm}",
                                           max_tokens=REPLY_TOKENS, timeout=REPLY_TIMEOUT,
                                           temperature=FRIENDLY_TEMPERATURE if self.arm == "friendly" else 0.0)
            except InferenceError as e:
                return {"route": "error", "reply": None, "error": str(e)}
            return {"route": "talk", "reply": result.text.strip()}
        from neuroscifi.dialogue import store, turn
        out = turn.answer(self.db, text, now, person=person, surface="voice" if voice else "console",
                          spoken=voice, gateway=self.gateway, options=ABLATIONS[self.arm])
        if out is None:
            return {"route": "research", "reply": None}
        if out["kind"] == "look_up":
            return {"route": "look_up", "reply": None, "objective": out["objective"]}
        kept = store.turns(self.db, person, limit=1)
        return {"route": "talk", "reply": out["said"], "situation": out["situation"], "look_up": out["look_up"],
                "product_detail": kept[-1]["detail"] if kept else None}


__all__ = ["ABLATIONS", "ARMS", "Budget", "CHATTER", "Conversation", "Meter", "original_route", "spent"]
