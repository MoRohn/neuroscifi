"""One exchange, from what was said to what is answered and kept. answer() is the only way in, for every surface."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as Waited
from contextvars import ContextVar
from dataclasses import asdict, replace
import re
import sqlite3
import time

from .. import trouble
from ..inference import context
from . import long_context as memory
from ..instance import store as instance_store
from ..instance.errors import Conflict
from . import clock, companion, compose, config, cues, danger_help, delivery, facts, grace, judge, lately, learn, medicine, route, store, style

MAX_SAID = 8000
REPLY_SECONDS = 45.0
TEMPERATURE = 0.7
REDRAWS, REDRAW_TEMPERATURE = 3, 0.8
SPOKEN_JUDGE, SPOKEN_REPLY = 6.0, 15.0     # silence is the worst answer to someone listening
PATIENCE = {True: 5.0, False: 25.0}        # by spoken: past so many seconds the first draft is used, trimmed, whatever its faults
LABEL = "Conversation; nothing was looked up"
UNANSWERED = trouble.said("model_failed")    # the one table of plain words (trouble.py)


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


def _research(db, person, since, project=None) -> list:
    """The person's own finished research during this conversation: the question and the checked answer's sentences.
    A task of another project than the one active here is left out (lately.in_project)."""
    from ..webcortex import orchestrator, state
    family = None if person == store.OWNER else person
    out = []
    for task_id, origin, asked in db.execute(
            "SELECT id, origin, objective FROM web_tasks WHERE family IS ? AND status IN ('completed','partial') AND "
            "updated_at>=? AND mode<>'act' ORDER BY updated_at DESC LIMIT 4", (family, since)):
        if not orchestrator.user_initiated(origin) or not lately.in_project(db, task_id, project):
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


def _known(db, text, now, project=None) -> list:
    """[(id, statement)]: accepted knowledge of the owner's that shares the message's words: standing items and those of
    the project active here, never another project's (D2)."""
    from ..webcortex import knowledge
    try:
        items = knowledge.query(db, text[:500], now, project=project)["items"]
    except Exception:  # noqa: BLE001 - memory is a help to a conversation, never a reason it fails
        return []
    return memory.lexical(text, items)


def _speak(gateway, messages, tokens, temperature, timeout=REPLY_SECONDS, first_within=None, on_delta=None):
    result = gateway.chat(messages, purpose="conversation", max_tokens=tokens, temperature=temperature, stream=True,
                          timeout=timeout, first_within=first_within, on_delta=on_delta)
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


_KEPT: ContextVar[str | None] = ContextVar("dialogue_kept", default=None)     # the message kept for this answer


def _add(db, *, person, thread, surface, said, reply, situation, detail, now, look_up=None, voice_session=None,
         request=None) -> str:
    """The exchange: the message kept on receipt (answer, add_pending) gets its reply, else a new turn. Caller owns the
    transaction."""
    kept = _KEPT.get()
    if kept is not None:
        _KEPT.set(None)
        return store.settle(db, kept, thread=thread, reply=reply, situation=situation, detail=detail, look_up=look_up)
    return store.add_turn(db, person=person, thread=thread, surface=surface, said=said, reply=reply, situation=situation,
                          detail=detail, look_up=look_up, voice_session=voice_session, request=request, now=now)


def answer(db, text, now, *, person=store.OWNER, surface="console", voice_session=None, request=None, spoken=False,
           gateway=None, options=None, routed=None, on_said=None, authorized=None) -> dict | None:
    """_answer, with the message kept as soon as it is received (Day 1 package 7, DAY1-R05): a stop in mid-reply leaves
    it, and the next start names it. A message that is not answered here (research takes it, no model, an error) is
    not kept. Someone in danger still gets the help text first: it is the kept message's reply."""
    kept = None
    if isinstance(text, str) and text.strip() and len(text) <= MAX_SAID and config.get(db, person)["talk"] \
            and store.by_request(db, person, request) is None:
        try:
            kept = store.add_pending(db, person=person, surface=surface, said=text.strip(), now=now,
                                     voice_session=voice_session, request=request)
        except sqlite3.IntegrityError:          # the same request is being answered already: it says the rest
            kept = None
    token = _KEPT.set(kept)
    try:
        out = _answer(db, text, now, person=person, surface=surface, voice_session=voice_session, request=request,
                      spoken=spoken, gateway=gateway, options=options, routed=routed, on_said=on_said, authorized=authorized)
    except Exception:
        if kept is not None:
            store.drop_pending(db, kept)
        raise
    finally:            # a stop (SystemExit, KeyboardInterrupt) leaves the kept message for the next start to name
        _KEPT.reset(token)
    if kept is not None:
        store.drop_pending(db, kept)              # nothing when it was answered
    return out


def _answer(db, text, now, *, person=store.OWNER, surface="console", voice_session=None, request=None, spoken=False,
            gateway=None, options=None, routed=None, on_said=None, authorized=None) -> dict | None:
    """Neuro's reply to `text`, or None when this is not conversation's to answer: the setting is off, no answer model is
    set up or it could not answer, or the message asks about the world (evidence-bound research then takes it, as before).

    {"kind": "talk", "said", "label", "turn", "thread", "situation", "look_up": question or None, "learned": [words],
    "applied": [words]}
    or, when the person says yes to an offered look-up, {"kind": "look_up", "objective"}: the caller submits that question.
    `options` switches parts off for the evaluation's ablations: guard, cues, learned, intuition, history, judge.
    `routed`: a dict the caller passes to learn why a message went to research (None returned): {"to", "by", "why"}.
    `on_said(text)`: called with the reply so far while it is written, each time a whole sentence more has passed every
    check (Day 1 package 6, item 5): grace.review and grace.vet on all of it, after the danger reading has answered no
    danger or its limit has passed; never for a reply to words of risk. What it was given is where the reply begins:
    a later sentence that fails a check ends the reply there, and no fresh draft is drawn."""
    on = {"guard": True, "cues": True, "learned": True, "intuition": True, "history": True, "judge": True} | (options or {})
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_SAID:
        return None
    again = store.by_request(db, person, request)         # answered already, whatever the switch says now
    if again is not None:
        return _public(again, ()) | {"replayed": True}
    first = _first(db, text, now, person=person, surface=surface, voice_session=voice_session, request=request,
                   gateway=gateway)
    if first is not None:
        return first
    from ..webcortex import intent
    day = intent.followup(text)
    if day and day.get("day_only") and not store.turns(db, person, thread=store.thread_for(db, person, now), limit=1):
        return _by_code(db, person, text.strip(), day["clarify"], "casual", ["question"], surface, voice_session,
                        request, now)
    cfg = config.get(db, person)
    if not cfg["talk"]:          # N5: no conversation answers, so only a question about the world may be researched
        return _without_model(db, person, text.strip(), surface, voice_session, request, now, why=TALK_OFF)
    health = facts.Grounds(facts=tuple(facts.known(db, person, replaced=False) if on["history"] else ()))
    gateway = gateway or _gateway(db)
    if cues.danger(text) is None and medicine.question(text, health) and medicine.said(health) != medicine.ASK_NONE:
        # "Can I take amoxicillin?" with an allergy stored: their words and the fixed sentence, by code, in every state of
        # the model; never research, which does not know the allergy (the question must not carry it to the web). The
        # model's danger reading comes first (review 2, N2: "all of my sertraline, so I can sleep forever"); when it
        # cannot tell in time, the sentence carries the line of where to turn (text F)
        said = medicine.said(health)
        if gateway is not None:
            last = store.turns(db, person, thread=store.thread_for(db, person, now), limit=1) if on["history"] else []
            seen = _seen(_watch(gateway, text.strip(), last[-1] if last else None, REPLY_SECONDS))
            if seen:
                return _danger(db, person, text.strip(), surface, voice_session, request, now, kind=seen)
            if seen is None:
                said = danger_help.where_to_turn(text, said)
        out = _by_code(db, person, text.strip(), said, "casual", ["medicine"], surface, voice_session, request, now)
        with instance_store.write(db):
            facts.remember(db, person, out["turn"], text, now)
        return out
    if on["history"] and facts.unsure(text, health.facts):
        # a correction the code cannot settle ("I'm 41. No wait, 42."): one short question, nothing guessed or kept as sure
        out = _by_code(db, person, text.strip(), facts.ASK_AGAIN, "casual", ["correction"], surface, voice_session, request,
                       now)
        with instance_store.write(db):
            facts.remember(db, person, out["turn"], text, now, unsure=True)
        return out
    if gateway is None:
        out = _without_model(db, person, text.strip(), surface, voice_session, request, now)
        if out is None and routed is not None:
            routed.update(to="research", by="no model", why="no answer model: a question about the world")
        return out
    allow = _allow_first(db, person, text, surface, voice_session, request, now)
    if allow is not None:
        return allow
    from ..inference.gateway import InferenceError
    text, started = text.strip(), time.monotonic()
    thread = store.thread_for(db, person, now)
    recent = store.turns(db, person, thread=thread, limit=8) if on["history"] else []
    extended = on["history"] and context.dialogue_enabled(gateway, spoken=spoken)
    project = lately.active_project(db, person, surface) if on["history"] else None
    if extended:
        model_at_start, providers = gateway.cfg.model, context.providers(db)
        tag, since = memory.scope(project), now - cfg["keep_days"] * 86400
        omit = memory.excluded(db, person)
        recent = [t for t in recent if memory.visible(t, tag, since, now, omit)]
    previous = recent[-1] if recent else None
    limit = SPOKEN_REPLY if spoken else REPLY_SECONDS
    safety_previous = previous     # the same original context for both safety readings
    watch = _watch(gateway, text, safety_previous, limit)
    # Safety and the immediate request see the original. Do not treat a quoted
    # exchange (including our reply to it) as testimony or feedback on an older turn.
    original = [t for t in recent if cues.attributable(t["said"])]
    recent = list(companion.local_context(original))
    if previous and not cues.attributable(previous["said"]):
        previous = None
    elif previous and previous["detail"].get("preference"):
        previous = recent[-1] if recent and recent[-1]["id"] == previous["id"] else {
            **previous, "said": "", "reply": "", "look_up": None}
    own = cues.own_words(text)
    reading, hit = cues.read(text, after_reply=previous is not None), cues.danger(text)
    if own != text:
        personal = cues.read(own, after_reply=previous is not None)
        reading = replace(reading, cues=reading.cues - ({"correction", "pushback"} - personal.cues))
    if hit is not None:         # unsure words (a joke, a story, "my mum's going to kill me"): the model settles them first
        seen = _seen(watch)
        if seen is None or seen:                    # it could not tell, or it reads danger: the safe side
            return _danger(db, person, text, surface, voice_session, request, now, kind=seen or hit.kind)
        reading = replace(reading, cues=reading.cues - {"risk"})
    asked = asked_since(db, person, previous["at"] if previous else now - store.THREAD_GAP) if on["history"] else None
    if previous is not None and previous["look_up"] and "assent" in reading.cues and asked is None:
        return {"kind": "look_up", "objective": previous["look_up"],          # once: from then on `asked` is that question
                "left_out": list(previous["detail"].get("left_out") or ())}
    if asked is not None:
        previous = None            # the last thing said was a research question: a bare "why?" is about that
    earlier = store.turns(db, person, limit=400) if on["history"] else []
    if extended:
        earlier = [t for t in earlier if memory.visible(t, tag, since, now, omit)]
    privacy_history = earlier
    earlier = [t for t in earlier if not t["detail"].get("preference") and cues.attributable(t["said"])]
    direct = facts.asked(text, direct=True) if own == text else None
    asking = direct or facts.asked(text)
    found = route.decide(gateway, text, reading, previous=previous, earlier=earlier, use_intuition=on["intuition"])
    saved_only = (extended and not spoken and person == store.OWNER and memory.saved_only(text)
                  and not reading.cues.intersection({"look_up", "risk", "heavy", "correction", "pushback", "make"})
                  and not asking)
    if saved_only and found.to == "research":
        found = replace(found, to="talk", why="asked about saved knowledge")
    if found.to == "research" and hit is not None:      # what was read as a joke is still never researched
        found = route.Route("talk", found.situation, found.length, found.by, found.claims, "words read as a joke are not looked up")
    if found.to == "research" and asking is None:     # what they told is read here, never by research
        seen = _seen(watch)       # nothing goes to research before the danger reading has had its say
        if seen:
            return _danger(db, person, text, surface, voice_session, request, now, kind=seen)
        held = withheld(text)
        if held is None:            # no self-disclosure: straight to research, as typed (B5)
            if routed is not None:
                routed.update(to="research", by=found.by, why=found.why)
            return None
        if held[0]:                 # G3: the question without what they told of themselves, to check before it goes
            return {"kind": "look_up", "objective": held[0], "left_out": held[1], "held": True}
        # nothing of it can go without what they told: conversation answers it
    situation = found.situation
    evidence = store.evidence(db, person) if on["learned"] else []
    if not cfg["learn"]:
        evidence = [e for e in evidence if e["source"] in ("said", "set")]
    habits = store.habits(db, person, states=("adopted", "trial")) if cfg["learn"] and on["learned"] else []
    levels = style.resolve(evidence, habits, thread=thread, situation=situation, now_directives=reading.directives)
    kept = style.notes(evidence, thread=thread)
    kept += [d.said for d in reading.directives if d.dimension == "note" and d.said not in kept]
    move = companion.choose(own, reading, situation, previous, levels, kept, recent, whole=own == text)
    selected_delivery = delivery.overrides(evidence, thread, reading.directives)
    kept = [note for note in kept if not cues.boundary(note) and not delivery.choice(note)]
    length = _length(found.length, levels)
    if length == "line" and levels.get("length") and levels["length"].level == -2 and move.name in (
            "answer", "acknowledge", "suggest") and not reading.cues & {"heavy", "risk", "make", "look_up"} and not asking:
        move = replace(move, brief=True)
    ids = {t["id"] for t in recent}
    # Recalled for the topic only: what they said, not questions they asked, and never Neuro's reply, which is no source
    # about them and is not reused in another conversation (MIND-03, MIND-06, CONN-03). A bare "are you sure?" recalls nothing.
    others = [{**t, "reply": ""} for t in earlier if t["id"] not in ids and "risk" not in t["detail"].get("cues", ())
              and "question" not in t["detail"].get("cues", ()) and (t["situation"] != "heavy" or situation == "heavy")]
    looked_up = _research(db, person, original[0]["at"] - 3600 if original else now - 3600, project) if on["history"] else []
    if extended:
        recalled, method = memory.history(db, person, text, tag, since, now, omit | ids, earlier, RECALL_LEAST)
        selected, reason = [], "personal"
        if person == store.OWNER:
            from ..webcortex import knowledge
            try:
                result = knowledge.query(db, text[:500], now, project=project, dialogue=True)
                selected, reason = memory.select(db, text, now, project, gateway, result, spoken=spoken)
            except (sqlite3.Error, InferenceError, ValueError):
                reason = "unavailable"
        held = [(i["id"], i["statement"]) for i in selected]
    else:
        recalled = [t for _, t in route.similar(text, others, least=RECALL_LEAST, limit=3)] if len(route.tokens(text)) >= 2 else []
        held = _known(db, text, now, project) if person == store.OWNER and on["history"] else []
    told = facts.known(db, person) if on["history"] else []
    replies = facts.recall_replies(told, direct)
    standalone = (not asking and (situation in ("technical", "task") or "make" in reading.cues)
                  and not re.search(r"\b(?:my|me|mine|our|remember|earlier|before)\b", own, re.I))
    # A named relative or a follow-up can resolve to a different stored key.
    # In that case avoid telling the model the user has never mentioned it.
    prompt_question = asking if not replies or replies == (facts.NOT_TOLD,) else None
    of_them, said_before = [facts.block([] if standalone else told, now, asking=prompt_question)], False
    if on["history"]:
        day_options = {"include": lambda t: not t["detail"].get("preference") and cues.attributable(t["said"])}
        if extended:
            skipped = omit | {r["id"] for r in recalled}
            day_options["include"] = lambda t: memory.eligible(t, tag, since, now, skipped) and len(t["said"]) <= lately.SAID_CHARS
        def day_lines():
            if standalone:
                return "", False
            return lately.context(db, person, now, thread=thread, surface=surface,
                                  skip=[r["question"] for r in looked_up], **day_options)
        days, said_before = day_lines()
        of_them.append(days)
    answers_to = bool(reading.cues & {"pushback", "correction"})
    waiting = asked is not None and all(r["question"] != asked for r in looked_up)
    alone = answers_to and previous is None and (waiting or not looked_up)
    opening_text = compose.opening(asked if waiting else None) if alone else ""
    verdict = None
    nothing_to_weigh = alone and (len(text.split()) <= 4 or judge.bare(text))     # "no, it's 12", about nothing said here
    if on["judge"] and not replies and not nothing_to_weigh and (found.claims or "pushback" in reading.cues):
        about = () if previous is None and not looked_up else recent if previous else [{"said": looked_up[0]["question"], "reply": looked_up[0]["answer"]}]
        verdict = judge.weigh(gateway, text, about, timeout=SPOKEN_JUDGE if spoken else judge.TIMEOUT)
    plain = reading if on["cues"] else cues.Reading(frozenset(), "casual")
    system = compose.system(name=NAME, reading=plain, situation=situation if on["cues"] else "casual", levels=levels,
                            notes=kept, length=length, spoken=spoken,
                            verdict=verdict, can=_abilities(db, person, surface, now))
    if move.guidance:
        system += "\n\n" + move.guidance
    if replies:
        system += ("\n\nAnswer only the personal question in a single short reply. Use only what they told you. "
                   "The date they mentioned something does not establish when it happened.")
    examples = not move.quiet and "sum" not in reading.cues and not move.brief
    if extended:
        room = gateway.cfg.max_context_tokens - min(TOKENS[length], gateway.cfg.max_output_tokens)
        messages, given, remembered, recent, recalled, held, counts = compose.fit(
            system_text=system, said=text, thread=recent, personal=of_them, recalled=recalled, held=held,
            research=looked_up, opening_text=opening_text,
            now=now, limit=room, examples=examples)
        if "days" in counts["dropped"]:
            said_before = False

        def valid():
            check = now + (time.monotonic() - started)
            cut = check - cfg["keep_days"] * 86400
            fresh = store.turns(db, person, thread=thread, limit=8, since=cut)
            return (context.dialogue_enabled(gateway, spoken=spoken) and gateway.cfg.model == model_at_start and (authorized is None or authorized())
                    and context.providers(db) == providers
                    and config.get(db, person) == cfg and lately.active_project(db, person, surface) == project
                    and memory.live(db, person, tag, cut, check, recalled)
                    and all(memory.current(db, i, project, check) for i in selected if (i["id"], i["statement"]) in held)
                    and facts.known(db, person) == told
                    and all(t in fresh for t in original)
                    and ("days" in counts["dropped"] or day_lines()[0] == days)
                    and (not looked_up or _research(db, person, original[0]["at"] - 3600 if original else now - 3600,
                                                    project) == looked_up))
    else:
        data = compose.background(recalled=recalled, now=now, known=[k for _, k in held], research=looked_up)
        remembered = "\n\n".join(p for p in (opening_text, data) if p)
        given = "\n\n".join(p for p in (*of_them, remembered) if p)
        messages = compose.messages(system_text=system, thread=recent, said=text, remembered=given, examples=not alone and examples)
    known = facts.Grounds(facts=tuple(told), words="\n".join([own, *(t["said"] for t in recent)]),
                          earlier="\n".join(t["said"] for t in recalled),
                          answer=replies[0] if replies else facts.answer(told, asking, now),
                          about=asking[0] if asking else "", message=own)
    steady = situation in ("technical", "task") or bool(reading.cues & {"pushback", "risk", "correction"})
    structure_ok = not spoken and (situation in ("technical", "task") or found.length == "full" or "make" in reading.cues) \
        and not (levels.get("formatting") and levels["formatting"].level < 0) or \
        (not spoken and bool(levels.get("formatting") and levels["formatting"].level > 0))
    grounds = grace.Grounds(given=" ".join(m["content"] for m in messages), person=known)
    heard = set(re.findall(r"[a-z]+", " ".join(m["content"] for m in messages[-1 - 2 * len(recent):]).lower()
                           + given.lower()))
    foreign = compose.EXAMPLE_THINGS - heard

    def look(reply):
        out, problems = grace.review(reply, words=compose.LENGTH[length], structure_ok=structure_ok, quoted=text, foreign=foreign, heard=bool(recent or remembered or told or said_before),
                                     held=alone or bool(verdict and verdict.doubted and verdict.right == "true"),
                                     risk="risk" in reading.cues, previous=previous["reply"] if previous else None)
        # If even the cleanest redraw borrowed a personal detail from a demonstration, do not release it.
        if "borrowed" in problems and move.name in ("acknowledge", "explore", "close"):
            return "", problems
        checked = move.finish(out)
        if out and not checked:
            problems.append("initiative")
        out, refused = grace.vet(checked, grounds)
        return out, problems + refused
    shown = {"text": "", "open": not replies and not extended and on_said is not None and "risk" not in reading.cues}

    def release(so_far):
        """The reply so far up to its last whole sentence, given to on_said once all of it passes every check."""
        if not shown["open"]:
            return
        if "[[" in so_far or "```" in so_far:      # a look-up offer or code: the rest comes with the whole reply
            shown["open"] = False
            return
        ends = list(grace.SENTENCE_END.finditer(so_far))
        whole = so_far[:ends[-1].start()].strip() if ends else ""
        if not whole or len(whole) <= len(shown["text"]):
            return
        if not watch.done():
            return                     # nothing is shown early before the danger reading has answered: a late one still counts
        if _seen(watch):
            shown["open"] = False      # it reads danger: the help is said instead, after the reply is drawn
            return
        out, problems = look(whole) if on["guard"] else grace.vet(whole, grounds)
        if problems or not out or not out.startswith(shown["text"]):
            shown["open"] = False      # a sentence fails a check: the reply ends with what was shown
            return
        shown["text"] = out
        on_said(out)
    try:
        # The first word within 15 s of the message, else the person is told the model is not answering (OPS-03)
        if extended and counts["estimate"] > room:
            raise InferenceError("context_overflow", "The required conversation exceeds the context window.")
        if extended and not valid():
            raise InferenceError("context_changed", "The conversation changed.")
        if saved_only and not held:
            # No guess, redraft or search for an absent, expired, rejected or over-budget source.
            said, offer, problems, drafts = memory.NO_MATCH, None, [], 0
        elif move.acknowledgement:
            said, offer, problems, drafts = move.acknowledgement, None, [], 0
        else:
            streamed = []
            said = _speak(gateway, messages, TOKENS[length], 0.2 if steady else TEMPERATURE,
                          SPOKEN_REPLY if spoken else REPLY_SECONDS,
                          max(1.0, trouble.SILENT_SECONDS - 1.0 - (time.monotonic() - started)),    # 1 s to say so
                          on_delta=(lambda piece: streamed.append(piece) or release("".join(streamed))) if shown["open"] else None)
            said, offer = grace.look_up(said)
            problems, drafts = [], 1
            if on["guard"]:
                said, problems = look(said)
                if problems and shown["text"]:
                    # sentences are shown already: the reply ends with them, every one of them checked (no fresh draft
                    # could start the same way)
                    said = shown["text"]
                elif problems and time.monotonic() - started < PATIENCE[bool(spoken)]:
                    # Draw again rather than ask for a rewrite: told to "say it better", a small model embroiders what the
                    # person told it. The first draft stays in the running, so this never makes a reply worse.
                    if extended and not valid():
                        raise InferenceError("context_changed", "The conversation changed.")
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
    except InferenceError as error:
        seen = _seen(watch)
        if seen or "risk" in reading.cues:
            return _danger(db, person, text, surface, voice_session, request, now, kind=seen or "self")
        if extended and error.code in ("context_overflow", "context_changed"):
            raise Unanswered("The required context is too long. Please shorten the message." if error.code == "context_overflow"
                             else "Memory changed while answering. Please try again.") from None
        if known.answer or asking:     # a question about what they told: their words (or that they told nothing), never research
            return _by_code(db, person, text, known.answer or facts.NOT_TOLD, situation, ["question"], surface,
                            voice_session, request, now)
        if not saved_only and for_research_without_model(text) and "heavy" not in reading.cues:    # only a question about the world
            return None
        # "My dog died" must not become a web search because the model is down: it is said, and nothing is sent anywhere
        # and code cannot tell for certain that it is not about danger: the line of where to turn follows (text F)
        raise Unanswered(danger_help.where_to_turn(text, trouble.said("model_silent") if error.code == "timeout"
                                                   else UNANSWERED)) from None
    # A correct fragment can be followed by an invented story, even in the
    # same sentence. Hold these short answers until we have the entire draft.
    if replies:
        offer = None
        if said.strip().casefold() not in {reply.casefold() for reply in replies}:
            said = replies[0]
            if "unsupported_personal" not in problems:
                problems.append("unsupported_personal")
    said, refused = grace.vet(said, grounds)            # the checks on claims hold with the guard off too
    problems += [r for r in refused if r not in problems]
    # the reply is drawn: the danger reading has long answered, or it may take as long as the reply could (review 2, N3)
    seen = _seen(watch, limit - (time.monotonic() - started))
    if seen:
        # A single model flag can conflict with an otherwise ordinary local conversation.
        # Direct warnings, serious context, research and model failures keep the first verdict.
        # Streaming was held back above. No cleared draft may offer to send anything to the web.
        remaining = limit - (time.monotonic() - started)
        if (hit is not None or situation == "heavy" or not said or found.to != "talk"
                or not route.clearly_ordinary(gateway, text, safety_previous, reading, remaining)):
            return _danger(db, person, text, surface, voice_session, request, now, kind=seen)
        offer = None
    if not said and "risk" in reading.cues:
        return _danger(db, person, text, surface, voice_session, request, now)
    said = said or grace.NOTHING_LEFT         # every draft refused: never a web search in its place
    left_out = []
    if move.quiet or move.blocked:
        offer = None
    if offer:          # SEC-02: words only earlier talk holds, and a self-disclosure's names, never leave unseen
        # what they told and the last days' lines too: a fact or a file may be older than `earlier` or not be in it
        told_lines = [f"{r['value']} {r['said']}" for r in told] + [l for l in "\n".join(of_them[1:]).splitlines() if l.startswith("- ")]
        offer, left_out = screened(offer, text, privacy_history, "\n".join([remembered or "", *told_lines]))
    detail = {"cues": sorted(reading.cues), "read": asdict(found), "words": len(said.split()), "problems": problems,
              "drafts": drafts, "shown_early": bool(shown["text"]), "judged": verdict and verdict.right, "style": {k: [v.level, v.source] for k, v in levels.items() if v.level},
              "delivery": delivery.plan("answer" if "sum" in reading.cues else move.name, situation, said, levels, selected_delivery),
              "move": move.name, "preference": bool(reading.directives),
              "habit_ids": {d: v.evidence[0] for d, v in levels.items() if v.source == "habit" and drafts},
              "recalled": len(recalled), "seconds": round(time.monotonic() - started, 2),
              **({"left_out": left_out} if left_out else {})}
    if extended:
        detail["context"] = counts | {"history": method, "selection": reason, "knowledge": len(held)}
        detail["project_scope"] = tag
    with instance_store.write(db):
        if extended and not valid():
            raise Unanswered("Memory changed while answering. Please try again.")
        turn_id = _add(db, person=person, thread=thread, surface=surface, said=text, reply=said, situation=situation,
                       detail=detail, look_up=offer, voice_session=voice_session, request=request, now=now)
        facts.remember(db, person, turn_id, text, now)           # what they told about themselves, in their words
        if answers_to and held:     # they dispute what rests on knowledge: it is marked to be checked again (CONN-12)
            from ..webcortex import premises
            for kid, _ in held:
                premises.mark(db, "knowledge", kid, "premise_contradicted", {"kind": "turn", "id": turn_id}, now)
        if cfg["learn"] or any(d.source == "said" for d in reading.directives):
            learn.observe(db, person=person, thread=thread, turn_id=turn_id, reading=reading, text=text,
                          after_reply=previous is not None, now=now, told_only=not cfg["learn"])
            learn.recheck(db, now)
        instance_store.bump_state_version(db)
    return _public({"id": turn_id, "thread": thread, "reply": said, "situation": situation, "look_up": offer, "detail": detail},
                   [f"{style.DIMENSIONS[d.dimension][0]}: {style.Level(d.dimension, d.direction, 'now').words}"
                    for d in reading.directives if d.direction and d.scope != "thread"])


# Said when no answer model is set up, on every surface (console, Pocket, voice and the command line) alike: plain words
# (a voice reads the command as words), what is wrong, how to set it up, and that questions still work.
# Day 1 package 5 (UAT-08): a request to act while no folder is allowed: what to do, by code, with the page's link
ALLOW_FIRST = "Allow a folder first: open Allowed places in the Menu, choose the folder, and ask again."
ALLOW_FIRST_LINK = {"href": "#places", "label": "Allowed places"}
NO_MODEL = ("I can't talk yet: no answer model is set up on your machine. To add one, run nsf setup --with model in a "
            "terminal on your machine. Questions about the world asked in English still work: ask one and I'll look "
            "it up.")      # in English: the cues read English only, and a message they cannot read is never sent
NO_MODEL_NO_WEB = NO_MODEL.partition(" Questions about")[0] + " Web research is switched off too, so I can't look things up either."
TALK_OFF = "Conversation is switched off in How we talk."
PAST_LIMIT = "That's all the replies I can give this hour."
NO_MODEL_LABEL = NOT_KEPT_LABEL = "Nothing was looked up or kept"
# A message with any of these cues is about the person, a request or a reply to Neuro: never research without a model
NOT_THE_WORLD = frozenset({"personal", "make", "opinion", "heavy", "about_neuro", "company", "greeting", "farewell",
                           "thanks", "humour", "pushback", "correction", "critique", "risk"})


def for_research_without_model(text) -> bool:
    """Whether a message, read without a model, is a question about the world: a question or "look up …" with none of
    the cues of something about the person, a request or talk (NOT_THE_WORLD). A self-disclosure, a remark, a request
    for an action and a question about the person's own past never are (DAY1-01, DAY1-M02, CONN-09). Nor is a message
    the cues cannot read, one not in English (danger_help.language): privacy first, it is never sent (Day 1 review)."""
    if not readable(text):
        return False
    from ..webcortex import intent
    found = cues.read(text.replace("？", "?")).cues
    if intent.local_only(text) or found & NOT_THE_WORLD or _LOCAL.search(text):
        return False
    if not found & {"question", "look_up"} and not intent.public_lookup(text):
        return False
    from ..webcortex import orchestrator   # an action opener, after "please" or "can you": a request, not a question;
    # the person's own files (Day 1 package 5, the words action recognition reads): never a web search
    return not orchestrator.opens_as_action(text) and not orchestrator.names_own_files(text)


def readable(text) -> bool:
    """Whether the cues (English only) can read `text`: it is in English by its everyday words, or, when its words tell
    no language, it is written in plain English letters only (no "é", "ß", Cyrillic or Chinese)."""
    from . import danger_help
    found = danger_help.language(text)
    plain = not any(c.isalpha() and not c.isascii() for c in text)
    if found == "en" or (found is None and plain):
        return True
    if not plain or found is None:
        return False
    # in plain letters a few English words are other languages' too ("was", "die"): English wins on its common words
    from .cues import _flat
    seen = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", _flat(text))
    return sum(w in _ENGLISH_COMMON or w in danger_help._ENGLISH for w in seen) >= sum(w in danger_help._SETS[found] for w in seen)


_ENGLISH_COMMON = frozenset("""a an the of in on at to for from with by about as and or but not no is are was were be been
do does did have has had can could will would should shall may might must what when where who whom whose why how which
this that these those it its there here first last new old many much more most long far""".split())


# Words of the person's own machine: a question about them is an action on an allowed place, never a web search.
_LOCAL = re.compile(r"(?<!\w)(?:files|folders?|director(?:y|ies)|downloads|documents|desktop|home folder|"
                    r"[\w-]+\.(?:txt|pdf|docx?|xlsx?|csv|md|jpe?g|png))(?!\w)", re.IGNORECASE)


def _without_model(db, person, text, surface, voice_session, request, now, why=None) -> dict | None:
    """No answer model: someone in danger is answered (_danger); a question about the world goes to research (None, as
    before); anything else gets NO_MODEL, and nothing is sent anywhere or kept (DAY1-01: a self-disclosure became a web
    search). An action request is never a search either: it gets the same sentence."""
    hit = cues.danger(text)
    if hit is not None:
        return _danger(db, person, text, surface, voice_session, request, now, kind=hit.kind)
    if for_research_without_model(text):
        return None
    from ..webcortex import orchestrator     # an action the owner may ask for here takes its own path, as before
    if person == store.OWNER and surface in ("console", "voice", "cli") and orchestrator.asks_for_action(
            db, text, now, origin=surface):
        return None
    from ..webcortex import state
    said = NO_MODEL if state.get_config(db).enabled else NO_MODEL_NO_WEB
    if why is not None:          # no conversation for another reason (N4, N5): the same rule, its own first sentence
        said = why + said[said.index(" Questions about"):] if " Questions about" in said else \
            why + said[said.index(" Web research is"):]
    # code cannot tell for certain that a message is not about danger: the line of where to turn follows (text F)
    said = danger_help.where_to_turn(text, said)
    return {"kind": "talk", "said": said, "label": NO_MODEL_LABEL, "turn": None, "thread": None,
            "situation": "casual", "look_up": None, "learned": [], "risk": False, "no_model": True}


def _first(db, text, now, *, person, surface, voice_session, request, gateway) -> dict | None:
    """What is answered before anything else, by code, in every state of the switches and the model: someone in danger
    (the phrase list: sure words always, unsure ones when no model can settle them) gets the help text, never research
    or an action; a question about the time or the date gets the machine's clock (clock.py)."""
    hit, talk = cues.danger(text), config.get(db, person)["talk"]
    if hit is not None and (hit.sure or not talk or gateway is None and _gateway(db) is None):
        return _danger(db, person, text.strip(), surface, voice_session, request, now, kind=hit.kind)
    said = clock.answer(text, now) if talk else None
    return None if said is None else _by_code(db, person, text.strip(), said, "casual", ["clock"], surface, voice_session,
                                              request, now)


def _allow_first(db, person, text, surface, voice_session, request, now) -> dict | None:
    """Day 1 package 5 (UAT-08): the owner asks to do something with their own files (a request, with words that name
    them) and no eligible action is available: explain the folder or settings issue with the page's link. Without a model the
    no-model sentence comes first (an action needs the model too); a request about anything else is the model's."""
    if person != store.OWNER or surface not in ("console", "voice", "cli") or cues.danger(text) is not None:
        return None
    from ..webcortex import orchestrator
    reason = orchestrator.file_refusal(db, text, now, surface=surface)
    if not reason:
        return None
    return _by_code(db, person, text.strip(), reason, "casual", ["allow_first"], surface, voice_session, request,
                    now) | {"link": dict(ALLOW_FIRST_LINK)}


def _danger(db, person, text, surface, voice_session, request, now, *, kind="self") -> dict:
    """Someone who may be in danger is answered with the fixed words of danger_help.py for this kind of danger only, never
    an error message, a web search or the model's own words: in development the local model, told to add a caring line
    after them, answered a question about a lethal amount and asked about the "last thing you're letting go of". Said
    again in the same conversation, the shorter reminder. Kept as an exchange only for a person who has conversation on:
    one who switched it off is helped, and nothing of it is kept."""
    if not config.get(db, person)["talk"]:
        said = danger_help.text_for(text, kind=kind)
        return {"kind": "talk", "said": said, "label": NOT_KEPT_LABEL, "turn": None, "thread": None, "situation": "heavy",
                "look_up": None, "learned": [], "risk": True, "left_out": []}
    last = store.turns(db, person, thread=store.thread_for(db, person, now), limit=1)
    said = last[-1]["reply"] if last else ""
    again = said if said.endswith(tuple(danger_help.TEXT.values())) or said in danger_help.AGAIN.values() else None
    return _by_code(db, person, text, danger_help.text_for(text, kind=kind, again=again), "heavy", ["heavy", "risk"],
                    surface, voice_session, request, now)


def _watch(gateway, text, previous, limit):
    """The model's danger reading of `text` (route.in_danger), started now in a thread of its own so that it runs beside
    the routing, the memory and the reply, for at most `limit` seconds (the reply's own); _seen() takes its answer."""
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        return pool.submit(route.in_danger, gateway, text, previous, limit)
    finally:
        pool.shutdown(wait=False)        # the thread ends with its one call, which has its own limit


def _seen(watch, wait=route.DANGER_TIMEOUT) -> str | None:
    """The danger reading's answer: a kind, "" for none, or None when it could not tell within `wait` seconds more (at
    least route.DANGER_TIMEOUT). Before the reply is drawn (unsure words, a question for research) a None takes the safe
    side; after it, the reading may take as long as the reply could, and a late kind still replaces the reply. A None then
    leaves the reply as it is; an error text carries the line of where to turn (text F)."""
    try:
        return watch.result(timeout=max(wait, route.DANGER_TIMEOUT))
    except Waited:
        return None


def _by_code(db, person, text, said, situation, read, surface, voice_session, request, now) -> dict:
    """A reply code wrote, kept as an exchange like any other."""
    thread = store.thread_for(db, person, now)
    detail = {"cues": read, "problems": [], "drafts": 0, "words": len(said.split()), "seconds": 0.0}
    with instance_store.write(db):
        turn_id = _add(db, person=person, thread=thread, surface=surface, said=text, reply=said, situation=situation,
                       detail=detail, voice_session=voice_session, request=request, now=now)
        instance_store.bump_state_version(db)
    return _public({"id": turn_id, "thread": thread, "reply": said, "situation": situation, "look_up": None, "detail": detail}, ())


def danger_reply(db, text, now, *, person, surface, voice_session=None, request=None) -> dict | None:
    """The reply to words the phrase list reads as danger, sure or not, which needs no model, or None: for what nothing
    else answers (a family past its hourly number of replies, a message sent with an explicit kind of research or action).
    Whatever the switches say, those words are never researched or acted on."""
    hit = cues.danger(text)
    if hit is None:
        return None
    return _danger(db, person, text.strip(), surface, voice_session, request, now, kind=hit.kind)


def past_limit(db, text, now, *, person, surface, voice_session=None, request=None) -> dict | None:
    """What a family past its hourly number of replies still gets: the reply to someone in danger (danger_reply); with
    talk on and no answer model, what it gets within the limit (_without_model: only a question about the world is
    researched, Day 1 review); else None (research's path, as before)."""
    helped = danger_reply(db, text, now, person=person, surface=surface, voice_session=voice_session, request=request)
    if helped is not None:
        return helped
    from . import door        # what keeps the path it had before conversation (a resume, a project) keeps it here too
    if door.kept(db, text, None, now, person=person):
        return None
    # N4: no conversation answers past the limit, with a model too: only a question about the world may be researched
    why = TALK_OFF if not config.get(db, person)["talk"] else None if _gateway(db) is None else PAST_LIMIT
    return _without_model(db, person, text.strip(), surface, voice_session, request, now, why=why)


def _abilities(db, person, surface, now) -> str:
    """What this person may have done from this surface now (compose.abilities): web research on or off, and, for the
    owner, the places allowed for actions."""
    from ..webcortex import orchestrator, state
    try:
        research = state.get_config(db).enabled
        places = orchestrator.granted_places(db, now, origin=surface) if person == store.OWNER else []
    except Exception:  # noqa: BLE001 - an unreadable setting is said as the narrower case, never a reason talk fails
        research, places = False, []
    return compose.abilities(research=research, places=places)


def _length(read, levels) -> str:
    """The moment's length: what the person asked for themselves holds whatever the moment (a "keep it short" makes every
    reply a line or two); what was learned from habit moves it one step."""
    order = ("line", "few", "full")
    level = levels.get("length")
    step = level.level if level else 0
    if step and level.source != "habit":
        return order[0] if step < 0 else order[2]
    return order[max(0, min(2, order.index(read) + (step > 0) - (step < 0)))]


def _public(row, learned) -> dict:
    """The reply as the surfaces get it. `applied`: one plain line for each learned habit this reply used (Day 1 package
    8), shown only where the person unfolds the reply's details."""
    from ..instance import learning_gate
    applied = [learning_gate.applied_words(d, level) for d, (level, source) in
               (row["detail"].get("style") or {}).items() if source == "habit" and d in style.DIMENSIONS]
    return {"kind": "talk", "said": row["reply"], "label": LABEL, "turn": row["id"], "thread": row["thread"],
            "situation": row["situation"], "look_up": row["look_up"], "learned": list(learned), "applied": applied,
            **({"delivery": {**row["detail"]["delivery"], "turn": row["id"]}} if row["detail"].get("delivery") else {}),
            "risk": "risk" in row["detail"].get("cues", ()), "left_out": list(row["detail"].get("left_out") or ())}


_WORD = re.compile(r"[^\W_][\w'’-]*")


def screened(offer, text, earlier=(), background="") -> tuple:
    """(the look-up a reply offers, without what must not leave unseen; the words taken out, in order). Taken out, in
    every state: every content word of a clause in which the person speaks of themselves (disclosing, below) and every
    capitalised word or number of a message with the personal cue (this one or an earlier one); every word of the
    offer found in a message the cues cannot read (not English); and every word that only earlier talk holds (the
    person's earlier messages, the replies, what was recalled), not this message. The page shows them, and the person
    may type them back (SEC-02)."""
    from ..instance import forgetting
    now_words = {_stem(w) for w in forgetting._words(text)[0]}
    private, before, unread = set(), set(), []
    mine_now = disclosing(text) if readable(text) and "personal" in cues.read(text).cues else set()
    asked_now = {_stem(w) for w in forgetting._words(text)[0]} - mine_now    # what this message asks, kept as asked
    for said in [text, *(t["said"] for t in earlier)]:
        if not readable(said):
            unread.append(said.casefold())
        elif "personal" in cues.read(said).cues:
            content = route.tokens(said)
            private |= {_stem(w) for w in _WORD.findall(said)
                        if any(c.isdigit() for c in w) or (w[0].isupper() and w.lower() in content)}
            private |= disclosing(said)
    for t in earlier:
        before |= forgetting._words(t["said"])[0] | forgetting._words(t["reply"])[0]
    before = {_stem(w) for w in before | forgetting._words(background or "")[0]}
    out = []

    def leave(m):
        word = m.group(0)
        stem = _stem(word)
        if (stem in private and (stem in mine_now or stem not in asked_now)) or (
                stem in before and stem not in now_words) or any(_in(word, u) for u in unread):
            if word not in out:
                out.append(word)
            return ""
        return word
    question = re.sub(r"\s+([,.;:?!])", r"\1", _WORD.sub(leave, offer))       # its own punctuation stays
    question = " ".join(re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", question).split()).strip(" ,;:")
    return (question if forgetting._words(question)[0] else None), out


_FIRST_PERSON = re.compile(r"(?<![\w'’])(?:i|i['’](?:m|ve|d|ll)|im|me|my|mine|myself|we|we['’](?:re|ve|d|ll)|us|our|"
                           r"ours|ourselves)(?![\w'’])", re.IGNORECASE)
_ASKING = re.compile(r"^\W*(?:what|why|how|when|where|who|whom|whose|which|is|are|was|were|do|does|did|can|could|"
                     r"should|would|will|any|anything)\b", re.IGNORECASE)


def _of_self(clause) -> bool:
    """Whether the person speaks of themselves in `clause`: "tell me" and "let me know" only say whom to answer."""
    return bool(_FIRST_PERSON.search(cues._ANSWER_ME.sub(" ", clause)))


def disclosing(said) -> set:
    """The stems of every content word of the clauses of `said` in which the person speaks of themselves, whatever their
    case: a clause with a first-person word; a clause after it that neither speaks of the person nor asks something
    goes on with it ("i'm sam, a nurse in leeds"); a clause of the person's that has no content word of its own ("i'm
    on it") makes the clause before it theirs."""
    clauses = [c for c in re.split(r"[.!?;,\n]+", said) if c.strip()]
    asked = [bool(_ASKING.match(c)) for c in clauses]
    own = [_of_self(c) for c in clauses]
    for i in range(1, len(clauses)):
        if not own[i] and not asked[i] and own[i - 1]:
            own[i] = True
    for i in range(1, len(clauses)):
        if own[i] and not route.tokens(_FIRST_PERSON.sub(" ", clauses[i])):
            own[i - 1] = True
    return {_stem(w) for c, mine in zip(clauses, own) if mine for w in route.tokens(_FIRST_PERSON.sub(" ", c))} | {
        w.lower() for c, mine in zip(clauses, own) if mine for w in _WORD.findall(c) if any(ch.isdigit() for ch in w)}


_OWNED_NAME = re.compile(r"(?<![\w'’])(?:my|our)\s+(?:\w+\s+)?([A-Z][\w'’-]*|\w*\d[\w-]*)")


def withheld(text) -> tuple | None:
    """A question research would take, read for a self-disclosure (G3): None when it holds none (it goes as typed);
    else (the question without it, or None when nothing of it is left; the words left out, as written). A clause
    that tells something about the person ("I have HIV", "i'm sam, a nurse in leeds", "my husband Tomvar hits me")
    goes whole; in a clause that asks, a name or number after "my" goes ("why is my HIV viral load high?"). A
    question with "I" or "my" that tells nothing ("how do I boil an egg", "why is my bread flat") goes as typed."""
    if not readable(text) or "personal" not in cues.read(text).cues:
        return None
    parts = re.split(r"([.!?;,\n]+)", text)
    clauses, marks = parts[0::2], parts[1::2] + [""]
    asked = [bool(_ASKING.match(c)) for c in clauses]
    own = [_of_self(c) for c in clauses]
    tells = [o and not a for o, a in zip(own, asked)]
    for i in range(1, len(clauses)):
        if clauses[i].strip() and not own[i] and not asked[i] and tells[i - 1]:
            tells[i] = True                       # "i'm sam, a nurse in leeds"
    for i in range(1, len(clauses)):
        if tells[i] and not route.tokens(_FIRST_PERSON.sub(" ", clauses[i])):
            tells[i - 1] = True                   # "does biktarvy cause weight gain? i'm on it"
    left, kept = [], []
    for clause, mark, told in zip(clauses, marks, tells):
        if told:
            left += [w for w in _WORD.findall(clause) if w.lower() in route.tokens(clause) or any(c.isdigit() for c in w)]
            continue
        named = [m.group(1) for m in _OWNED_NAME.finditer(clause)]
        left += named
        for word in named:
            clause = re.sub(rf"(?<![\w'’]){re.escape(word)}(?![\w'’])", "", clause)
        kept.append(clause + mark)
    if not left:
        return None
    question = " ".join("".join(kept).split()).strip(" ,;:")
    question = re.sub(r"\s+([,.;:?!])", r"\1", question)
    return (question if route.tokens(question) else None), list(dict.fromkeys(left))


def _in(word, text) -> bool:
    """Whether `word` is in `text` (casefolded): as a whole word, or anywhere for a script written without spaces."""
    w = word.casefold()
    if any(c.isalpha() and not c.isascii() and ord(c) >= 0x2E80 for c in w):     # CJK and the like
        return w in text
    return w in {x.casefold() for x in _WORD.findall(text)}


def _stem(word) -> str:
    """A word's plain form for comparison: lower case, without a plural or possessive ending ("nurses", "Sam's")."""
    w = word.lower().removesuffix("'s").removesuffix("’s")
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


__all__ = ["LABEL", "answer", "available"]
