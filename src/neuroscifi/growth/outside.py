"""Looking outside for how a missing capability is usually done (CONTINUAL, spec 10): two steps of an opportunity of kind
`research`, noted beside the one whose skill failed, which is never touched. A Rest period submits, or a Sleep cycle, which
also takes it from its own tasks and from the night's exploration limit (sleep/phases.py `_Night`); that limit says nothing
of Rest. Both are off until the owner's recorded enablement of autonomous research, and until then the look holds with one
written abstention.

What is sent: `query(...)`, words of the fixed lists of vocab.py chosen by one word of nervous.learn.EFFECTS and the type of
source the look is for (a tool's manual, a repository, a paper: one a look, one after the other). No function here takes a
request, a path, a file's or a project's name, and what rests on a project is never looked for. The task goes through
autonomous research's one admission, its ledgers and its privacy screen, then growth's own count of the day.

What comes back is read as data: the addresses of a closed list of hosts, a digest of the text, and which of a fixed list
of phrases it holds. A page in which the injection scan finds an instruction gives no hint. A hint says which variants a
later sandbox trial of a skill that does the same tries first (`flavours`); it is evidence of nothing. A source whose hint
a trial took is named by that acquisition under the role `hint` (`tried`), never as evidence.
"""
from __future__ import annotations

import hashlib
import re
from urllib.parse import urlsplit

from ..instance import store as instance_store
from ..instance.errors import Conflict, ValidationError, WritesPaused
from . import budgets, discovery, forecasts, process, queue, store, vocab
from .process import Result, Stopped

HOUR, DAY = 3600.0, 86400.0
KEEP = 30 * DAY                                     # a look that could not be carried out by then expires
APART = 2 * DAY                                     # between two looks for the same (budgets counts an opportunity so, too)
# what an acquisition ended with that a look outside may help with: its skill was tried and did not hold, or none was made
FAILED = ("trial_failed", "insufficient", "not_inducible")
_CAPABILITY = "capability:"                         # webcortex.autonomy.CAPABILITY
_READABLE = ("completed", "partial")
_FINISHED = (*_READABLE, "failed", "cancelled")
_REPOSITORIES = ("github.com", "gitlab.com", "codeberg.org")
_PAPERS = ("arxiv.org", "doi.org", "aclanthology.org", "usenix.org")
_TOOLS = ("docs.python.org", "man7.org", "gnu.org", "pandas.pydata.org", "jqlang.org", "pypi.org", "pubs.opengroup.org")
_ARXIV = re.compile(r"/(?:abs|pdf|html)/(\d{4}\.\d{4,5})(v\d{1,2})?(?:\.pdf)?")


# ---- what may be asked -----------------------------------------------------------------------------------------------

def query(type: str, operation: int, shape: int, name: int) -> str:
    """The words of one look: a template of vocab.TEMPLATES and three places in its lists."""
    places = {"operation": (operation, vocab.OPERATIONS), "shape": (shape, vocab.SHAPES), "name": (name, vocab.PUBLIC_NAMES)}
    for place, words_of in places.values():
        if isinstance(place, bool) or not isinstance(place, int) or not 0 <= place < len(words_of):
            raise ValueError("a query is built from places in the fixed lists")
    if type not in vocab.TEMPLATES:
        raise ValueError("a query has a template of the fixed list")
    return vocab.TEMPLATES[type].format(**{k: words_of[place] for k, (place, words_of) in places.items()})


def effect_of(db, held: dict) -> str | None:
    """What the requests an opportunity rests on did, as one word of vocab.LOOKS; None when nothing may be asked: it is a
    project's, or the word is not known."""
    from ..nervous import learn

    evidence = [(kind, ref) for _role, kind, ref in store.refs(db, "opportunity", held["id"], "evidence")]
    if held["project_digest"] is not None or not evidence:
        return None
    try:
        if store.project_of(db, evidence) is not None:  # (tagged since it was noted)
            return None
    except ValidationError:                             # (some of it a project's)
        return None
    episodes = [ref for kind, ref in evidence if kind == "episode" and db.execute(  # (what failed did nothing that says)
        "SELECT 1 FROM nervous_episodes WHERE id=? AND outcome='verified'", (ref,)).fetchone()]
    effect = learn.effect(db, episodes)
    return effect if effect in vocab.LOOKS else None


# ---- when ------------------------------------------------------------------------------------------------------------

def note(db, now: float) -> None:
    """One look for an acquisition that failed on the person's own files, for one type of source: the next that neither it
    nor, in the last KEEP seconds, anything that does the same was looked for in (vocab.LOOKS has their order). No look
    follows another for the same before APART, or while that is open, or once a skill does what failed."""
    # (every look and all that is in use, for what is missed there is looked for again; of the needs only the newest)
    looks = store.opportunities(db, kind="research", limit=None)
    done, recent = {o["digest"] for o in store.opportunities(db, states=("active",), limit=None)}, None
    for need in store.opportunities(db):
        if need["kind"] not in process.ACQUIRED or need["decision_reason"] not in FAILED or need["digest"] in done \
                or need["environment"] != "files" or need["depth"] >= vocab.MAX_DEPTH \
                or process.standing(db, need, now):
            continue
        effect = effect_of(db, need)
        if recent is None:
            recent = [(effect_of(db, o), o) for o in looks if o["created_at"] > now - KEEP]
        same = [o for of, o in recent if of == effect]
        if effect is None or any(o["state"] in vocab.UNDECIDED_STATES or o["created_at"] > now - APART for o in same):
            continue
        looked = {_turn(o) for o in same + [o for o in looks if o["parent"] == need["id"]]}
        turn = next((n for n in range(len(vocab.LOOKS[effect])) if n not in looked), None)
        if turn is None:
            continue
        with store.transaction(db):
            noted = process.notice(db, kind="research", source="rejected_candidate", environment=need["environment"],
                                   env_class=need["env_class"], effect_class=need["effect_class"], shape={"look": turn},
                                   evidence=[("episode", r) for _, k, r in store.refs(
                                       db, "opportunity", need["id"], "evidence") if k == "episode"],
                                   now=now, parent=need["id"], depth=need["depth"] + 1, counts={"look": turn})
            if noted.how == "new":
                store.update(db, noted.id, now, expires_at=now + KEEP)
                recent.append((effect, store.get(db, noted.id)))


def _turn(look: dict) -> int:
    """Which of the queries of vocab.LOOKS a look asks: its place there."""
    return look["shape"].get("look", 0)


def permitted(db, cap: int) -> bool:
    from ..webcortex import autonomy, state

    return cap > 0 and state.get_config(db).enabled and autonomy.enabled(db)


def go_on(db, held: dict, now: float, cap: int) -> None:
    """Queue the next step of a look, or end it. Not permitted: it holds without a step, and one abstention says so."""
    if process.standing(db, held, now):
        return
    ended = {s["kind"]: s for s in queue.steps(db, opportunity_id=held["id"]) if s["state"] in ("done", "failed")}
    failed = next((s["why"] for s in ended.values() if s["state"] == "failed"), None)
    if failed is not None or "harvest" in ended:
        found = failed is None and ended["harvest"]["effect"]["sources"]
        process.close(db, held["id"], "inactive", failed or ("harvested" if found else "nothing_found"), now)
    elif "research" in ended:
        process.queue_step(db, held["id"], "harvest", now)
    elif permitted(db, cap):
        if held["hold"] == "research_off":
            store.update(db, held["id"], now, hold="")
        process.queue_step(db, held["id"], "research", now)
    elif held["hold"] != "research_off":
        with store.transaction(db):
            store.update(db, held["id"], now, hold="research_off", next_step="research")
            if not any(f["opportunity_id"] == held["id"] for f in forecasts.forecasts(db, kind="abstain")):
                forecasts.commit(db, kind="abstain", subject="research", check_word="step_finished", now=now,
                                 expires_at=held["expires_at"] or now + KEEP, inputs={"research_off": 1},
                                 version="fixed_value", opportunity_id=held["id"])


# ---- the step that asks ------------------------------------------------------------------------------------------------

def _tag(step: dict) -> str:
    return f"growth:{step['id']}"


def submitted(worker, step):
    """The probe: whether the task of this step was submitted, from its tag, or from the day's record when the task was
    forgotten since."""
    from ..webcortex import orchestrator

    db, today = worker.db, worker.day()
    if orchestrator.by_request(db, None, _tag(step)) is None:
        digest = store.get(db, step["opportunity_id"])["digest"]
        if not any(digest in budgets.day(db, name)[1] for name in (today, worker.yesterday())):
            return None
    return {"submitted": 1}


def submit(worker, step, renew) -> Result:
    from ..webcortex import autonomy, orchestrator, state

    db, now, tomorrow = worker.db, worker.now, worker.tomorrow()
    held, night = store.get(db, step["opportunity_id"]), worker.night if worker.mode == "sleep" else None
    if not permitted(db, worker.research):
        raise Stopped("research_off", tomorrow)
    if not worker.may_look():                               # (spent since the step was chosen)
        raise Stopped("budget", now + HOUR)
    effect = effect_of(db, held)
    if effect is None:
        return Result(state="failed", why="not_asked")
    words = query(*vocab.LOOKS[effect][_turn(held)])
    admitted = autonomy.admission(db, now, path=worker.mode, offered=[{
        "kind": "capability", "key": _CAPABILITY + held["digest"], "statement": words, "mode": "quick_lookup",
        "info_gain": 1.0, "signals": {"gap": 1.0}}])
    if admitted["gate"] or not admitted["chosen"]:
        raise Stopped("budget", tomorrow)
    if autonomy.full(db, now):
        raise Stopped("unavailable", now + HOUR)
    (pick,) = admitted["chosen"]
    cfg = state.get_config(db)
    try:
        prepared = orchestrator.prepare(db, words, now, mode=pick["mode"], origin="curiosity", nervous_offer=False,
                                        budget=night.budget(cfg.budget_for(pick["mode"])) if night else None)
        admissible = autonomy.sleep_admissible(db, now) if cfg.sleep_reserve else None
        with instance_store.write(db):
            queue.assert_held(db, step["id"], worker.holder)
            if effect_of(db, held) != effect:               # (tagged, or forgotten, while it was prepared)
                raise Stopped("unavailable", tomorrow)
            if orchestrator.duplicate(db, prepared) is not None:
                raise Stopped("unavailable", now + HOUR)
            orchestrator._within_task_count(db, now, admissible=admissible)
            if not budgets.charge_research(db, worker.day(), held["digest"], worker.research,
                                           elapsed=min(max(1 - (tomorrow - now) / DAY, 0.0), 1.0)):
                raise Stopped("budget", tomorrow)
            task = orchestrator.insert(db, prepared | {"request": _tag(step)}, now)
            state.log_event(db, task, "decision", {"autonomy": autonomy.decision_inputs(pick, admitted)}, now)
            store.add_ref(db, "opportunity", held["id"], "task", "task", task)
            refused = night.take(held["id"], _CAPABILITY + held["digest"], task, now) if night is not None else ""
            if refused:
                raise Stopped(refused, now + HOUR if refused == "budget" else None)
            instance_store.bump_state_version(db)
    except autonomy.BudgetRefused:
        raise Stopped("budget", tomorrow) from None
    except (Conflict, WritesPaused):
        raise Stopped("unavailable", tomorrow) from None
    except ValidationError:                                 # the privacy screen, or an allowance held by running tasks
        if orchestrator.screen(db, words, orchestrator.screening(db, cfg, "curiosity"), fence=True):
            return Result(state="failed", why="not_asked")
        raise Stopped("budget", tomorrow) from None
    return Result({"submitted": 1})


# ---- the step that reads -----------------------------------------------------------------------------------------------

def identity(url) -> tuple[str, str, str] | None:
    """(type, the origin as 32 hex, the version its address states) of an address on the closed list of hosts, else None."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").removeprefix("www.")
    except (TypeError, ValueError):
        return None
    if parts.scheme not in ("http", "https"):
        return None
    at, version = [p for p in parts.path.split("/") if p], ""
    if host in _REPOSITORIES:
        if len(at) < 2:
            return None
        kind, origin = "repository", "/".join(at[:2]).lower().removesuffix(".git")
    elif host in _PAPERS:
        paper = _ARXIV.fullmatch(parts.path) if host == "arxiv.org" else None
        kind, origin, version = "paper", paper[1] if paper else "/".join(at), (paper and paper[2]) or ""
    elif host in _TOOLS:
        kind, origin = "tool", "/".join(at)
    else:
        return None
    return kind, hashlib.sha256(f"{host}/{origin}".encode()).hexdigest()[:32], version


def hints(texts) -> list:
    """The edge cases whose phrase one of the texts holds: places in vocab.EDGE_CASES, never a word of the text."""
    said = " ".join(" ".join(t.lower().split()) for t in texts)
    return [["edge_case", n] for n in sorted({n for phrase, n in vocab.PHRASES.items() if phrase in said})]


def evidence(db, task_id: str, page: dict) -> str:
    """Where a page of the task came from: `live`, or `cached` for one read again from the cache, only when every read of
    it was recorded as made over the real network (webcortex.services.Services.network). A page of the stand-in web or
    searcher, one read under a clock of a test's, and one whose origin was not recorded, is `simulated`."""
    from ..webcortex import state

    reads = [e["detail"].get("network") for e in state.events(db, task_id)
             if e["kind"] == "fetch" and e["detail"].get("source_id") == page["id"]]
    if not reads or not all(reads):
        return "simulated"
    return "cached" if page["retrieval_mode"] == "cache" else "live"


def _task(db, opportunity_id: str) -> tuple:
    """(the id, the status) of the research task of a look; a status of None: it was forgotten."""
    task = next((ref for _, _, ref in store.refs(db, "opportunity", opportunity_id, "task")), None)
    row = db.execute("SELECT status FROM web_tasks WHERE id=?", (task,)).fetchone() if task else None
    return task, row[0] if row else None


def arrived(db, opportunity_id: str) -> bool:
    """Whether a look can be read: its task has ended, or is gone. Until then its `harvest` step is not taken."""
    status = _task(db, opportunity_id)[1]
    return status is None or status in _FINISHED


def harvest(worker, step, renew) -> Result:
    from ..webcortex import safety, state

    db, now = worker.db, worker.now
    held = store.get(db, step["opportunity_id"])
    task, status = _task(db, held["id"])
    if not arrived(db, held["id"]):
        raise Stopped("unavailable")
    out = {"sources": 0, "hints": 0}
    with store.transaction(db):
        queue.assert_held(db, step["id"], worker.holder)
        for page in state.sources(db, task) if status in _READABLE else ():
            address = page["canonical_url"]
            known = identity(address)
            texts = [t for (t,) in db.execute("SELECT text FROM web_claims WHERE task_id=? AND source_id=? ORDER BY "
                                              "sentence_index, id", (task, page["id"]))]
            digest = hashlib.sha256("\n".join(texts).encode()).hexdigest() if texts else page["content_sha256"]
            if known is None or digest is None:
                continue
            planted = bool(page["flags"].get("injection")) or any(safety.scan_injection(t) for t in texts)
            licence = page["metadata"].get("license")
            source = discovery.add_source(
                db, type=known[0], upstream=known[1], version=known[2] or digest[:16], url=address, task_id=task,
                content_digest=digest, now=now, license=licence if licence in vocab.LICENSES else "unknown",
                evidence=evidence(db, task, page),
                hints=[] if planted else hints(texts), status="withdrawn" if planted else "provisional")
            store.add_ref(db, "source", source, "result", "opportunity", held["id"])
            out["sources"] += 1
            out["hints"] += 0 if planted else len(hints(texts))
    return Result(out)


# ---- what a hint may do ------------------------------------------------------------------------------------------------

def _hinting(db, held: dict) -> list[dict]:
    """The sources that still count of the looks for what this opportunity's requests did."""
    found = [s for s in discovery.sources(db) if s["status"] in ("provisional", "used") and s["hints"]]
    effect = effect_of(db, held) if found else None
    if effect is None:
        return []
    of = {o["id"] for o in store.opportunities(db, kind="research", limit=None) if effect_of(db, o) == effect}
    return [s for s in found if any(ref in of for _, _, ref in store.refs(db, "source", s["id"], "result"))]


def _cases(sources) -> tuple:
    places = {n for s in sources for word, n in s["hints"] if word == "edge_case"}
    return tuple(vocab.EDGE_CASES[n] for n in sorted(places))


def flavours(db, held: dict) -> tuple:
    """The edge cases a sandbox trial for the opportunity tries first, in the order of the list."""
    return _cases(_hinting(db, held))


def tried(db, held: dict, skill_id: str, variants: str) -> None:
    """Keep with the opportunity, under the role `hint`, each source that said which variants the recorded trials of its
    skill took first: it is `used`. One whose hints no trial took, or that was read later, is not. Safe to repeat."""
    from ..nervous import learn

    found = _hinting(db, held)
    met = learn.hinted(db, skill_id, _cases(found), variants) if found else {}
    for source in found:
        if any(source["retrieved_at"] <= met[case] for case in _cases([source]) if case in met):
            with store.transaction(db):
                store.add_ref(db, "opportunity", held["id"], "hint", "source", source["id"])
                if source["status"] == "provisional":
                    discovery.set_status(db, source["id"], "provisional", "used")
