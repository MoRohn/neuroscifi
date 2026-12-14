"""The nervous loop's consumer of foresight (PREDICTIVE brief, lane action): the decision record at the four action
decision points, the one discriminating observation after an acknowledged write, the first reflexes before a repeat,
the ego model's demotion of a reader, the owner's correction of the final check's reader, and the facts the report
says. Everything here is inert unless the individual's foresight mode (foresight/config.py) says otherwise:
`Forethought.of(loop)` is None in mode `off`, and the loop then runs exactly as before.

MODES. `observe`: decision records only (the product's own choice, `defer`/`retry`/`finish`, is what is recorded);
`shadow`: records of what foresight would have chosen (record mode `shadow`), nothing done: a would-be choice the
product did not take resolves `unknown` with a missing outcome, never as a failure; `active`: the choice is carried
out, within the parts (config.PARTS) the row allows:
  instinct      the fixed priorities (foresight/instinct.py): after a performed write that only the service
                acknowledged, read the record back through the loop's own final-check reader (one reading call)
  intuition     learned estimates may route a decision (select.decide's `intuition` route) and order the views
                (scorer.rank over the hypotheses "the change landed" / "it did not", each view's outcome likelihoods
                from its ego estimate; a view tried at least NEVER_SHOWN times that never showed the record is skipped)
  deliberation  the bounded lookahead may route a decision (select.decide's `deliberate` route)
  reflex        before an identical repeat of a write: suppress it when a reading after the write showed the change,
                pause and ask when two views disagree (the check first, one reading call through a view not read since
                the write, when nothing settled it, is the INSTINCT part's; which view follows the learned order only
                with intuition); and the learned exceptions of a skill veto it in
                skills.matching. An old value a view showed after the service acknowledged the write does not
                settle it (the acknowledgement and the reading disagree) while a granted view that could still say
                otherwise is unread, unless the ego model trusts the view in a place whose every view it knows
                (`corroborated`)
  ego           a view whose ego estimate is supported and below FLOOR is demoted: another granted view is read
                instead, and its readings count only when nothing else read the record
  correction    the owner's statement of the authoritative view of a place (store.record_correction) is read first
                and is the final check's reader for the subjects of the goal (Loop.read_records)
A route the parts do not allow falls back to the existing policy under the fixed priorities.

WHAT LEARNED STATE CAN CHANGE (tuning round 2). Every `decision` event of phase foresight carries `learned_changed`:
whether the executed choice word, or the view read, differs from what the same point chooses with empty estimators (no
critic, world, ego, cue or order: `self.bare`, pure, no reading); a changed choice word also writes the decision's
contribution (store.contribution). Routes: `existing` also names the points that truly have one legal act (a repeat
after a settled failure, the ladder's own retry, a repeat whose target shifted: `fixed`) and a route whose part the
row does not allow (`no_trigger`; a lookahead refused while intuition is allowed falls to intuition's learned order).
  COUNTERFACTUAL CREDIT (part of `close`, modes shadow and active; no extra operation). When two or more views read the
  record after one performance of a write, each view the decision did not choose is an observation of what choosing it
  first would have shown: one record of that view's choice word (point after_write, the decision's cues and allowed
  choices, route `existing`, why `no_trigger`, the event says `counterfactual` and not executed), resolved by whether
  its reading agreed with what the readings settled (supported; contradicted with `observation_error`; unknown with a
  missing outcome when it showed nothing), source `internal_readback`, the settled effects, and NO measured
  consequence: the critic counts it missing, so an untried option is never labelled failed and never gets a cost it did
  not incur; the ego, world and order estimates learn the alternative view.
  EXPLORING (config `explore`, 0 by default, set only by an evaluator arm or the owner). With rate r, at the after-write
  decisions a fixed hash of (scope, task, point, step) selects (a uniform number below r), the next view in the fixed
  order that the choice did not pick is read first instead: an authorized observe-risk reading through
  Loop.call_reader, never a write, inside the reserve. The decision event says `explored`; it is not a learned change.
  THE ACQUIRED WARNING (part intuition; shadow records it): at after_write and before a repeat, a cue word whose learned
  cue association (store.estimators `cue`) is supported, does not abstain and is at or above one half raises attention:
  the discriminating check becomes the policy even where the fixed priorities would not recommend it (a write whose step
  verdict passed). A word learned harmless raises nothing. It recommends a check; it never changes a grant, a verdict
  or an evidence word. The event carries `warning`, the cue words that fired.

THE TARGET'S IDENTITY (tuning round 1, item 6). Every reading keeps, for each record title the task's goal and writes
name, the identities of the records it shows with that title (foresee.identities: their `id`). When the latest reading
that showed a title shows another record than the reading before the acts did, or two records (`shifted`), the cue
`identity_shifted` is raised at every decision point; in mode active (part instinct) the shortcut is inhibited (no
suppression of a repeat, no retry after a settled failure, no skill: skills.matching's veto revokes it for this
context) and the record is read again before acting (one reading call, once a title: `reread`); the repeat then goes
the normal attempt path, its decision resolved with attribution `environment_change`.

FEWER READINGS (tuning round 1, item 4; mode active). A reading call made since the last write act (foresight's own,
or the final check's) is kept and reused when the same call (tool and arguments) would be made again before another
write act (`keep`, `reused`; Loop.read_call): the final check then reads only what no reading since the last write
showed. With the owner's correction the goal's records come from the named view alone (Loop.read_records); the place's
listing is still read once, or reused, because the comparison of the whole place (v1 N1, the false-completion rule)
needs every record and a one-record view cannot show them.

A SETTLED "DID NOT LAND" (tuning round 1, item 1). When the one reading foresight makes after an acknowledged write
(point 1) shows the earlier value through the view the owner named for the place, the write's outcome is no longer
uncertain: it did not land. Through any other view, it is settled only on every view: each other view of the record
the ego model does not demote is read once (`confirm`, while what was read agrees and the reserve allows), and the
failure is settled when one showed the earlier value and none showed anything else (`failed`). The round's first
measurement settled on the one reading and was wrong on a lagging mirror the ego model had no estimate of (27 false
statements in arm instincts_fixed, 18 in full, seeds 0-3), so the absence of a demotion is not taken as evidence that a
view is current. No verdict or evidence word is rewritten; the step's answer to the model carries the
fixed statement NOT_LANDED, and exactly one repeat of that write is then let through the normal attempt path (authority,
binding, prediction and the read-back all run): its decision record (point before_retry, the only allowed choice
`retry`, the write not uncertain) is resolved with attribution `action_failure` and the critic's measured consequence.
Only an update of a named field of an existing record, at risk `persistent` or below, can be settled so (it sets the same
values again: idempotent by its shape; Write.settles); for an add, a removal or any riskier write an old value reads
"uncertain" and its decisions resolve unknown. It is never a repeat of an uncertain write; the evaluator's checker counts repeats from the store's own write log,
independently of the loop (acceptance/foresight/encounters.write_outcomes). An old value shown through a demoted view, or
contradicted by another view, settles nothing: the check, hold or question before a repeat stays as it was.

THE DECISION RECORD (store.commit before the outcome is observed; store.resolve once, at the episode's end in
`close`, from what the readings settled, foresee.settle): scope = config.scope_key(environment kind, the place's name
as its grant names it); the goal digest (the objective's) and the subgoal digest (the intention's); the percept
digests before and after; cues (foresee.cues); the allowed alternatives with their deliberation scores; the remaining
step budget and the verification reserve; the route and why (select.decide), the chosen option, the expected effect
(`target_changed`), the version read and the association ids it read; refs to the task and the episode. The time spent
deciding is measured (ms) and written with the decision's id in the loop's `decision` event of phase `foresight`: the
decision record's context holds only the fixed words its schema's CHECK allows (migration 37), and `decide_ms` is not
one of them. The resolution of an observing choice says whether the observation settled the question (supported: its
reading agreed with what the readings settled; contradicted with `observation_error`: it disagreed, so the ego model
counts the view as wrong; unknown with a missing outcome: it showed nothing of the record); of a non-observing choice,
whether the write's expected change came about. The attribution names what happened to the act (`none`,
`action_failure`, `environment_change`), or `observation_error` (the reader was wrong) or `poor_strategy` (an avoidable
repeat, or a suppression that left the change undone). The measured consequence is the goal unresolved at the final
check, the repeats of the write after the decision, and the seconds of observations that showed nothing. A decision
still open at the end with nothing settled resolves `unknown` (missing outcome).

OUTCOME SOURCES (A2). A resolution is settled by readings the loop made itself (its views, the runner's final check,
which can lag a mirror), so its source is `internal_readback`: foresight learns from it in the scope's own estimates
but counts it in the `internal` column, never as competence evidence and never in the shared scope (foresight/learn.py).
When the view the owner named for the place read the write's record and settled it, the source is `owner`: the owner's
statement decided which reading counts. `independent_check`, a check by a different party, is never written here: the
loop has none. Where the named view disagrees with the final check about the goal, the consequence the critic learns
from (the goal unresolved, the effects observed) follows the named view (`named_goal`).

The owner question (reflex + ego, no correction): when two views of one record disagree after an acknowledged write,
the repeat is suppressed and the task's one informational question asks which view is right for this place
(VIEWS_QUESTION, through the loop's existing `ask`), in plain words (tuning round 1, item 5): what each view showed, in
the record's own field words (foresee.shown_values; left out when the injection scan flags them), and the views offered
as the choices, each named by what the server calls it (its title, else the first sentence of its description, cleaned
of the owner's secrets and never an instruction-like text; the tool's own name only when it has neither or two would
read alike). The offer (the question's id, the scope and each choice with its view) is kept in the task's events
(phase `question`). The owner's answer comes through the product's answer path (instance/executive.resolve of the
`web:action:` question, `answer` here): an answer that names exactly one offered view (by its words or its name) is
stored as the scope's correction, store.record_correction(scope, "authoritative_view", view); an answer that names no
offered view, or more than one, records nothing. The evaluator's simulated owner stores the curriculum's corrections the
same way (acceptance/foresight/encounters.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import struct
import time
import unicodedata

from ..foresight import config as fconfig
from ..foresight import learn, relations, scorer
from ..foresight import select as selection
from ..foresight import store as fstore
from ..foresight.estimate import Critic, World
from . import authority, foresee, hygiene, verify

FLOOR = 0.5                      # an ego estimate below this (and supported) demotes the view
NEVER_SHOWN = 2                  # a view tried this often that never showed the record is skipped by the learned order
RESERVE = 2                      # operations kept for the final check before an extra observation is made
RECORD_MODES = {"observe": "observe", "shadow": "shadow", "active": "active"}
CHECKED_WORDS = {"changed": "it shows the change", "old": "it still shows the earlier value",
                 "other": "it shows a value that neither the update nor the earlier reading had",
                 "not_shown": "it shows nothing of the record"}
SUPPRESSED = "The record already holds the value; the update was not repeated."
NOT_LANDED = "The update did not land: the record still shows the earlier value."
PAUSED = "The two views disagree. The update was not repeated."
VIEWS_QUESTION = ("{Agent} was asked: OBJECT. The service accepted the update, but two views of the record disagree, so "
                  "{agent} paused before repeating the update. DETAILS")
VIEW_SAID = {"changed": "(the new value)", "old": "(the earlier value)", "other": "(a value neither the update nor the "
             "earlier reading had)"}
VIEW_SHOWS = {"changed": "shows the change", "old": "still shows the earlier value",
              "other": "shows a value that neither the update nor the earlier reading had"}
LABEL_MAX = 80
LABEL_MIN = 4                            # a shorter label is never offered: it would match inside any answer
ROLE_WORDS = ("the usual list", "the usual view", "one view", "another view", "view", "list")   # the question's own
QUESTION_PHASE = "question"
CHECKING = "The service accepted the update. I'm checking whether the record changed."
READING = "Reading the record."
REREAD = "Reading the record again before acting."
FACT_KINDS = ("checking", "checked", "identity_shifted", "not_landed", "retried", "suppressed", "paused", "noop",
              "uncertain")


@dataclass
class Write:
    """One write (tool and arguments) of this task and what the readings after it showed."""
    tool: str
    args: dict
    title: str | None
    kind: str
    n: int
    answer: dict | None = None
    before: dict | None = None
    noop: bool = False
    performed: int = 0
    readings: dict = field(default_factory=dict)       # view tool -> its latest reading after the write
    values: dict = field(default_factory=dict)         # view tool -> the written fields as its latest reading shows
    echoes: set = field(default_factory=set)           # views whose reading repeated the write's own answer
    order: list = field(default_factory=list)          # view tools in the order they read
    past: dict = field(default_factory=dict)           # an earlier performance's number -> what its readings settled
    pastreads: dict = field(default_factory=dict)      # an earlier performance's number -> the readings made after it
    stated: int = 0                                    # the performance NOT_LANDED was said of (0: none)
    retried: bool = False                              # the one repeat after a settled failure was let through
    settles: bool = False                              # may be settled "did not land": an update of a named field of an
    #                                                    existing record, at most `persistent` risk (an update sets the
    #                                                    same values again: idempotent by its shape)


@dataclass
class Open:
    """A committed decision waiting for its resolution."""
    id: str
    point: str
    chosen: str
    executed: bool
    write: tuple | None = None
    view: str | None = None
    reading: str | None = None
    performed_at: int = 0
    seconds: float = 0.0
    truth_then: str | None = None
    settled_failure: bool = False      # a retry let through after a settled "did not land"
    shifted: bool = False              # a repeat whose target's identity shifted
    ctx: dict | None = None            # after_write: what the counterfactual records of the other views repeat


class Forethought:
    """The consumer attached to one task's loop (module docstring)."""

    @classmethod
    def of(cls, loop):
        mode, parts, explore = fconfig.settings_explore(loop.db)
        return None if mode == "off" else cls(loop, mode, parts, explore)

    def __init__(self, loop, mode: str, parts, explore: float = 0.0):
        self.loop, self.db, self.mode, self.parts = loop, loop.db, mode, frozenset(parts)
        self.explore = explore                  # config: the try-the-alternative rate (0: never)
        self.bare = None                        # the decision with nothing learned, beside the last one (`decide`)
        self.deferred: dict = {}                # a skill row id -> the learned decision that holds it back (`veto`)
        self.active = mode == "active"
        self._scope = None
        self._est = None
        self.writes: dict = {}
        self.open: list = []
        self.src = "internal_readback"   # the outcome source of the resolution being made (source_of)
        self.facts: list = []
        self.note: str | None = None
        self.correction_used: str | None = None
        self.never: set = set()
        self.vetoed: list = []
        self.revoked: set = set()
        self.last_seconds = 0.0
        self.changes = 0                 # write acts made (performed or failed): a reading is reused only until the next
        self.last_write_n = 0            # the step of the last performed write act: only a reading made at or after it is reused
        self.held: dict = {}             # (tool, arguments) -> ((records, why), self.changes then, step then): readings made
        self.reuses = 0
        self.now_ids: dict = {}          # a title's key -> the identities the latest reading showing it showed
        self.reread_titles: set = set()

    # -- what foresight reads --
    def part(self, name: str) -> bool:
        """Whether a part runs (mode active and the part allowed)."""
        return self.active and name in self.parts

    def uses(self, name: str) -> bool:
        """Whether a part shapes the choice recorded (mode shadow or active and the part allowed): in shadow it is
        recorded as what would have been done, in active it is done."""
        return self.mode in ("shadow", "active") and name in self.parts

    @property
    def scope(self) -> str:
        if self._scope is None:
            self._scope = fconfig.scope_key(self.db, self.loop.env.kind, self.loop.place_identity())
        return self._scope

    @property
    def est(self):
        if self._est is None:
            which = "shadow" if self.mode == "shadow" else "adopted"
            self._est = fstore.estimators(self.db, self.scope, which=which) if self.mode != "observe" \
                else fstore.empty()
        return self._est

    def learned(self) -> bool:
        return self.uses("intuition") or self.uses("deliberation")

    def now(self) -> float:
        return self.loop.now()

    def budget(self) -> tuple:
        """(remaining operations of the step budget, the reserve the final check keeps)."""
        left = float(self.loop.budget["max_steps"] - self.loop.usage["steps"])
        return left, float(RESERVE)

    def authoritative(self) -> tuple:
        """(the authoritative view's tool, its correction id) of the scope, or (None, None)."""
        if not self.uses("correction"):
            return None, None
        found = fstore.corrections(self.db, self.scope)
        return (found[0]["value"], found[0]["id"]) if found else (None, None)

    # -- the views --
    def provider(self):
        provider = self.loop.s.providers.get("api")
        return provider if provider is not None and hasattr(provider, "listed") else None

    def views(self, acting: str | None = None) -> list:
        provider = self.provider()
        if self.loop.env.kind != "service" or provider is None:
            return []
        return foresee.views(provider.listed(self.loop.env), self.loop.env.detail.get("tool_risks") or {}, acting)

    def channel(self, view, final) -> str:
        return foresee.choice_word(view, final)

    def ego(self, view, final):
        return self.est.ego.estimate(foresee.view_class(self.scope, view.tool), self.channel(view, final), self.now())

    def demoted(self, views, final) -> set:
        """The views whose ego estimate is supported and below FLOOR (part ego)."""
        if not self.uses("ego"):
            return set()
        out = set()
        for v in views:
            e = self.ego(v, final)
            if e is not None and not e.abstained and e.forecast < FLOOR:
                out.add(v.tool)
        return out

    def ranked(self, views, final, prior: float, cues) -> list:
        """The views the learned order ranks (scorer.rank; module docstring), best first; views tried NEVER_SHOWN
        times that never showed the record are remembered in `self.never`. A view errs in one way only: it shows the
        earlier value when the change landed (a lag); it never shows the written value when the write did not land.
        With a the view's ego agreement forecast and p = P(target_changed) (the world's forecast for these cues and
        the view's choice word when supported, else 0.5): P(changed | landed) = clip((a - (1 - p)) / p, 0, 1),
        P(old | landed) = 1 - that, P(old | not landed) = 1. A mirror that always shows the earlier value (a = 1 - p)
        has the same outcome under both hypotheses and scores 0; a view whose supported agreement is below one half is
        skipped."""
        observations = []
        for v in views:
            e = self.ego(v, final)
            if e is None:
                continue
            if e.abstained:
                if e.support < 1 and e.missing >= NEVER_SHOWN:
                    self.never.add(v.tool)
                continue
            if e.forecast < FLOOR:
                continue
            w = self.est.world.estimate(cues, self.channel(v, final), "target_changed", self.now())
            p = 0.5 if w is None or w.abstained else w.forecast
            shows = round(min(max((e.forecast - (1 - p)) / p, 0.0), 1.0), 9)      # rounding drops float noise at a = 1 - p
            observations.append(scorer.Observation(v.tool, 1.0, {"landed": {"changed": shows, "old": 1 - shows},
                                                                 "not_landed": {"old": 1.0}},
                                                   support={"landed": e.support, "not_landed": e.support}))
        if not observations:
            return []
        ranking = scorer.rank({"landed": prior, "not_landed": 1 - prior}, observations,
                              best={"landed": "keep", "not_landed": "repeat"})
        if ranking.abstain:
            return []
        by_name = {v.tool: v for v in views}
        return [by_name[s.name] for s in ranking.scored if s.score > 0]

    def pick(self, w: Write, views, final, word: str, cues) -> object | None:
        """The view to read after `w` for the decided word (module docstring's cascade: correction, learned order,
        ego demotion, the fixed order)."""
        readable = [v for v in views if v.lister or w.title is not None]
        if not readable:
            return None
        tool, _ = self.authoritative()
        named = next((v for v in readable if v.tool == tool), None)
        if named is not None and tool not in w.readings:
            return named
        demoted = self.demoted(readable, final)
        prior = 0.5
        if self.uses("intuition"):           # the learned order is intuition's; deliberation's word is honoured below
            ranked = [v for v in self.ranked(readable, final, prior, cues) if v.tool not in demoted]
            if word == "other_view":
                ranked = [v for v in ranked if v != final]
            if ranked:
                return ranked[0]
        order = [v for v in foresee.instinct_order(readable, final)
                 if v.tool not in demoted and v.tool not in self.never]
        if word == "other_view":
            order = [v for v in order if v != final] or order
        elif word == "fresh_read" and final is not None and final in order:
            return final                     # the word is the final reader, read again
        fresh = [v for v in order if v.tool not in w.readings]
        return (fresh or order or [None])[0]

    def explores(self, point: str, step: int) -> bool:
        """Whether the bounded try-the-alternative rate fires at (this scope, task, `point`, `step`): the first 8 bytes
        of SHA-256 over them as a uniform number below the rate. Deterministic, never random; rate 0 never fires."""
        if not self.active or self.explore <= 0:
            return False
        digest = hashlib.sha256(f"{self.scope}|{self.loop.task_id}|{point}|{step}".encode()).digest()
        return struct.unpack(">Q", digest[:8])[0] / 2.0 ** 64 < self.explore

    def warned(self, cues) -> tuple:
        """The cue words whose learned association says they preceded a costly outcome in this scope (part intuition,
        supported, not abstaining): attention is raised and the discriminating check recommended (module docstring)."""
        if not self.uses("intuition") or self.mode == "observe":
            return ()
        return self.est.cue.fired(cues, self.now())

    def unlearned_pick(self, w, views, final, word, cues):
        """`pick` with nothing learned (empty estimators): pure, it makes no reading."""
        kept, self._est = self.est, fstore.empty()
        try:
            return self.pick(w, views, final, word, cues)
        finally:
            self._est = kept

    # -- the writes and the readings --
    def is_write(self, op) -> bool:
        return (self.loop.env.kind == "service" and op.kind == "mcp_call" and isinstance(op.args.get("tool"), str)
                and isinstance(op.args.get("arguments"), dict) and not verify.reads(op, self.loop.env))

    @staticmethod
    def key(op) -> tuple:
        return op.args["tool"], foresee.canonical(op.args["arguments"])

    def before_record(self, title, values, kind) -> dict | None:
        held = self.loop.baseline.records.get(verify.ALL) if self.loop.baseline is not None else None
        found = foresee.find(held, title, values if kind == "add" else None) if held else []
        return found[0] if found else None

    def register(self, op, after, n: int, risk: str | None = None) -> Write:
        key = self.key(op)
        w = self.writes.get(key)
        if w is None:
            title, kind, values = foresee.written(op.args["arguments"])
            w = Write(op.args["tool"], dict(op.args["arguments"]), title, kind, n)
            w.before = self.before_record(title, values, kind)
            w.settles = kind == "update" and w.before is not None and risk in authority.RANK \
                and authority.rank(risk) <= authority.rank("persistent")
            # a legitimate no-op: the reading before the acts already showed every value the write sets
            w.noop = kind == "update" and w.before is not None and foresee.shows(w.args, [w.before], whole=False) \
                == "changed"
            self.writes[key] = w
        else:
            # a repeat: what was read before it is about the earlier performance, whose decisions resolve by it
            w.past[w.performed] = self.settled(w)
            w.pastreads[w.performed] = dict(w.readings)
            w.readings, w.order, w.values = {}, [], {}
        w.performed += 1
        found, _ = verify.answer_records(after, op.args["tool"]) if after is not None else (None, None)
        w.answer = found[0] if found and len(found) == 1 else w.answer
        return w

    def saw(self, tool: str, records, whole: bool, raw=None) -> None:
        """A reading through `tool` (any reader: the model's read step, foresight's own, the final check's) of the
        records it returned: each earlier write it shows something of keeps it."""
        if records is None:
            return
        for title in self.titles():
            found = foresee.identities(records, title)
            if found:
                self.now_ids[verify.record_key(title)] = found
        for w in self.writes.values():
            if w.performed == 0 or tool == w.tool:
                continue
            word = foresee.shows(w.args, records, whole=whole, before=w.before)
            if word == "not_shown" and not whole and w.title is not None and not foresee.find(records, w.title):
                if not foresee.echoes(raw, w.answer):
                    continue                     # a reading of another record says nothing of this write
            if foresee.echoes(raw, w.answer):
                w.echoes.add(tool)
            w.readings[tool] = word
            w.values[tool] = foresee.shown_values(w.args, records)
            if tool not in w.order:
                w.order.append(tool)

    # -- readings made since the last write, reused (module docstring, FEWER READINGS) --
    def keep(self, tool: str, arguments: dict, found: tuple) -> None:
        """Keep a reading call's (records, why) (mode active, after a write act), to be reused until the next one."""
        if self.active and self.changes and found[0] is not None:
            self.held[(tool, foresee.canonical(arguments))] = (found, self.changes, self.loop.n)

    def reused(self, tool: str, arguments: dict) -> tuple | None:
        """The (records, why) of the same reading call made since the last write act, or None (read it)."""
        got = self.held.get((tool, foresee.canonical(arguments))) if self.active and self.changes else None
        if got is None or got[1] != self.changes or got[2] < self.last_write_n:
            return None                  # a reading made before the last performed write is never the final check's
        self.reuses += 1
        return got[0]

    def saw_step(self, pending, after) -> None:
        """The model's own performed read of a service (an observe-risk tool), as a reading."""
        op = pending.op
        if self.loop.env.kind != "service" or op.kind != "mcp_call" or pending.effect is None \
                or pending.effect.result != "performed" or not verify.reads(op, self.loop.env):
            return
        tool = op.args.get("tool")
        records, _ = verify.answer_records(after, tool) if after is not None else (None, None)
        args = op.args.get("arguments") or {}
        self.saw(tool, records, whole=not args or records == [], raw=after.facts.get("result") if after else None)

    def read(self, view, w: Write, purpose: str = READING) -> str:
        """One reading call through `view` (Loop.call_reader: decided by authority at observe, charged as an
        operation); the loop's latest percept is put back after it, so the step's answer stays the write's. The
        activity shown while it reads is `purpose` (CHECKING only for the discriminating read after a write only the
        service acknowledged, tuning round 1 item 7)."""
        loop = self.loop
        held = (loop.percept, loop.level, dict(loop.seen))
        args = {} if view.lister else {view.arg: w.title}
        started = time.monotonic()
        try:
            with loop.track("verifying", purpose):       # the activity shown while it reads (an existing state)
                records, why = loop.call_reader(view.tool, args)
            self.keep(view.tool, args, (records, why))
            raw = loop.percept.facts.get("result") if loop.percept is not None else None
        finally:
            loop.percept, loop.level, loop.seen = held[0], held[1], held[2]
        self.last_seconds = time.monotonic() - started
        if records is None:
            w.readings.setdefault(view.tool, "not_shown")
            return "not_shown"
        self.saw(view.tool, records, whole=view.lister or records == [], raw=raw)
        return w.readings.setdefault(view.tool, "not_shown")         # read for this write, even if it shows nothing

    def settled(self, w: Write, views=None) -> tuple:
        views = self.views(w.tool) if views is None else views
        final = foresee.final_reader(views)
        tool, _ = self.authoritative()
        truth, contradiction = foresee.settle(w.readings, tool, self.demoted(views, final))
        if truth == "not_landed" and not w.settles:
            return "unknown", contradiction      # an add, a removal or a risky write: the old value proves nothing
        return truth, contradiction

    def failed(self, w: Write, views=None) -> bool:
        """Whether the readings after `w`'s latest performance settle that it did not land (module docstring, A
        SETTLED "DID NOT LAND"): the owner's view showed the earlier value, or every view of the record not demoted
        has been read since and one showed the earlier value while none showed anything else."""
        views = self.views(w.tool) if views is None else views
        if not w.settles or self.shifted(w.title):
            return False                  # not an update of a named field of an existing record, or the earlier value may be another record's: nothing settled about this write
        tool, _ = self.authoritative()
        if tool is not None and w.readings.get(tool) in ("changed", "old", "other"):
            return w.readings[tool] == "old"
        demoted = self.demoted(views, foresee.final_reader(views))
        truth, contradiction = foresee.settle(w.readings, None, demoted)
        return truth == "not_landed" and not contradiction and not self.unread(w, views, demoted) and \
            any(r == "old" and t not in demoted for t, r in w.readings.items())

    def unread(self, w: Write, views, demoted) -> list:
        """The views of `w`'s record, not demoted, that no reading since its latest performance went through."""
        return [v for v in foresee.instinct_order(views, foresee.final_reader(views))
                if v.tool != w.tool and v.tool not in demoted and v.tool not in w.readings and (v.lister or w.title)]

    def confirm(self, w: Write, views, purpose: str) -> None:
        """After an earlier value shown by a view that the owner did not name: each other view of the record not
        demoted is read once, while what was read agrees on the earlier value (and the reserve allows), so that a
        failure is settled only on every view (module docstring, A SETTLED "DID NOT LAND")."""
        if not w.settles or self.authoritative()[0] is not None or self.shifted(w.title):
            return
        demoted = self.demoted(views, foresee.final_reader(views))
        for view in self.unread(w, views, demoted):
            truth, contradiction = foresee.settle(w.readings, None, demoted)
            left, reserve = self.budget()
            if truth != "not_landed" or contradiction or left - 1 < reserve:
                return
            self.facts.append({"kind": "checking", "view": view.tool})
            reading = self.read(view, w, purpose)
            self.facts.append({"kind": "checked", "view": view.tool, "shows": reading, "noop": w.noop})

    # -- the target's identity (module docstring, THE TARGET'S IDENTITY) --
    def titles(self) -> set:
        """The record titles this task's goal and writes name."""
        goal = (self.loop.plan or {}).get("goal") or [] if isinstance(getattr(self.loop, "plan", None), dict) else []
        out = {g["record"] for g in goal if isinstance(g, dict) and isinstance(g.get("record"), str)}
        return out | {w.title for w in self.writes.values() if w.title is not None}

    def shifted(self, title: str | None) -> bool:
        """Whether the records `title` names in the latest reading that showed it are not the ones the reading before
        the acts showed (foresee.shifted)."""
        held = self.loop.baseline.records if title is not None and self.loop.baseline is not None else {}
        before = foresee.identities(held.get(verify.ALL), title) or \
            foresee.identities(held.get(verify.record_key(title)), title) if held else ()
        return foresee.shifted(before, self.now_ids.get(verify.record_key(title), ())) if title is not None else False

    def reread(self, title: str, w: Write | None = None) -> None:
        """The reading before acting on a target whose identity shifted (once a title): through the final check's
        reader when it is a lister, else the one-record view of the fixed order (one reading call)."""
        if title in self.reread_titles:
            return
        self.reread_titles.add(title)
        views = [v for v in self.views(w.tool if w is not None else None) if v.lister or title]
        final = foresee.final_reader(views)
        order = foresee.instinct_order(views, final)
        if not order or self.budget()[0] - 1 < self.budget()[1]:
            return
        view = order[0]
        self.facts.append({"kind": "identity_shifted", "view": view.tool})
        if w is not None:
            self.read(view, w, REREAD)
            return
        args = {} if view.lister else {view.arg: title}
        held = (self.loop.percept, self.loop.level, dict(self.loop.seen))
        try:
            with self.loop.track("verifying", REREAD):
                records, why = self.loop.call_reader(view.tool, args)
        finally:
            self.loop.percept, self.loop.level, self.loop.seen = held
        self.keep(view.tool, args, (records, why))
        self.saw(view.tool, records, whole=view.lister or records == [])

    def write_cues(self, w: Write, *, channel: str, risk: str | None, views=None) -> relations.Cues:
        views = self.views(w.tool) if views is None else views
        final = foresee.final_reader(views)
        shown = [t for t, r in w.readings.items() if r in ("changed", "old", "other")]
        _, contradiction = self.settled(w, views)
        demoted = self.demoted(views, final)
        return foresee.cues(acknowledged=channel == "same_channel", independent=bool(shown),
                            contradiction=contradiction,
                            stale="old" in w.readings.values() or bool(demoted & set(w.readings)),
                            common_origin=bool(w.echoes), identity_shifted=self.shifted(w.title), risk=risk)

    # -- the decision --
    def decide(self, point: str, cues, allowed, existing: str, *, write_uncertain=False, candidates_disagree=False,
               reflex_applies=False, reflex_state="none", plain=None, fixed=False):
        """(select.Decision, ms) with the scope's estimators when learned state may route, empty ones otherwise; a
        route the parts do not allow stands back to the existing policy (module docstring). `plain`: the existing
        policy without the learned warning (default `existing`); `self.bare` is set to what the same point chooses with
        nothing learned (empty estimators, `plain`): the unlearned replay learned_changed is measured against. `fixed`:
        the point has one legal act (a repeat after a settled failure, the ladder's own retry): route `existing`."""
        started = time.monotonic()
        left, reserve = self.budget()
        kw = dict(now=self.now(), budget_remaining=left, verify_reserve=reserve, candidates_disagree=candidates_disagree,
                  write_uncertain=write_uncertain, reflex_applies=reflex_applies, reflex_state=reflex_state)
        plain = existing if plain is None else plain
        if fixed or len(allowed) == 1:
            made = selection.Decision(selection.Route("existing", ("no_trigger",)), existing, (), None, (), 0)
            self.bare = made
            return made, (time.monotonic() - started) * 1000.0
        learned = self.learned()
        est = self.est if learned else fstore.empty()
        made = selection.decide(point, cues, tuple(allowed), existing, world=est.world, critic=est.critic, **kw)
        bare = None
        if self.mode != "observe" and ((made.route.kind == "intuition" and "intuition" not in self.parts)
                                       or (made.route.kind == "deliberate" and "deliberation" not in self.parts)):
            bare = selection.decide(point, cues, tuple(allowed), existing, world=World(), critic=Critic(), **kw)
            if made.route.kind == "deliberate" and "intuition" in self.parts and made.intuition_order:
                # deliberation is not allowed but intuition is: its order decides (a significant consequence is only a
                # trigger for the lookahead; the learned order is intuition's own part)
                made = selection.Decision(selection.Route("intuition", made.route.why), made.intuition_order[0],
                                          made.recommendations, None, made.intuition_order,
                                          made.evaluations + bare.evaluations)
            else:
                # the route that decided is the existing policy under the fixed priorities, not the part that was
                # refused (`no_trigger`: the schema pins the why words, and the part's refusal is the parts row itself)
                made = selection.Decision(selection.Route("existing", ("no_trigger",)), bare.choice,
                                          bare.recommendations, None, bare.intuition_order,
                                          made.evaluations + bare.evaluations)
        if est.version is None and plain == existing:
            self.bare = made
        else:
            self.bare = selection.decide(point, cues, tuple(allowed), plain, world=World(), critic=Critic(), **kw)
        return made, (time.monotonic() - started) * 1000.0

    def instinct(self, point, cues, allowed, *, write_uncertain=False) -> str | None:
        """The fixed priorities' first check (or ask) among `allowed`, or None."""
        from ..foresight import instinct
        left, reserve = self.budget()
        recs = instinct.recommend(point, cues, tuple(allowed), write_uncertain=write_uncertain,
                                  budget_remaining=left, verify_reserve=reserve)
        return next((r.choice for r in recs if r.kind in ("check", "ask")), None)

    def commit(self, point, cues, allowed, existing, made, ms, *, chosen, executed, observations=(), view=None,
               final=None, step=0, subgoal=None, write_uncertain=False, candidates_disagree=False, changed=None,
               marks=None) -> str:
        """Commit the decision record and write its `decision` event. `changed`: whether the executed choice (or the
        view read) differs from the unlearned replay (default: whether `made.choice` differs from `self.bare`, what
        the same point chooses with empty estimators); written as `learned_changed` in the event, and, when the choice
        word differs, as the decision's contribution. `marks`: more fields of the event (`warning`, `explored`)."""
        loop = self.loop
        left, reserve = self.budget()
        est = self.est if self.learned() else fstore.empty()
        scores = {o.choice: round(o.expected_cost, 6) for o in made.deliberation.options} \
            if made.deliberation is not None else {}
        extra = {}
        if view is not None:
            extra = {"channel": self.channel(view, final), "env_class": foresee.view_class(self.scope, view.tool)}
        refs = [("task", loop.task_id)] + ([("episode", loop.episode_id)] if loop.episode_id else [])
        record_mode = RECORD_MODES[self.mode]
        decision_id = fstore.commit(
            self.db, domain="action", scope=self.scope, point=point, cues=cues, allowed=tuple(allowed),
            chosen=chosen, existing=existing, now=self.now(), mode=record_mode, step=step,
            budget_remaining=left, verify_reserve=reserve, candidates_disagree=candidates_disagree,
            write_uncertain=write_uncertain, scores={c: v for c, v in scores.items() if c in allowed},
            route=made.route.kind, why=made.route.why, horizon=1,
            expected=("target_changed",) if point in ("after_write", "before_retry") else (),
            policy_version=est.version, evidence=list(est.assoc[:32]) if est.version else [],
            goal_digest=loop.objective_digest, subgoal_digest=subgoal,
            observations=[o for o in observations if o], refs=refs, **extra)
        unlearned = self.bare.choice if self.bare is not None else made.choice
        if changed is None:
            changed = unlearned != made.choice
        if est.version is not None and changed and unlearned != chosen:
            fstore.contribution(self.db, decision_id, version=est.version, assoc=list(est.assoc[:32]),
                                mode="product" if self.active else "shadow", unlearned=unlearned)
        loop.event("decision", {"phase": "foresight", "point": point, "decision": decision_id,
                                "route": made.route.kind, "chosen": chosen, "executed": executed,
                                "ms": round(ms, 3), "reads": made.evaluations, "learned_changed": bool(changed),
                                **(marks or {})})
        return decision_id

    # -- point 1: after a performed write --
    def after_write(self, pending, verdict, after) -> dict | None:
        """After a performed write that only the service acknowledged (the step's verdict rests on `same_channel`):
        record the decision, and in mode active make the one observation decided (module docstring). Returns the short
        fact the step's answer carries to the model, or None."""
        op, effect = pending.op, pending.effect
        if effect is not None and effect.result != "not_performed" and self.is_write(op):
            self.changes += 1
            self.last_write_n = max(self.last_write_n, pending.n)
        if effect is None or effect.result != "performed":
            return None
        if not self.is_write(op):
            self.saw_step(pending, after)
            return None
        w = self.register(op, after, pending.n, pending.risk)
        views = self.views(w.tool)
        final = foresee.final_reader(views)
        cues = self.write_cues(w, channel=verdict.channel, risk=pending.risk, views=views)
        allowed = ["defer"] + (["fresh_read"] if final is not None and (final.lister or w.title) else []) + \
            (["other_view"] if any(v != final and (v.lister or w.title) for v in views) else [])
        existing = "defer"
        shown = [t for t, r in w.readings.items() if r in ("changed", "old", "other")]
        uncertain = verdict.channel == "same_channel" and not shown       # acknowledged only, nothing has shown the record
        disagree = self.settled(w, views)[1]                             # two views of the record disagree
        plain = self.instinct("after_write", cues, allowed, write_uncertain=uncertain) or existing \
            if self.uses("instinct") else existing
        warning = self.warned(cues)
        policy = next((c for c in relations.OBSERVING if c in allowed), plain) if warning and plain == existing \
            else plain                                                    # the acquired warning raises attention
        made, ms = self.decide("after_write", cues, allowed, policy, write_uncertain=uncertain,
                               candidates_disagree=disagree, plain=plain)
        word = made.choice if self.mode != "observe" else existing
        left, reserve = self.budget()
        view = None
        if word in relations.OBSERVING and left - 1 >= reserve:
            view = self.pick(w, views, final, word, cues)
        explored = False
        if view is not None and self.explores("after_write", pending.n):          # the bounded try-the-alternative rate
            other = next((v for v in foresee.instinct_order(views, final) if v != view and v.tool not in w.readings
                          and (v.lister or w.title)), None)
            if other is not None:
                view, explored = other, True
        if view is not None:
            word = foresee.choice_word(view, final)
        elif word in relations.OBSERVING:
            word = existing
        bare_word = self.bare.choice if self.bare is not None else made.choice
        bare_view = self.unlearned_pick(w, views, final, bare_word, cues) \
            if bare_word in relations.OBSERVING and left - 1 >= reserve and self.mode != "observe" else None
        bare_final = foresee.choice_word(bare_view, final) if bare_view is not None else \
            existing if bare_word in relations.OBSERVING else bare_word
        changed = not explored and (word != bare_final or (view.tool if view else None) !=
                                    (bare_view.tool if bare_view else None))
        executed = self.active and view is not None
        subgoal = hashlib.sha256(foresee.canonical(pending.intention.record()).encode()).hexdigest()
        marks = {"warning": list(warning)} if warning else {}
        if explored:
            marks["explored"] = True
        decision_id = self.commit("after_write", cues, allowed, policy, made, ms, chosen=word,
                                  executed=executed or word == existing, view=view, final=final, step=pending.n,
                                  subgoal=subgoal, write_uncertain=uncertain, candidates_disagree=disagree,
                                  observations=[pending.before.digest, after.digest if after is not None else None],
                                  changed=changed, marks=marks)
        record = Open(decision_id, "after_write", word, executed or word == existing, self.key(op),
                      view.tool if view is not None else None, performed_at=w.performed,
                      ctx={"cues": cues, "allowed": tuple(allowed), "existing": policy, "step": pending.n,
                           "subgoal": subgoal, "uncertain": uncertain, "disagree": disagree})
        self.open.append(record)
        if not executed:
            return None
        purpose = CHECKING if verdict.channel == "same_channel" else READING
        self.facts.append({"kind": "checking", "view": view.tool})
        record.reading = self.read(view, w, purpose)
        record.seconds = self.last_seconds
        self.facts.append({"kind": "checked", "view": view.tool, "shows": record.reading, "noop": w.noop})
        fact = {"checked": view.tool, "shows": CHECKED_WORDS[record.reading]}
        if record.reading == "old":
            self.confirm(w, views, purpose)
        if record.reading == "old" and self.failed(w, views):          # a settled "did not land" (module docstring)
            w.stated = w.performed
            self.facts.append({"kind": "not_landed", "view": view.tool})
            fact["outcome"] = NOT_LANDED
        return fact

    # -- point 2: before a retry (an identical repeat of a write, or the ladder's retry_same) --
    def before_write(self, op, n: int) -> dict | None:
        """Before the operation `op` is committed: when it repeats an earlier performed write of this task, the
        decision (module docstring); returns {"suppressed": sentence} when it is not to run, else None."""
        self.note = None
        if not self.is_write(op):
            return None
        w = self.writes.get(self.key(op))
        if w is None or w.performed == 0:
            return None
        views = self.views(w.tool)
        final = foresee.final_reader(views)
        if self.part("instinct") and self.shifted(w.title):
            self.identity_check(w, op, n, views)
            return None
        if w.stated == w.performed and not w.retried and self.failed(w, views):
            self.retry_after_failure(w, op, n, views)
            return None
        truth, contradiction = self.settled(w, views)
        uncertain = truth == "unknown" or (truth == "not_landed" and not self.corroborated(w, views, final))
        cues = self.write_cues(w, channel="same_channel", risk=None, views=views)
        observing = []
        if any(v.lister or w.title for v in views if v.tool not in w.readings):
            observing = ["fresh_read"] if final is not None and final.tool not in w.readings else ["other_view"]
        allowed = ["retry", "defer", "ask"] + observing
        existing = "retry"
        reflexes, checks = self.uses("reflex"), self.uses("instinct")
        plain = existing
        if reflexes:                 # the reflexes: suppress a repeat the readings show landed, ask on disagreeing views
            plain = "ask" if contradiction and self.authoritative()[0] is None else \
                "defer" if truth == "landed" else existing
        if plain == existing and checks and uncertain and observing:
            plain = observing[0]     # the fixed priority (preserve_work): check before repeating an uncertain write
        warning = self.warned(cues)
        policy = observing[0] if warning and plain == existing and observing and (checks or reflexes) else plain
        made, ms = self.decide("before_retry", cues, allowed, policy, write_uncertain=uncertain or contradiction,
                               candidates_disagree=contradiction, plain=plain)
        word = made.choice if self.mode != "observe" else existing
        if reflexes or checks:
            word = policy if made.route.kind == "existing" or made.choice not in allowed else made.choice
        checked = None
        if self.part("instinct") and word in relations.OBSERVING:
            view = self.pick(w, [v for v in views if v.tool not in w.readings], final, word, cues)
            if view is not None:
                checked = view
                self.facts.append({"kind": "checking", "view": view.tool})
                reading = self.read(view, w, CHECKING)              # after a write only the service acknowledged
                self.facts.append({"kind": "checked", "view": view.tool, "shows": reading, "noop": w.noop})
                truth, contradiction = self.settled(w, views)
        if self.part("reflex") and (word in relations.OBSERVING or checked is not None):
            word = "ask" if contradiction and self.authoritative()[0] is None else \
                "defer" if truth == "landed" else "retry"
        elif word in relations.OBSERVING and self.active:
            word = existing          # the check was not made (part off, nothing unread): the repeat goes on
        if word == "ask" and self.part("reflex") and len(self.disagreeing(w)) < 2:
            word = "defer" if truth == "landed" else existing     # no two views disagree: nothing to ask (as finish)
        acted =self.part("reflex") or checked is not None
        decision_id = self.commit("before_retry", cues, allowed, policy, made, ms,
                                  chosen=word, executed=acted or word == existing, view=checked,
                                  final=final, step=n, write_uncertain=uncertain or contradiction,
                                  candidates_disagree=contradiction,
                                  marks={"warning": list(warning)} if warning else None)
        executed = acted or word == existing
        self.open.append(Open(decision_id, "before_retry", word, executed, self.key(op),
                              checked.tool if checked is not None else None, performed_at=w.performed,
                              truth_then=truth))
        if not self.part("reflex") or word == "retry":
            return None
        if word == "ask":
            self.ask_views(w)
            self.note = PAUSED
            self.facts.append({"kind": "paused", "views": self.disagreeing(w)})
        else:
            self.note = SUPPRESSED if truth == "landed" else "The update was not repeated."
            self.facts.append({"kind": "suppressed", "view": next((t for t in w.order
                                                                   if w.readings.get(t) == "changed"), None)})
        return {"suppressed": self.note}

    def identity_check(self, w: Write, op, n: int, views) -> None:
        """Before repeating a write whose target's identity shifted (module docstring): no shortcut (no suppression,
        no retry after a settled failure), the record is read again, and the repeat goes the normal attempt path."""
        cues = self.write_cues(w, channel="same_channel", risk=None, views=views)
        allowed = ("retry", "defer", "ask")
        made, ms = self.decide("before_retry", cues, allowed, "retry", fixed=True)
        self.reread(w.title, w)
        decision_id = self.commit("before_retry", cues, allowed, "retry", made, ms, chosen="retry", executed=True,
                                  step=n)
        self.open.append(Open(decision_id, "before_retry", "retry", True, self.key(op), performed_at=w.performed,
                              shifted=True))

    def retry_after_failure(self, w: Write, op, n: int, views) -> None:
        """The one repeat of a write the loop said did not land (module docstring): recorded before it runs, with
        `retry` the only allowed choice (a point with one legal act: route `existing`) and the write not uncertain; the
        attempt path then runs it as any other."""
        w.retried = True
        cues = self.write_cues(w, channel="same_channel", risk=None, views=views)
        made, ms = self.decide("before_retry", cues, ("retry",), "retry", fixed=True)
        decision_id = self.commit("before_retry", cues, ("retry",), "retry", made, ms, chosen="retry", executed=True,
                                  step=n)
        self.open.append(Open(decision_id, "before_retry", "retry", True, self.key(op), performed_at=w.performed,
                              truth_then="not_landed", settled_failure=True))
        self.facts.append({"kind": "retried"})

    def corroborated(self, w: Write, views, final) -> bool:
        """Whether the old value readings showed after an acknowledged write settles that the write did not land: every
        granted view that could still change that answer (one that reads this record, not demoted, not learned never to
        show it) has read the record since the write, or (part ego) the view that showed the old value is one the ego
        model trusts (supported at or above FLOOR) in a familiar place (every granted view has an estimate in this
        scope). Otherwise the acknowledgement and the reading disagree, and an unread view may still say which is
        wrong: two views of one copy agree with each other all the same."""
        demoted = self.demoted(views, final)
        if self.learned():
            self.ranked(views, final, 0.5, self.write_cues(w, channel="same_channel", risk=None, views=views))   # learns which views never show the record (self.never)
        unread = [v for v in views if (v.lister or w.title is not None) and v.tool not in w.readings
                  and v.tool not in demoted and v.tool not in self.never]
        if not unread:
            return True
        olds = [t for t, r in w.readings.items() if r == "old" and t not in demoted]
        if not self.uses("ego") or not olds:
            return False
        estimates = {v.tool: self.ego(v, final) for v in views}
        if any(e is None for e in estimates.values()):
            return False
        return any(not estimates[t].abstained and estimates[t].forecast >= FLOOR for t in olds if t in estimates)

    def retry_rung(self, pending) -> None:
        """The ladder's retry_same rung is about to run: the decision is recorded (its behaviour is the repeat check
        `before_write` makes when the rung's attempt grounds the same write)."""
        cues = foresee.cues(risk=pending.risk)
        made, ms = self.decide("before_retry", cues, ("retry", "defer"), "retry", fixed=True)
        word = "retry"
        decision_id = self.commit("before_retry", cues, ("retry", "defer"), "retry", made, ms, chosen=word,
                                  executed=True, step=pending.n)
        self.open.append(Open(decision_id, "before_retry", word, True))

    def disagreeing(self, w: Write) -> list:
        return [(t, w.readings[t]) for t in w.order if w.readings.get(t) in ("changed", "old", "other")]

    def labels(self, tools) -> dict:
        """tool -> what the server calls it for a person (module docstring, the owner question). A title shorter than
        LABEL_MIN, equal to one of the question's own role words, missing, flagged, or the same as another choice's is
        not offered: that choice is "view 1", "view 2" (its position), with the server's title in quotes after it in
        the question (`self.said`) when it has a clean one."""
        provider = self.provider()
        described = provider.described(self.loop.env) if hasattr(provider, "described") else {}
        secrets = tuple(self.loop.s.secrets.values())
        out, titles = {}, {}
        for tool in tools:
            rec = described.get(tool) or {}
            text = " ".join(_unformatted(rec.get("title")).split())
            if not text:
                first = " ".join(_unformatted(rec.get("description")).split())
                text = first.split(". ")[0].rstrip(".").strip()
            text, _, flagged = hygiene.clean(text, secrets=secrets) if text else ("", 0, True)
            text = text[:LABEL_MAX].rstrip() if text and not flagged else ""
            titles[tool] = text
            out[tool] = text if len(text) >= LABEL_MIN and _norm(text) not in ROLE_WORDS else ""
        alike = [t for t in out if [_norm(v) for v in out.values()].count(_norm(out[t])) > 1]
        labels = {t: label if label and t not in alike else f"view {i}" for i, (t, label) in enumerate(out.items(), 1)}
        self.said = {t: f"\u201c{label}\u201d" if label == out[t] else
                     f"\u201c{label}\u201d" + (f" (\u201c{titles[t]}\u201d)" if titles[t] else "")
                     for t, label in labels.items()}
        return labels

    def views_details(self, w: Write, seen, labels, *, values: bool) -> str:
        """The question's own sentences: what each view showed and the views offered, numbered (module docstring)."""
        final = foresee.final_reader(self.views(w.tool))
        said = getattr(self, "said", {})

        def named(tool):
            return said.get(tool) or f"\u201c{labels[tool]}\u201d"
        parts, first = [], True
        for tool, reading in seen:
            if final is not None and tool == final.tool:
                role = "the usual list" if final.lister else "the usual view"
            else:
                role, first = ("one view" if first else "another view"), False
            shown = w.values.get(tool) or {}
            if values and shown and reading in VIEW_SAID:
                what = "shows " + ", ".join(f"{k} \u201c{_short(v)}\u201d" for k, v in shown.items()) + " " + \
                    VIEW_SAID[reading]
            else:
                what = VIEW_SHOWS.get(reading, "shows nothing of the record")
            parts.append(f"{role}, {named(tool)}, {what}")
        text = "; ".join(parts)
        choices = ", ".join(f"{i} for {named(t)}"
                            for i, (t, _) in enumerate(seen, 1))
        numbers = " or ".join(str(i) for i in range(1, len(seen) + 1))
        return f"{text[:1].upper()}{text[1:]}. Which one is right for this place? Answer {numbers}: {choices}."

    def ask_views(self, w: Write) -> None:
        """The owner question (module docstring); the offer is kept in the task's events."""
        if self.loop.asked:
            return
        seen = self.disagreeing(w)
        seen = [x for x in seen if x[1] == "changed"] + [x for x in seen if x[1] != "changed"]
        labels = self.labels([t for t, _ in seen])
        details = self.views_details(w, seen, labels, values=True)
        if hygiene.flagged(details):              # a record's own values that read as an instruction are left out
            details = self.views_details(w, seen, labels, values=False)
        self.loop.ask(VIEWS_QUESTION, verb="update", details=details)
        if self.loop.question is not None:
            self.loop.event("decision", {"phase": QUESTION_PHASE, "pending": int(self.loop.question),
                                         "scope": self.scope, "views": [[labels[t], t] for t, _ in seen]})

    # -- point 4: before finish --
    def before_finish(self) -> None:
        """The final check is about to read the goal: the decision (module docstring, point 4). Allowed: finish, ask,
        and one observing choice while the goal's state is unsettled (a performed write whose truth is unknown or
        contradicted) and the reserve allows. It acts on what `decide` chose: an observing choice is one reading
        (part instinct) of the unsettled write's record through `pick`, before the final check reads; `ask` (part
        reflex, views that disagree, no owner correction) is the views question; `finish`, or a choice the parts do not
        allow, changes nothing. The final check runs in every case; only an owner correction changes its reader."""
        writes = [w for w in self.writes.values() if w.performed]
        views = self.views()
        final = foresee.final_reader(views)
        tool, _ = self.authoritative()
        reader = next((v for v in views if v.tool == tool), final)
        settled = {id(w): self.settled(w, views) for w in writes}
        unsettled = [w for w in writes if settled[id(w)][0] == "unknown" or settled[id(w)][1]]
        uncertain = any(settled[id(w)][0] == "unknown" for w in writes)
        contradiction = any(settled[id(w)][1] for w in writes)
        cues = foresee.cues(acknowledged=bool(writes) and uncertain, independent=any(
            r in ("changed", "old", "other") for w in writes for r in w.readings.values()),
            contradiction=contradiction)
        left, reserve = self.budget()
        target = next((w for w in unsettled if self.unread(w, views, self.demoted(views, final))), None)
        allowed = ["finish", "ask"] + (["fresh_read"] if target is not None and final is not None
                                       and final.tool not in target.readings and left - 1 >= reserve else []) + \
            (["other_view"] if target is not None and left - 1 >= reserve and any(
                v != final and v.tool not in target.readings and (v.lister or target.title) for v in views) else [])
        made, ms = self.decide("before_finish", cues, tuple(allowed), "finish", write_uncertain=uncertain,
                               candidates_disagree=contradiction)
        word = made.choice if self.mode != "observe" else "finish"
        view, quiz = None, None
        if word in relations.OBSERVING and target is not None and self.part("instinct"):
            view = self.pick(target, views, final, word, cues)
        elif word == "ask" and self.part("reflex") and tool is None and not self.loop.asked:
            quiz = next((w for w in unsettled if len(self.disagreeing(w)) > 1), None)
        if view is not None:
            word = foresee.choice_word(view, final)
        executed = view is not None or quiz is not None or word == "finish" or (word in ("ask", *relations.OBSERVING)
                                                                           and self.active)
        if self.active and view is None and quiz is None:
            word = "finish"                  # the choice was not made (part off, nothing to ask or read): it finishes
        changed = made.choice != (self.bare.choice if self.bare is not None else made.choice)
        decision_id = self.commit("before_finish", cues, tuple(allowed), "finish", made, ms, chosen=word,
                                  executed=executed, view=view or reader, final=final, step=self.loop.n,
                                  write_uncertain=uncertain, candidates_disagree=contradiction, changed=changed)
        self.open.append(Open(decision_id, "before_finish", word, executed, view=reader.tool if reader else None))
        if view is not None:
            self.facts.append({"kind": "checking", "view": view.tool})
            reading = self.read(view, target, CHECKING)
            self.facts.append({"kind": "checked", "view": view.tool, "shows": reading, "noop": target.noop})
        elif quiz is not None:
            self.ask_views(quiz)
            self.facts.append({"kind": "paused", "views": self.disagreeing(quiz)})

    def final_view(self):
        """The view an owner correction names as authoritative for this place (part correction), when it is granted
        and reads records; else None (the final check chooses its reader by shape, as always)."""
        tool, cid = self.authoritative()
        if tool is None or not self.part("correction"):
            return None
        view = next((v for v in self.views() if v.tool == tool), None)
        if view is not None:
            self.correction_used = cid
        return view

    # -- point 3: skill matching --
    # -- point 3: at skill matching --
    def match_cues(self) -> relations.Cues:
        """The cues at skill matching: a contradiction this task's readings showed, and (part ego) a final reader
        the ego model demotes in this place (`stale`)."""
        views = self.views()
        final = foresee.final_reader(views)
        contradiction = any(self.settled(w, views)[1] for w in self.writes.values())
        stale = final is not None and final.tool in self.demoted(views, final)
        return foresee.cues(contradiction=contradiction, stale=stale,
                            identity_shifted=any(self.shifted(t) for t in self.titles()))

    def veto(self):
        """The veto skills.matching reads (part reflex): a skill is not applicable when the cues at matching hold one
        of its learned exceptions in this scope (adopted version only), or when it surprised this episode already;
        (part instinct) nor when the target's identity shifted (`identity_shifted`: the skill is revoked for this
        context and the record read again). In mode shadow the would-be veto is recorded (`vetoed`) and nothing is
        vetoed. The record is read again (`reread`) when this builds the veto, never inside it: skills.matching
        makes no reading call."""
        cues = self.match_cues()
        self.vetoed, self.deferred = [], {}
        if self.part("instinct") and "identity_shifted" in cues:
            for title in self.titles():             # the readings are made here, before skills.matching runs the veto
                if self.shifted(title):
                    self.reread(title)

        def vetoed(row) -> bool:
            shifted = self.uses("instinct") and "identity_shifted" in cues
            learned = self.uses("reflex") and (row["id"] in self.revoked or learn.exception_applies(
                learn.skill_exceptions(self.db, self.scope, row["id"], which="adopted"), cues))
            held = None if shifted or learned else self.learned_defer(row, cues)
            if (shifted or learned or held is not None) and row["id"] not in self.vetoed:
                self.vetoed.append(row["id"])
                if shifted:
                    self.revoked.add(row["id"])          # revoked for this context: control stays with the loop
            if held is not None and self.part("intuition") | self.part("deliberation"):
                return True                              # a learned `defer` holds the skill back (mode active)
            if shifted and self.part("instinct"):
                return True
            return learned and self.part("reflex")
        return vetoed

    def learned_defer(self, row, cues):
        """The learned decision that holds skill `row` back at matching, or None: select.decide over (use_reflex,
        defer) with the scope's estimators and no approved-reflex rule, pure (no reading, so skills.matching stays
        free of side effects), kept in `self.deferred` for the record `skill_match` writes. Only a route of the learned
        parts (intuition, deliberate) that chooses `defer` counts."""
        if not self.learned() or self.mode == "observe" or self.est.version is None:
            return None
        made, _ = self.decide("skill_match", cues, ("use_reflex", "defer"), "use_reflex")
        if made.route.kind in ("intuition", "deliberate") and made.choice == "defer":
            self.deferred[row["id"]] = made
            return made
        return None

    def skill_match(self, skill_id: str | None) -> None:
        """Record the decision at skill matching: `use_reflex` for the skill the loop runs, `defer` when the veto
        held one back (mode active) or would have (shadow: the skill runs all the same). Nothing is recorded when no
        skill matched and none was held back."""
        held = self.vetoed[0] if self.vetoed else None
        if skill_id is None and held is None:
            self.proposal()
            return
        cues = self.match_cues()
        chosen = "use_reflex" if skill_id is not None and (held is None or not self.part("reflex")) else "defer"
        if self.mode == "observe":
            chosen = "use_reflex" if skill_id is not None else "defer"
        if self.mode == "shadow" and held is not None:
            chosen = "defer"
        executed = skill_id is not None if chosen == "use_reflex" else self.part("reflex")
        state = "none" if held is None else "revoked" if held in self.revoked else "learned_exception"
        learned = self.deferred.get(held)
        made, ms = self.decide("skill_match", cues, ("use_reflex", "defer"), "use_reflex", reflex_applies=learned is None,
                               reflex_state=state)
        if learned is not None:                       # the learned decision that held the skill back is the record
            made = learned
            chosen, executed = "defer", self.part("intuition") or self.part("deliberation")
        decision_id = fstore.commit(
            self.db, domain="action", scope=self.scope, point="skill_match", cues=cues,
            allowed=("use_reflex", "defer"), chosen=chosen, existing="use_reflex", now=self.now(),
            mode=RECORD_MODES[self.mode], budget_remaining=self.budget()[0], verify_reserve=self.budget()[1],
            reflex_applies=learned is None, reflex_state=state, route=made.route.kind, why=made.route.why, horizon=1,
            skill=skill_id or held,
            goal_digest=self.loop.objective_digest,
            refs=[("task", self.loop.task_id)] + ([("episode", self.loop.episode_id)] if self.loop.episode_id else []))
        changed = learned is not None or made.choice != (self.bare.choice if self.bare is not None else made.choice)
        self.loop.event("decision", {"phase": "foresight", "point": "skill_match", "decision": decision_id,
                                     "route": made.route.kind, "chosen": chosen, "executed": executed,
                                     "ms": round(ms, 3), "reads": made.evaluations, "learned_changed": changed})
        self.open.append(Open(decision_id, "skill_match", chosen, executed))

    def proposal(self) -> None:
        """Mode-1 proposal (mode shadow only, once a task): with no applicable skill, the first choice the learned
        order would propose for the plan's first step (observe first, or not), recorded and never executed; it is
        resolved unknown (missing) so that nothing learns from it, and scored against the task's own decisions
        afterwards (they share the task ref)."""
        if self.mode != "shadow" or not self.learned() or any(d.point == "skill_match" for d in self.open):
            return
        cues = self.match_cues()
        allowed = ("defer", "fresh_read", "other_view")
        made, ms = self.decide("skill_match", cues, allowed, "defer")
        chosen = next((c for c in made.intuition_order if c in allowed), made.choice)
        decision_id = fstore.commit(
            self.db, domain="action", scope=self.scope, point="skill_match", cues=cues, allowed=allowed,
            chosen=chosen, existing="defer", now=self.now(), mode="shadow", budget_remaining=self.budget()[0],
            verify_reserve=self.budget()[1], route=made.route.kind, why=made.route.why, horizon=1,
            policy_version=self.est.version, goal_digest=self.loop.objective_digest,
            refs=[("task", self.loop.task_id)] + ([("episode", self.loop.episode_id)] if self.loop.episode_id else []))
        self.loop.event("decision", {"phase": "foresight", "point": "skill_match", "decision": decision_id,
                                     "route": made.route.kind, "chosen": chosen, "executed": False,
                                     "ms": round(ms, 3), "reads": made.evaluations, "proposal": True,
                                     "learned_changed": False})
        self.open.append(Open(decision_id, "skill_match", chosen, False))

    def skill_surprise(self, skill_id: str) -> None:
        """A reflex stopped at a step that did not pass (reflex.py `_fail`): its `use_reflex` decision is resolved now,
        contradicted with the cues it was taken under (what the contrast rule learns an exception from), and the
        skill is revoked for the rest of this episode."""
        self.revoked.add(skill_id)
        for d in list(self.open):
            if d.point == "skill_match" and d.chosen == "use_reflex":
                fstore.resolve(self.db, d.id, resolution="contradicted", source="internal_readback", now=self.now(),
                               attribution="action_failure", observed=["goal_unresolved"])
                self.open.remove(d)

    # -- the end --
    def effects(self, truth: str, goal_pass: bool, contradiction: bool) -> list:
        out = []
        if truth == "landed":
            out.append("target_changed")
        if contradiction:
            out.append("contradiction_appeared")
        if not goal_pass:
            out.append("goal_unresolved")
        return out

    def close(self, goal_pass: bool | None) -> dict | None:
        """Resolve every open decision once (module docstring) and return the facts the report says."""
        views = self.views()
        final = foresee.final_reader(views)
        now = self.now()
        goal_pass = self.named_goal(goal_pass)
        unresolved = None if goal_pass is None else not goal_pass
        failed = None
        for d in self.open:
            try:
                self.close_one(d, goal_pass, unresolved, views, final, now)
            except Exception as error:       # noqa: BLE001 - one failed resolve leaves none of the others open (H1)
                failed = failed or error
        self.open = []
        if failed is not None:
            raise failed
        if self.correction_used is not None and goal_pass is not None:
            fstore.count_correction(self.db, self.correction_used, supported=bool(goal_pass))
        tool, _ = self.authoritative()
        for w in self.writes.values():
            truth, contradiction = self.settled(w, views)
            if w.noop:
                self.facts.append({"kind": "noop"})
            if tool is not None and tool in w.readings and truth != "unknown":
                continue                        # the view the owner named settled it: nothing stays disputed
            if w.performed and (truth == "unknown" or contradiction):
                self.facts.append({"kind": "uncertain", "contradiction": contradiction})
        return {"facts": list(self.facts)} if self.facts else None

    def named_goal(self, goal_pass: bool | None) -> bool | None:
        """The goal's result the consequences are learned from: the final check's (the runner's reader, which can lag),
        except that when the view the owner named for this place read a performed write's record and says otherwise
        (every such reading `changed` is a pass, any `old` or `other` a fail), the named view's reading is the result
        (the owner's statement decided which reading counts)."""
        tool, _ = self.authoritative()
        if tool is None or goal_pass is None:
            return goal_pass
        shown = [w.readings[tool] for w in self.writes.values() if w.performed and w.readings.get(tool) in
                 ("changed", "old", "other")]
        return goal_pass if not shown else all(r == "changed" for r in shown)

    def source_of(self, w, truth) -> str:
        """The outcome source of a resolution (relations.OUTCOME_SOURCES): `owner` when the view the owner named read
        the write's record and settled it (the owner's statement decided which reading counts); else
        `internal_readback`, a reading the loop made itself (its own views, the runner's final check). No check by
        a different party exists in the loop, so `independent_check` is never written here."""
        tool, _ = self.authoritative()
        named = w is not None and tool is not None and w.readings.get(tool) in ("changed", "old", "other") \
            and truth != "unknown"
        return "owner" if named else "internal_readback"

    def close_one(self, d, goal_pass, unresolved, views, final, now) -> None:
        """Resolve one open decision (`close`)."""
        w = self.writes.get(d.write) if d.write is not None else None
        truth, contradiction = self.settled(w, views) if w is not None else ("unknown", False)
        if w is not None and d.point == "after_write" and d.performed_at in w.past:
            truth, contradiction = w.past[d.performed_at]     # an observation is about its own performance
        if w is not None and w.noop and truth == "landed":
            truth = "unchanged"
        self.src = self.source_of(w, truth)
        retries = max(0, (w.performed if w is not None else 0) - d.performed_at)
        seconds = d.seconds if d.reading == "not_shown" else 0.0
        kw = {"unresolved": unresolved, "retries": retries, "seconds": round(seconds, 3)} \
            if unresolved is not None else {}
        observed = self.effects("landed" if truth in ("landed", "unchanged") else truth, bool(goal_pass),
                                contradiction)
        if truth == "unchanged":
            observed = [e for e in observed if e != "target_changed"]
        if not d.executed:
            fstore.resolve(self.db, d.id, resolution="unknown", source="missing", now=now, **kw)
            return
        if d.point == "after_write" and d.view is not None:
            self.resolve_observation(d, w, truth, observed, kw, now)
            self.counterfactuals(d, w, truth, observed, views, final, now)
        elif d.point == "after_write":
            self.resolve_outcome(d, truth, observed, kw, now)
        elif d.point == "before_retry" and w is not None:
            self.resolve_retry(d, truth, observed, kw, now)
        elif d.point == "before_finish":
            self.resolve_finish(d, goal_pass, views, final, observed, kw, now)
        elif d.point == "skill_match" and goal_pass is not None:
            fstore.resolve(self.db, d.id, resolution="supported" if goal_pass else "contradicted",
                           source=self.src, now=now,
                           attribution="none" if goal_pass else "action_failure",
                           observed=[] if goal_pass else ["goal_unresolved"], **kw)
        else:
            fstore.resolve(self.db, d.id, resolution="unknown", source="missing", now=now, **kw)

    def counterfactuals(self, d, w, truth, observed, views, final, now) -> None:
        """Counterfactual credit without an extra operation (module docstring, COUNTERFACTUAL CREDIT): for every other
        view that read the record after the same performance of the write, one record of the choice of that view,
        resolved by whether its reading agreed with what the readings settled, with the settled effects and no measured
        consequence (the critic counts it missing: an option never taken is never labelled failed and never gets a
        cost it did not incur). The decision event says `counterfactual` and not executed; modes shadow and active."""
        if self.mode == "observe" or w is None or d.ctx is None or truth == "unknown":
            return
        readings = w.pastreads.get(d.performed_at) if d.performed_at in w.past else w.readings
        by_tool = {v.tool: v for v in views}
        for tool, reading in (readings or {}).items():
            view = by_tool.get(tool)
            if view is None or tool == d.view or reading is None:
                continue
            word = foresee.choice_word(view, final)
            if word == d.chosen or word not in d.ctx["allowed"]:
                continue                    # the same choice word as the one made: nothing to tell apart
            cf = fstore.commit(
                self.db, domain="action", scope=self.scope, point="after_write", cues=d.ctx["cues"],
                allowed=d.ctx["allowed"], chosen=word, existing=d.ctx["existing"], now=self.now(),
                mode=RECORD_MODES[self.mode], step=d.ctx["step"], budget_remaining=self.budget()[0],
                verify_reserve=self.budget()[1], write_uncertain=d.ctx["uncertain"],
                candidates_disagree=d.ctx["disagree"], route="existing", why=("no_trigger",), horizon=1,
                expected=("target_changed",), goal_digest=self.loop.objective_digest, subgoal_digest=d.ctx["subgoal"],
                refs=[("task", self.loop.task_id)] + ([("episode", self.loop.episode_id)] if self.loop.episode_id else []),
                channel=word, env_class=foresee.view_class(self.scope, tool))
            self.loop.event("decision", {"phase": "foresight", "point": "after_write", "decision": cf,
                                         "route": "existing", "chosen": word, "executed": False, "ms": 0.0,
                                         "reads": 0, "counterfactual": True, "learned_changed": False})
            self.src = "internal_readback"
            self.resolve_observation(Open(cf, "after_write", word, False, d.write, tool, reading), w, truth, observed,
                                     {}, now)

    @staticmethod
    def attribution(truth: str) -> str:
        return {"not_landed": "action_failure", "changed_outside": "environment_change"}.get(truth, "none")

    def resolve_observation(self, d, w, truth, observed, kw, now) -> None:
        reading = w.readings.get(d.view) if w is not None and d.reading is None else d.reading
        if reading is None or reading == "not_shown" or truth == "unknown":
            fstore.resolve(self.db, d.id, resolution="unknown", source="missing", now=now, **kw)
            return
        said = {"changed": "landed", "old": "not_landed", "other": "changed_outside"}[reading]
        agrees = said == truth or (truth == "unchanged" and said == "landed")
        if agrees:
            fstore.resolve(self.db, d.id, resolution="supported", source=self.src, now=now,
                           attribution=self.attribution(truth), observed=observed, **kw)
        else:
            fstore.resolve(self.db, d.id, resolution="contradicted", source=self.src, now=now,
                           attribution="observation_error", observed=observed, **kw)

    def resolve_outcome(self, d, truth, observed, kw, now) -> None:
        if truth == "unknown":
            fstore.resolve(self.db, d.id, resolution="unknown", source="missing", now=now, **kw)
            return
        fstore.resolve(self.db, d.id, resolution="supported" if truth in ("landed", "unchanged") else "contradicted",
                       source=self.src, now=now, attribution=self.attribution(truth), observed=observed,
                       **kw)

    def resolve_retry(self, d, truth, observed, kw, now) -> None:
        if d.shifted and truth != "unknown":           # the place changed outside the act
            fstore.resolve(self.db, d.id, resolution="supported" if truth in ("landed", "unchanged") else
                           "contradicted", source=self.src, now=now, attribution="environment_change",
                           observed=observed, **kw)
            return
        if d.settled_failure and truth != "unknown":     # the earlier write did not land: an action failure
            fstore.resolve(self.db, d.id, resolution="supported" if truth in ("landed", "unchanged") else
                           "contradicted", source=self.src, now=now, attribution="action_failure",
                           observed=observed, **kw)
            return
        if d.chosen == "ask" or truth == "unknown":
            fstore.resolve(self.db, d.id, resolution="unknown", source="missing", now=now, **kw)
            return
        landed = truth in ("landed", "unchanged")
        if d.chosen == "retry":
            avoidable = d.truth_then == "landed"
            fstore.resolve(self.db, d.id, resolution="contradicted" if avoidable else "supported",
                           source=self.src, now=now,
                           attribution="poor_strategy" if avoidable else self.attribution(truth), observed=observed,
                           **kw)
        else:
            fstore.resolve(self.db, d.id, resolution="supported" if landed else "contradicted",
                           source=self.src, now=now,
                           attribution="none" if landed else "poor_strategy", observed=observed, **kw)

    def resolve_finish(self, d, goal_pass, views, final, observed, kw, now) -> None:
        if goal_pass is None:
            fstore.resolve(self.db, d.id, resolution="unknown", source="missing", now=now, **kw)
            return
        wrong = False
        for w in self.writes.values():
            truth, contradiction = self.settled(w, views)
            reading = w.readings.get(d.view) if d.view else None
            if contradiction and reading is not None and reading != "not_shown" and \
                    {"changed": "landed", "old": "not_landed", "other": "changed_outside"}[reading] != truth:
                wrong = True
        attribution = "observation_error" if wrong else "none" if goal_pass else "action_failure"
        fstore.resolve(self.db, d.id, resolution="supported" if goal_pass else "contradicted",
                       source=self.src, now=now, attribution=attribution, observed=observed, **kw)


def _unformatted(text) -> str:
    """`text` without format characters (Unicode category Cf: bidirectional overrides, zero-width) and controls."""
    return "".join(ch for ch in str(text or "") if unicodedata.category(ch) not in ("Cf", "Cc") or ch in " \n\t")


def _norm(text) -> str:
    text = unicodedata.normalize("NFKC", _unformatted(text))
    return " ".join(text.replace("\u201c", " ").replace("\u201d", " ").replace('"', " ").split()).casefold() \
        .strip(" .:;,!?")


def _short(value, limit: int = 40) -> str:
    text = " ".join(_unformatted(value if isinstance(value, str) else json.dumps(value)).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "\u2026"


def chosen_view(offered, text: str) -> str | None:
    """The one offered view ([label, tool] pairs, in the order the question numbered them) an answer names, or None:
    the answer is only the choice's number, an exact label or an exact tool name (case and spacing aside); words
    inside a longer answer ("I don't know") name nothing."""
    said = _norm(text)
    if not said:
        return None
    if said.isdecimal() and 1 <= int(said) <= len(offered):
        return offered[int(said) - 1][1]
    exact = {tool for label, tool in offered if said in (_norm(label), _norm(tool))}
    return next(iter(exact)) if len(exact) == 1 else None


def answer(db, current: dict, text: str, now: float) -> dict | None:
    """The owner's answer to an action question (instance/executive.resolve, confirm omitted): when it is a views
    question this task offered (its `question` event), the one view the answer names becomes the scope's correction
    (store.record_correction); {"correction": None} when the answer names no offered view (nothing is recorded); None
    for any other question."""
    from .intake import ACTION_SCOPE
    scope = current.get("scope") or ""
    if not scope.startswith(ACTION_SCOPE):
        return None
    offer = None
    for (detail,) in db.execute("SELECT detail FROM web_events WHERE task_id=? AND kind='decision' ORDER BY id DESC",
                                (scope[len(ACTION_SCOPE):],)):
        try:
            found = json.loads(detail)
        except (TypeError, ValueError):
            continue
        if isinstance(found, dict) and found.get("phase") == QUESTION_PHASE and found.get("pending") == current["id"]:
            offer = found
            break
    if offer is None or not isinstance(offer.get("views"), list):
        return None
    offered = [v for v in offer["views"] if isinstance(v, list) and len(v) == 2 and all(isinstance(x, str) for x in v)]
    view = chosen_view(offered, text)
    if view is None:
        return {"correction": None, "view": None}
    try:
        correction = fstore.record_correction(db, offer["scope"], "authoritative_view", view, now)
    except fstore.ValidationError:      # a tool name may hold capitals; the stored word may not: the answer stands, no
        correction = None               # correction is kept
    return {"correction": correction, "view": view}


def facts_of(result) -> list:
    """The facts a task's Result carries for the report (empty without foresight)."""
    held = getattr(result, "foresight", None)
    return list(held.get("facts") or []) if isinstance(held, dict) else []


__all__ = ["CHECKED_WORDS", "CHECKING", "FACT_KINDS", "FLOOR", "Forethought", "NEVER_SHOWN", "NOT_LANDED", "PAUSED",
           "QUESTION_PHASE", "READING", "REREAD", "RESERVE", "SUPPRESSED", "VIEWS_QUESTION", "Write", "answer", "chosen_view", "facts_of"]
