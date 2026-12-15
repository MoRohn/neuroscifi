"""One exchange, from what was said to what is answered and kept. answer() is the only way in, for every surface."""
from __future__ import annotations

from dataclasses import asdict
import re
import time

from ..instance import store as instance_store
from ..instance.errors import Conflict
from . import compose, config, cues, grace, judge, learn, route, store, style

MAX_SAID = 8000
REPLY_SECONDS = 45.0
TEMPERATURE = 0.7
REDRAWS, REDRAW_TEMPERATURE = 3, 0.8
SPOKEN_JUDGE, SPOKEN_REPLY = 6.0, 15.0     # silence is the worst answer to someone listening
PATIENCE = {True: 5.0, False: 25.0}        # by spoken: past so many seconds the first draft is used, trimmed, whatever its faults
LABEL = "Conversation; nothing was looked up"
UNANSWERED = "The answer model did not answer. Nothing was sent anywhere; try again in a moment."


class Unanswered(Conflict):
    """The model could not answer something that is no question: the caller says so; nothing goes to research instead."""


TOKENS = {"line": 160, "few": 420, "full": 1500}
RECALL_LEAST = 0.22



NAME = "Neuro"           # the one place the spoken name is read from (no chosen name is stored by this version)


def _gateway(db):
    from ..inference import config as iconfig
    from ..inference.gateway import Gateway
    cfg = iconfig.get_config(db)
    if not cfg.configured or not cfg.reasoning:
        return None
    return Gateway.from_db(db, instance_store.database_path(db))


def available(db, person=store.OWNER) -> bool:
    """Whether Neuro can hold a conversation here: the setting is on and an answer model is set up."""
    from ..inference import config as iconfig
    cfg = iconfig.get_config(db)
    return config.get(db, person)["talk"] and bool(cfg.configured and cfg.reasoning)


def _research(db, person, since) -> list:
    """The person's own finished research during this conversation: the question and the checked answer's sentences."""
    from ..webcortex import orchestrator, state
    family = None if person == store.OWNER else person
    out = []
    for task_id, origin, asked in db.execute(
            "SELECT id, origin, objective FROM web_tasks WHERE family IS ? AND status IN ('completed','partial') AND "
            "updated_at>=? AND mode<>'act' ORDER BY updated_at DESC LIMIT 4", (family, since)):
        if not orchestrator.user_initiated(origin):
            continue
        report = state.task(db, task_id).get("result") or {}
        said = (report.get("reasoning") or {}).get("answer") or report.get("answer") or []
        answer = " ".join(str(s.get("text", "")) for s in said[:4] if isinstance(s, dict)) or str(report.get("summary") or "")
        if answer.strip():
            out.append({"question": asked, "answer": answer})
    return out[:2]


def asked_since(db, person, at) -> str | None:
    """The question the person last sent to research after `at`, or None: what "are you sure?" is then about."""
    from ..webcortex import orchestrator
    for origin, asked in db.execute("SELECT origin, objective FROM web_tasks WHERE family IS ? AND created_at>? AND mode<>'act' "
                                    "ORDER BY created_at DESC LIMIT 4", (None if person == store.OWNER else person, at)):
        if orchestrator.user_initiated(origin):
            return asked
    return None


def _known(db, text, now) -> list:
    """Accepted knowledge of the owner's that shares the message's words."""
    from ..webcortex import knowledge
    try:
        items = knowledge.query(db, text[:500], now)["items"]
    except Exception:  # noqa: BLE001 - memory is a help to a conversation, never a reason it fails
        return []
    return [str(k["statement"]) for k in items if k.get("status") == "accepted" and not k.get("stale")
            and not k.get("contested") and len(route.tokens(text) & route.tokens(k["statement"])) >= 2][:2]


def _speak(gateway, messages, tokens, temperature, timeout=REPLY_SECONDS):
    result = gateway.chat(messages, purpose="conversation", max_tokens=tokens, temperature=temperature, stream=True,
                          timeout=timeout)
    return result.text.strip()


def _again(gateway, messages, tokens, n, timeout) -> list:
    """`n` fresh drafts of the same reply, drawn side by side; those that fail are left out."""
    from concurrent.futures import ThreadPoolExecutor

    from ..inference.gateway import InferenceError

    def draw(_):
        try:
            return gateway.chat(messages, purpose="conversation", max_tokens=tokens, temperature=REDRAW_TEMPERATURE,
                                timeout=timeout).text.strip()
        except InferenceError:
            return ""
    with ThreadPoolExecutor(max_workers=n) as pool:
        return [t for t in pool.map(draw, range(n)) if t]


def answer(db, text, now, *, person=store.OWNER, surface="console", voice_session=None, request=None, spoken=False,
           gateway=None, options=None) -> dict | None:
    """Neuro's reply to `text`, or None when this is not conversation's to answer: the setting is off, no answer model is
    set up or it could not answer, or the message asks about the world (evidence-bound research then takes it, as before).

    {"kind": "talk", "said", "label", "turn", "thread", "situation", "look_up": question or None, "learned": [words]}
    or, when the person says yes to an offered look-up, {"kind": "look_up", "objective"}: the caller submits that question.
    `options` switches parts off for the evaluation's ablations: guard, cues, learned, intuition, history, judge."""
    on = {"guard": True, "cues": True, "learned": True, "intuition": True, "history": True, "judge": True} | (options or {})
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_SAID:
        return None
    again = store.by_request(db, person, request)         # answered already, whatever the switch says now
    if again is not None:
        return _public(again, ()) | {"replayed": True}
    cfg = config.get(db, person)
    if not cfg["talk"]:
        return None
    gateway = gateway or _gateway(db)
    if gateway is None:
        return _danger(db, person, text.strip(), surface, voice_session, request, now) if "risk" in cues.read(text).cues else None
    from ..inference.gateway import InferenceError
    text, started = text.strip(), time.monotonic()
    thread = store.thread_for(db, person, now)
    recent = store.turns(db, person, thread=thread, limit=8) if on["history"] else []
    previous = recent[-1] if recent else None
    reading = cues.read(text, after_reply=previous is not None)
    asked = asked_since(db, person, previous["at"] if previous else now - store.THREAD_GAP) if on["history"] else None
    if previous is not None and previous["look_up"] and "assent" in reading.cues and asked is None:
        return {"kind": "look_up", "objective": previous["look_up"]}          # once: from then on `asked` is that question
    if asked is not None:
        previous = None            # the last thing said was a research question: a bare "why?" is about that
    earlier = store.turns(db, person, limit=400) if on["history"] else []
    found = route.decide(gateway, text, reading, previous=previous, earlier=earlier, use_intuition=on["intuition"])
    if found.to == "research":
        return None
    situation = found.situation
    levels = style.resolve(store.evidence(db, person), store.habits(db, person) if cfg["learn"] else [], thread=thread,
                           situation=situation, now_directives=reading.directives) if on["learned"] else {}
    kept = style.notes(store.evidence(db, person), thread=thread) if on["learned"] else []
    kept += [d.said for d in reading.directives if d.dimension == "note" and d.said not in kept]
    length = _length(found.length, levels)
    ids = {t["id"] for t in recent}
    others = [t for t in earlier if t["id"] not in ids and "risk" not in t["detail"].get("cues", ())
              and (t["situation"] != "heavy" or situation == "heavy")]
    recalled = [t for _, t in route.similar(text, others, least=RECALL_LEAST, limit=3)]
    looked_up = _research(db, person, recent[0]["at"] - 3600 if recent else now - 3600) if on["history"] else []
    remembered = compose.background(
        recalled=recalled, now=now, known=_known(db, text, now) if person == store.OWNER and on["history"] else (),
        research=looked_up)
    answers_to = bool(reading.cues & {"pushback", "correction"})
    waiting = asked is not None and all(r["question"] != asked for r in looked_up)
    alone = answers_to and previous is None and (waiting or not looked_up)
    if alone:
        remembered = "\n\n".join(p for p in (compose.opening(asked if waiting else None), remembered) if p)
    verdict = None
    nothing_to_weigh = alone and (len(text.split()) <= 4 or judge.bare(text))     # "no, it's 12", about nothing said here
    if on["judge"] and not nothing_to_weigh and (found.claims or "pushback" in reading.cues):
        about = () if previous is None and not looked_up else recent if previous else [{"said": looked_up[0]["question"], "reply": looked_up[0]["answer"]}]
        verdict = judge.weigh(gateway, text, about, timeout=SPOKEN_JUDGE if spoken else judge.TIMEOUT)
    plain = reading if on["cues"] else cues.Reading(frozenset(), "casual")
    system = compose.system(name=NAME, reading=plain, situation=situation if on["cues"] else "casual", levels=levels,
                            notes=kept, length=length, spoken=spoken,
                            verdict=verdict)
    messages = compose.messages(system_text=system, thread=recent, said=text, remembered=remembered, examples=not alone)
    steady = situation in ("technical", "task") or bool(reading.cues & {"pushback", "risk", "correction"})
    structure_ok = not spoken and (situation in ("technical", "task") or found.length == "full" or "make" in reading.cues) \
        and not (levels.get("formatting") and levels["formatting"].level < 0) or \
        (not spoken and bool(levels.get("formatting") and levels["formatting"].level > 0))
    try:
        said = _speak(gateway, messages, TOKENS[length], 0.2 if steady else TEMPERATURE,
                      SPOKEN_REPLY if spoken else REPLY_SECONDS)
        said, offer = grace.look_up(said)
        problems, drafts = [], 1
        heard = set(re.findall(r"[a-z]+", " ".join(m["content"] for m in messages[-1 - 2 * len(recent):]).lower()
                               + (remembered or "").lower()))
        foreign = compose.EXAMPLE_THINGS - heard
        if on["guard"]:
            def look(reply):
                return grace.review(reply, words=compose.LENGTH[length], structure_ok=structure_ok, quoted=text, foreign=foreign, heard=bool(recent or remembered),
                                    held=alone or bool(verdict and verdict.doubted and verdict.right == "true"),
                                    risk="risk" in reading.cues, previous=previous["reply"] if previous else None)
            said, problems = look(said)
            if problems and time.monotonic() - started < PATIENCE[bool(spoken)]:
                # Draw again rather than ask for a rewrite: told to "say it better", a small model embroiders what the
                # person told it. The first draft stays in the running, so this never makes a reply worse.
                tried = [(len(problems), 0, said, problems, offer)]
                for i, raw in enumerate(_again(gateway, messages, TOKENS[length], REDRAWS, SPOKEN_REPLY if spoken else REPLY_SECONDS), 1):
                    other, asked = grace.look_up(raw)
                    other, left = look(other)
                    if other:
                        tried.append((len(left), i, other, left, asked))
                drafts = len(tried)
                _, _, said, problems, offer = min(tried, key=lambda t: t[:2])
            if "structure" in problems:
                said = grace.unstructured(said)
    except InferenceError:
        if "risk" in reading.cues:
            return _danger(db, person, text, surface, voice_session, request, now)
        if reading.cues & {"question", "look_up"} and "heavy" not in reading.cues:
            return None
        # "My dog died" must not become a web search because the model is down: it is said, and nothing is sent anywhere
        raise Unanswered(UNANSWERED) from None
    if not said:
        return _danger(db, person, text, surface, voice_session, request, now) if "risk" in reading.cues else None
    detail = {"cues": sorted(reading.cues), "read": asdict(found), "words": len(said.split()), "problems": problems,
              "drafts": drafts, "judged": verdict and verdict.right, "style": {k: [v.level, v.source] for k, v in levels.items() if v.level},
              "recalled": len(recalled), "seconds": round(time.monotonic() - started, 2)}
    with instance_store.write(db):
        turn_id = store.add_turn(db, person=person, thread=thread, surface=surface, said=text, reply=said, situation=situation,
                                 detail=detail, look_up=offer, voice_session=voice_session, request=request, now=now)
        if cfg["learn"] or any(d.source == "said" for d in reading.directives):
            learn.observe(db, person=person, thread=thread, turn_id=turn_id, reading=reading, text=text,
                          after_reply=previous is not None, now=now, told_only=not cfg["learn"])
            learn.recheck(db, now)
        instance_store.bump_state_version(db)
    return _public({"id": turn_id, "thread": thread, "reply": said, "situation": situation, "look_up": offer, "detail": detail},
                   [f"{style.DIMENSIONS[d.dimension][0]}: {style.Level(d.dimension, d.direction, 'now').words}"
                    for d in reading.directives if d.direction and d.scope != "thread"])


def _danger(db, person, text, surface, voice_session, request, now) -> dict:
    """Someone in danger is answered without the model too: who can help, never an error message or a web search."""
    said = f"I can't answer properly right now, but this matters. {grace.SAFETY_LINE}"
    thread = store.thread_for(db, person, now)
    detail = {"cues": ["risk"], "problems": [], "drafts": 0, "words": len(said.split()), "seconds": 0.0}
    with instance_store.write(db):
        turn_id = store.add_turn(db, person=person, thread=thread, surface=surface, said=text, reply=said, situation="heavy",
                                 detail=detail, voice_session=voice_session, request=request, now=now)
        instance_store.bump_state_version(db)
    return _public({"id": turn_id, "thread": thread, "reply": said, "situation": "heavy", "look_up": None, "detail": detail}, ())


def past_limit(db, text, now, *, person, surface, voice_session=None, request=None) -> dict | None:
    """What a family past its hourly number of replies still gets: the reply to someone in danger, which needs no model."""
    if not config.get(db, person)["talk"] or "risk" not in cues.read(text).cues:
        return None
    return _danger(db, person, text.strip(), surface, voice_session, request, now)


def _length(read, levels) -> str:
    """The moment's length, moved one step by what is known of the person."""
    order = ("line", "few", "full")
    step = levels["length"].level if "length" in levels else 0
    return order[max(0, min(2, order.index(read) + (step > 0) - (step < 0)))]


def _public(row, learned) -> dict:
    return {"kind": "talk", "said": row["reply"], "label": LABEL, "turn": row["id"], "thread": row["thread"],
            "situation": row["situation"], "look_up": row["look_up"], "learned": list(learned),
            "risk": "risk" in row["detail"].get("cues", ())}


__all__ = ["LABEL", "answer", "available"]
