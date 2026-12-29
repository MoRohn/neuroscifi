"""A skill in use looked at again (CONTINUAL L7, spec 8). This only gives a review its turn: `nervous.learn` says which are
due, what each must show and what follows, and does it. A due review is an opportunity of kind `review` with one step,
`lifecycle`, taken in Rest or Sleep like any other, its trials charged to the day's one total. With Rest off, or with
nothing due, nothing here writes or runs; an idle skill is then only marked (nervous/consolidate.py).

A review that is due is never given up. While no grant covers its place it waits (held `grant`). One whose opportunity was
closed without a decision, because its step kept failing or being cut off, is noticed again AGAIN seconds later, as often as
it takes. Only the review of a skill that was forgotten or that the owner took back stays closed: there is nothing left in use
to look at.
"""
from __future__ import annotations

from ..instance.errors import ValidationError
from . import process, queue, store
from .process import Result

AGAIN = 86400.0                                     # what failed too often is tried again after this long, not before

# a review's decision -> the reason word its opportunity ends with (view.WHY has the sentence)
_SAID = {"keep": "revalidated", "retest": "revalidated", "quarantine": "review", "retire": "review",
         "revert": "live_failure", "consolidate": "consolidated", "upgrade": "superseded_by_version"}
# the reason a skill was retired for, where it was not the look itself -> the word
_ENDED = {"obsolete": "obsolete", "consolidated": "duplicate", "owner": "owner"}


def note(db, now: float) -> None:
    """One opportunity and its one step for each due review. The retest of what a review stopped waits its day."""
    from ..nervous import learn

    _owed(db, now)
    for due in learn.due_reviews(db, now, _owner(db)):
        with store.transaction(db):
            need = {"kind": "review", "source": "lifecycle", "environment": due["environment"],
                    "env_class": due["env_class"], "effect_class": due["intent_class"],
                    "shape": {"verbs": sorted(set(due["verbs"]))}, "components": (due["skill"],),
                    "evidence": [("review", due["review"])], "project": _project(db, due["episodes"]), "now": now}
            noted = process.notice(db, **need)
            if noted.how == "suppressed":
                closed = store.get(db, noted.id)
                if now >= closed["updated_at"] + AGAIN and not process.standing(db, closed, now):
                    noted = process.notice(db, **need, again=True)
            if noted.how in ("new", "merged") and not process.standing(db, store.get(db, noted.id), now):
                process.queue_step(db, noted.id, "lifecycle", now, subject=due["lineage"],
                                   not_before=due["not_before"])


def _owed(db, now: float) -> None:
    """A skill in use whose later check went with its grant (process.sweep) is reviewed instead, once."""
    from ..nervous import learn

    for held in store.opportunities(db, states=("withdrawn",), limit=None):
        skill = process._skill(db, held["decided_by"])              # (None: forgotten since)
        if skill and skill["state"] == "active" and not learn.reviewed_since(db, skill["id"], held["updated_at"]):
            learn.open_review(db, skill["id"], "overdue", now)


def _owner(db):
    """Whose a lesson is: its project, or none."""
    return lambda episode: store.project_of(db, [("episode", episode["id"])])


def _project(db, episodes) -> str | None:
    """The project a skill's lessons are of; None when they are of none, or no longer of one."""
    try:
        return store.project_of(db, [("episode", e) for e in episodes])
    except ValidationError:
        return None


def go_on(db, held: dict, now: float) -> None:
    """End the opportunity of a review that was decided; hold one that is not while no grant covers its place."""
    done = queue.steps(db, opportunity_id=held["id"], state="done")
    if done:
        word = _SAID[done[-1]["effect"]["decision"]]
        if word == "review":
            reasons = {_reason(db, ref) for _role, kind, ref in store.refs(db, "opportunity", held["id"], "component")
                       if kind == "skill"}
            word = next((said for reason, said in _ENDED.items() if reason in reasons), word)
        process.close(db, held["id"], "inactive", word, now)
    elif waits(db, held, now) != (held["hold"] == "grant"):
        store.update(db, held["id"], now, hold="" if held["hold"] == "grant" else "grant")


def waits(db, held: dict, now: float) -> bool:
    """Whether a review waits for a grant of its place."""
    return held["kind"] == "review" and process.standing(db, held, now) == "revoked"


def _reason(db, skill_id: str) -> str:
    from ..nervous import learn
    return learn.reason(db, skill_id)


def intent(worker, step) -> dict:
    """The review this step works: once written, the same however often the step comes back."""
    if step["intent"]:
        return step["intent"]
    noted = [ref for _role, kind, ref in store.refs(worker.db, "opportunity", step["opportunity_id"], "evidence")
             if kind == "review"]
    return {"review": f"review:{noted[-1]}"}


def _review(worker, step) -> str:
    return intent(worker, step)["review"].removeprefix("review:")


def decided(worker, step):
    """The probe: the decision, when the review was decided before the step could say so."""
    from ..nervous import learn

    held = learn.decided_review(worker.db, _review(worker, step))
    return {"decision": held["decision"]} if held and held["state"] == "done" else None


def work(worker, step, renew) -> Result:
    from ..nervous import learn

    word = learn.review(worker.db, _review(worker, step), worker.now, db_path=worker.db_path,
                        stop=worker.stop(renew), guard=worker.guard(step), owner=_owner(worker.db))
    if word in ("stopped", "budget"):
        worker.give_way(word)
    return Result({"decision": word})
