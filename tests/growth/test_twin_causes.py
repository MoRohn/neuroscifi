"""The declarations typed.json, kinds.json and S1.json (tests/data/continual/twin/differences) hold no row that the cause
each states does not explain. A replaced row is the row it replaces but for numbers that move (ids given in the order of
the record, one way through the whole declaration), or it is of a kind named here with the change that kind may have; what
is left over is none. (gate.json, routes.json and agenda.json: test_twin_declared.py.)"""
from collections import Counter
import json
import re

import pytest

import growth_scans
from test_twin_run import TWIN, line

TYPED, KINDS, S1 = [json.loads((TWIN / "differences" / f"{name}.json").read_text(encoding="utf-8"))["changes"]
                    for name in ("typed", "kinds", "S1")]
TOKEN = re.compile(r"<(\w+):(\d+)>")
# Numbers that stand for the place of a row, not for what it says: a row's own id, the ledger row a skill names, and the
# file's size (compared on its own where it is the cause).
PLACE = re.compile(r'("(?:id|ledger_id)": |last_event\\*": ?|file_bytes\\*": ?)\d+')


def said(row) -> str:
    """A row without the numbers that move."""
    return PLACE.sub(r"\1N", TOKEN.sub(r"<\1>", line(row)))


def rows(change, side) -> list:
    return change.get(side, [])


def opened(value):
    """A value with its JSON texts read and without the numbers of ids; an instant `T+n` and `<varies>` stand bare in them."""
    if isinstance(value, str) and value[:1] in "[{":
        try:
            return opened(json.loads(re.sub(r"(?<=[:\[, ])(T\+-?\d+|<varies>)(?=[,}\]])", r'"\1"', value)))
        except ValueError:
            return value
    if isinstance(value, dict):
        return {k: opened(v) for k, v in value.items()}
    return [opened(v) for v in value] if isinstance(value, list) else TOKEN.sub(r"<\1>", value) \
        if isinstance(value, str) else value


def changed(was, now, path="") -> dict:
    """{where: (before, after)} of every value that differs, or list of another length; the numbers of a place left out."""
    if isinstance(was, dict) and isinstance(now, dict):
        return {k: v for key in dict.fromkeys([*was, *now]) if key not in ("id", "ledger_id", "last_event", "file_bytes")
                for k, v in changed(was.get(key), now.get(key), f"{path}.{key}".lstrip(".")).items()}
    if isinstance(was, list) and isinstance(now, list) and len(was) == len(now):
        return {k: v for n, (a, b) in enumerate(zip(was, now)) for k, v in changed(a, b, f"{path}[{n}]").items()}
    return {} if was == now else {path: (was, now)}


def at(row) -> int | None:
    """When a row was written, in seconds of the week; None for one that does not say."""
    found = next((row[k] for k in ("created_at", "closed_at", "started_at", "at") if row.get(k)), None)
    return int(found.removeprefix("T+")) if isinstance(found, str) and found.startswith("T+") else None


def key(section, row):
    """What a row is, whatever its figures: the same thing in the reference and in the tree of today."""
    if not isinstance(row, dict):
        return row
    detail = opened(row.get("detail") or "{}") if section.endswith("events") else {}
    learning = detail.get("nervous", {})
    return at(row), row.get("step"), learning.get("step", learning.get("pass")), detail.get("phase"), detail.get("tool")


def skills_of(changes, side, state="live") -> dict:
    """{id: the skill} of one side of a declaration."""
    return {r["id"]: r for r in rows(changes[f"{state}.nervous_skills"], side)}


def belongs(section, row, skill) -> bool:
    """Whether a row is a skill's own: itself, its lessons, its trials, what the ledger says of it."""
    table = section.split(".")[-1]
    return {"nervous_skills": row.get("id") == skill["id"], "nervous_trials": row.get("skill_id") == skill["id"],
            "nervous_refs": row.get("owner_id") == skill["id"],
            "improvement_ledger": skill["lineage"] in (row.get("change") or "")}.get(table, False)


def left_over(section, change, of_removed=(), of_added=()) -> list:
    """[(the row before, the row now)] of all that says something else, but for the rows that belong to the skills named;
    None where a row stands alone."""
    was, now = ([r for r in rows(change, side) if not isinstance(r, dict) or not any(belongs(section, r, s) for s in skills)]
                for side, skills in (("removed", of_removed), ("added", of_added)))
    same = Counter(map(said, was)) & Counter(map(said, now))

    def rest(these):
        left, out = Counter(same), []
        for row in these:
            if left[said(row)]:
                left[said(row)] -= 1
            else:
                out.append(row)
        return out
    was, now = rest(was), rest(now)
    pairs = []
    for row in was:
        other = next((r for r in now if key(section, r) == key(section, row)), None)
        pairs.append((row, other))
        if other is not None:
            now.remove(other)
    return pairs + [(None, row) for row in now]


# The figures in which a pass, or a sub-step of the night, counts skills and their trials.
PASS = (r"detail\.nervous\.(induced|eligible|promoted|tried|operations|"
        r"parts\.(induce\.induced|trials\.(skills|trials|eligible)|promote\.promoted|regress\.replayed))")
WORD = r"detail\.nervous\.classes\[\d+\]\[2\]"
# {the figure a sub-step of the night returns: the figure of its own pass that it repeats}
REPEATED = {("nervous.trial", "done"): "trials.skills", ("nervous.trial", "n"): "trials.trials",
            ("nervous.promote", "promoted"): "promote.promoted", ("nervous.regress", "n"): "regress.replayed",
            ("nervous.induce", "made"): "induce.induced"}
EVENTS, SIZES = r"events|restored\.web_events", r"(live|restored)\.sleep_(cycles|snapshots|steps)"


def moved(a, b) -> int:
    """By how much a figure (a number, or a list that is counted) moves."""
    a, b = (len(v) if isinstance(v, list) else v or 0 for v in (a, b))
    return b - a


def repeats_its_pass(changes):
    """The rule of a night's sub-step: its figure moves by what the same figure of its own pass moves by."""
    def holds(where, a, b, was, _now):
        step = was["step"]
        part = REPEATED.get((re.sub(r"\.\d$", "", step), where.removeprefix("result.")))
        passes = [changed(opened(old), opened(new)).get(f"detail.nervous.parts.{part}", (0, 0))
                  for old, new in left_over("events", changes["events"]) if old and new
                  and at(old) == at(was) and opened(old["detail"]).get("nervous", {}).get("step") == step]
        return part is not None and [moved(a, b)] == [moved(*p) for p in passes]
    return holds


def of_learning(changes, sign, words) -> list:
    """What one skill more (`sign` 1) or fewer (-1) in the week moves: the figures of the passes, all one way, the word of a
    class, and the night's sub-steps that repeat their pass."""
    return [(EVENTS, PASS, lambda _where, a, b, *_: sign * moved(a, b) > 0),
            (EVENTS, WORD, lambda _where, a, b, *_: (a, b) in words),
            (r"(live|restored)\.sleep_steps", r"result\.(done|n|promoted|made)", repeats_its_pass(changes))]


def unexplained(changes, rules, of_removed=(), of_added=()) -> list:
    """Every difference of a declaration that no rule holds. `rules`: [(tables, where, whether (where, before, after, the row
    before, the row now) is as the cause says)]; a row that stands alone has the place ""."""
    out = []
    for section, change in changes.items():
        for was, now in left_over(section, change, of_removed, of_added):
            found = {"": (was, now)} if was is None or now is None else changed(opened(was), opened(now))
            assert found, (section, was, now)
            for where, (a, b) in found.items():
                if not any(re.fullmatch(tables, section) and re.fullmatch(place, where) and holds(where, a, b, was, now)
                           for tables, place, holds in rules):
                    out.append((section, key(section, was or now), where, a, b))
    return out


def marks(changes, side, state) -> list:
    """What the owner's undo refused, on one side."""
    return [mark for row in rows(changes[f"{state}.meta"], side) if row["key"] == "learning_gate.refused"
            for mark, _ in json.loads(row["value"])]


def one_numbering(changes) -> bool:
    """Whether the ids that move, move together: rows that differ in nothing else name, one for one, the same things."""
    there, back = {}, {}
    for section, change in changes.items():
        texts = [Counter(map(said, rows(change, side))) for side in ("removed", "added")]
        for was, now in zip(*([r for r in rows(change, side) if texts[0][said(r)] == texts[1][said(r)] == 1]
                              for side in ("removed", "added"))):
            for a, b in zip(TOKEN.findall(line(was)), TOKEN.findall(line(now))):
                if there.setdefault(a, b) != b or back.setdefault(b, a) != a:
                    return False
    return True


# ---- S1.json ---------------------------------------------------------------------------------------------------------
def test_schema_42_adds_its_own_empty_tables_and_the_pages_they_take_and_nothing_else():
    """The cause: the 14 tables of growth, empty. Only the schema's number, the list of tables and `file_bytes` differ,
    and the file is larger by one number of whole pages wherever a night wrote it down."""
    page, larger = 4096, set()
    for section, change in S1.items():
        was, now = change["removed"], change["added"]
        if section == "tables":
            assert was == [] and set(now) == set(growth_scans.WRITERS) and len(now) == len(set(now)) == 14
        elif section == "schema_version":
            assert (was, now) == ([41], [42])
        else:
            assert len(was) == len(now), section
            for a, b in zip(was, now):
                sizes = [[int(n) for n in re.findall(r'file_bytes\\*": ?(\d+)', line(r))] for r in (a, b)]
                bare = [re.sub(r'(file_bytes\\*": ?)\d+', r"\1N", line(r)) for r in (a, b)]
                birth = isinstance(a, dict) and a.get("key") == "birth"          # the line of birth names the schema's number
                bare[0] = bare[0].replace('schema_version\\": 41', 'schema_version\\": 42') if birth else bare[0]
                assert bare[0] == bare[1] and (birth or sizes[0]) and len(sizes[0]) == len(sizes[1]), (section, a, b)
                larger |= {n - m for m, n in zip(*sizes)}
    grown, = larger - {0}
    assert grown > 0 and grown % page == 0


# ---- typed.json ------------------------------------------------------------------------------------------------------
REFERENCE = json.loads((TWIN / "expected.json").read_text(encoding="utf-8"))
TYPED_AT = {at(s) for s in REFERENCE["steps"] if s["step"].startswith("request, typed interface")}
PASS_THAT_RAISED = 50760
# {the typed requests that now found a skill: what was learned by then that does what they ask}
SERVED = {216120: "nk_<nk:1>", 558060: "nk_<nk:3>"}


def taught_by_typed(changes) -> list:
    """The skills typed.json adds: those whose every source is a typed episode."""
    when = {e["id"]: at(e) for e in rows(changes["live.nervous_episodes"], "added")}
    sources = {}
    for ref in rows(changes["live.nervous_refs"], "added"):
        if ref["owner_kind"] == "skill" and ref["kind"] == "episode":
            sources.setdefault(ref["owner_id"], set()).add(when[ref["ref"]])
    return [s for i, s in skills_of(changes, "added").items() if sources.get(i) and sources[i] <= TYPED_AT]


def typed_rules(changes) -> list:
    alone = [(at(was or now), 1 if was is None else -1) for was, now in left_over("events", changes["events"])
             if was is None or now is None]

    def typed(row):
        return at(row) in TYPED_AT

    def counted(where, a, b, _was, now):
        """A night counts the events before it, and `growth` those since the night before."""
        nights = sorted({at(r) for r in rows(changes["live.sleep_cycles"], "added")})
        since = max([n for n in nights if n < at(now)], default=0) if where == "result.growth.rows" else 0
        return b - a == sum(n for when, n in alone if since < when <= at(now))

    def an_event(_where, was, now, *_):
        """The pass that raised and now ran; the skill's look, in place of the model's call and its answer."""
        row = opened(now or was)
        if at(row) == PASS_THAT_RAISED:
            return was is None and row["detail"]["nervous"]["induced"] == [["nk_<nk>", "novelty"]]
        return at(row) in SERVED and row["detail"].get("phase") == ("reflex" if was is None else "call")

    def its_skill(_where, a, b, _was, now):
        return a is None and SERVED.get(at(now)) in (now.get("skill_id"), json.loads(
            re.sub(r":(T\+\d+|<varies>)", r':"\1"', now.get("checkpoint") or "{}")).get("skill"))

    def served(before, after):
        return lambda _where, a, b, _was, now: at(now) in SERVED and (a, b) == (before, after)
    return [
        (r".*\.nervous_steps", r"intention\.i",
         lambda _w, a, b, _was, now: typed(now) and a > b == now["n"] - 1),
        (r".*\.web_tasks", r"checkpoint\.plan_body\.intentions",
         lambda _w, a, b, _was, now: typed(now) and a == [] and len(b) == 1
         and set(b[0]["parameters"].values()) <= {w.removeprefix("box/") for w in now["objective"].split()}
         | {f"box/{w}" for w in now["objective"].split()}),
        (r".*\.(nervous_episodes|web_tasks)", r"skill_id|checkpoint\.skill|result\.action\.skill", its_skill),
        (r".*\.nervous_episodes", "reflex", served(0, 1)), (r".*\.web_tasks", r"result\.action\.reflex", served(False, True)),
        (r".*\.(nervous_episodes|web_tasks)|steps", r"(usage\.|value\.)?model_calls", served(3, 1)),
        (r".*\.(nervous_episodes|web_tasks)", r"(usage\.)?tokens", served(45, 15)),
        (EVENTS, "", an_event), (EVENTS, r"detail\.post", served(None, "pass")),
        (SIZES, r"(.*\.rows\.web_events|.*lines\[\d+\]\.counts\.rows|result\.growth\.rows)", counted),
        (r".*\.(nervous_skills|improvement_ledger)", r"(evidence\.)?live_passed", lambda _w, a, b, *_: b - a == 1),
        (r".*\.meta", "value", lambda _w, a, b, *_: b == a + [["skill.<hex>", 0]]),
        ("steps", r"value\.(raised|ran)", lambda _w, _a, _b, was, _now: at(was) == PASS_THAT_RAISED),
        ("steps", "value", lambda _w, a, b, was, _now: at(was) == 302460 and b == ["skill", *a]),
        ("steps", r"value\.(learning_gate_carried\.refused|nervous_carried\.nervous_skills_carried)",
         lambda _w, a, b, *_: b - a == 1),
        *of_learning(changes, 1, {(a, b) for a in ("not_aligned", "unbound_parameter") for b in ("same_body", "induced")})]


def typed_left(changes) -> list:
    return unexplained(changes, typed_rules(changes), (), taught_by_typed(changes))


def test_the_typed_chain_explains_every_row_typed_json_replaces_or_adds():
    """The cause: a typed task keeps its plan, its steps are counted from the verified ones, and it looks a skill up. So
    typed steps are numbered from 0, typed tasks have their one intention, two typed tasks were served by a skill, and
    two skills whose sources are all typed are there with their own rows. Every other figure follows from those."""
    assert typed_left(TYPED) == []
    assert [(s["verbs"], s["state"]) for s in taught_by_typed(TYPED)] == [
        ('["create"]', "rolled_back"), ('["organize"]', "active")]
    assert one_numbering(TYPED)


def test_the_two_skills_typed_json_adds_have_their_sixteen_trials_each_and_no_other_row_of_trials_is_new():
    trials = Counter(t["skill_id"] for t in rows(TYPED["live.nervous_trials"], "added"))
    trials.subtract(Counter(t["skill_id"] for t in rows(TYPED["live.nervous_trials"], "removed")))
    assert {i: n for i, n in trials.items() if n} == {s["id"]: 16 for s in taught_by_typed(TYPED)}


# ---- kinds.json ------------------------------------------------------------------------------------------------------
def folder_skill(changes) -> list:
    """The skill kinds.json takes away: the one that creates."""
    return [s for s in skills_of(changes, "removed").values() if s["verbs"] == '["create"]']


def refused(changes, state) -> bool:
    """The marks of the folder skill are gone; those of the renaming skill stay, with one for each later task of its class
    that kept its plan, whose words are those the owner took back."""
    gone, = folder_skill(changes)
    lineage = next(s["lineage"] for s in skills_of(changes, "added", state).values() if s["state"] == "rolled_back")
    was, now = (marks(changes, side, state) for side in ("removed", "added"))
    kept = {m for m in was if not m.startswith(f"skill.{gone['lineage']}")}
    tasks = {t["id"]: opened(t)["checkpoint"]["plan_body"]["intentions"] for t in rows(changes[f"{state}.web_tasks"], "added")}
    episodes = rows(changes[f"{state}.nervous_episodes"], "added")
    first = next(e for e in episodes if f"skill.{lineage}.{e['id']}" in kept)
    asked = {f"skill.{lineage}.{e['id']}" for e in episodes if tasks.get(e["task_id"])
             and (e["intent_class"], e["env_class"]) == (first["intent_class"], first["env_class"])}
    return len(now) == len(set(now)) and set(now) == kept | asked


def kinds_rules(changes) -> list:
    return [(r"(live|restored)\.meta", "value", lambda _w, _a, _b, was, now: any(
                was in rows(changes[f"{state}.meta"], "removed") and refused(changes, state) for state in ("live", "restored"))),
            ("steps", "value", lambda _w, a, b, was, _now: at(was) == 302460 and a == ["skill", *b]),
            ("steps", r"value\.learning_gate_carried\.refused",
             lambda _w, a, b, *_: b - a == len(marks(changes, "added", "live")) - len(marks(changes, "removed", "live"))),
            ("steps", r"value\.nervous_carried\.nervous_skills_carried", lambda _w, a, b, *_: a - b == 1),
            *of_learning(changes, -1, {("induced", "not_enough"), ("same_body", "not_enough")})]


def kinds_left(changes) -> list:
    return unexplained(changes, kinds_rules(changes), folder_skill(changes), ())


def test_the_kind_of_the_goal_explains_every_row_kinds_json_replaces_or_removes():
    """The causes: no folder skill, since those tasks' goals do not say a folder, and a removed wording that stays removed for
    every task that kept a plan asking so. The folder skill goes with its own rows, the figures fall by it, and the marks
    are as `refused` says. No other row says anything new."""
    assert kinds_left(KINDS) == []
    gone, = folder_skill(KINDS)
    assert gone["state"] == "rolled_back" and one_numbering(KINDS)
    assert not any(s["verbs"] == '["create"]' for s in skills_of(KINDS, "added").values())


# ---- the tests above can fail ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("changes,left", [(TYPED, typed_left), (KINDS, kinds_left)], ids=["typed", "kinds"])
def test_a_figure_moved_in_any_row_of_a_declaration_is_left_unexplained(changes, left):
    """In each table in turn the last added row says one thing more: that row is left over, alone or in the place it has."""
    for section, change in changes.items():
        planted = json.loads(json.dumps(changes))
        row = planted[section]["added"][-1]
        row["planted"] = 1
        of_the_skill = section.split(".")[-1] in ("nervous_trials", "nervous_refs", "nervous_skills", "improvement_ledger")
        assert left(planted) or of_the_skill, section
        planted = json.loads(json.dumps(changes))
        planted[section]["added"].append(dict(planted[section]["added"][-1], id="a row of its own", skill_id=None,
                                              owner_id=None, change="another", planted=1))
        assert left(planted), section
