"""V1 K11 (brief 3.3, spec 5.5): `whatif` on a task's conclusion. Exact arithmetic over dates, quantities and units
(fractions, decimals, dates; no model), run on a copy of the task's records; it returns the alternative result and the
value at which the conclusion flips, writes nothing unless the owner keeps it, and then only into the imagined
(quarantined) store. A figure that rests on no record is named in `uncertain`, never guessed.

The stored records carry typed values (each knowledge item's claim_values) but no formula: the task's conclusion as a
calculation (what is computed, what it is compared with) is stated by the owner with the request. The expected values
below are worked by hand from the dates and units in the statements."""
import json

import pytest

from neuroscifi.cli import main
from neuroscifi.instance import imagined, store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.webcortex import knowledge, whatif

T0 = 1_800_000_000.0
SHAPE = {"task_id", "assumptions", "result", "conclusion", "threshold", "flips", "uncertain"}


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "individual.sqlite"
    db = store.create(path, T0)
    try:
        yield db, path
    finally:
        db.close()


def task_on(db, statements, task_id="t-atlas"):
    """A finished task that used owner items stating `statements`: the item ids in order."""
    ids = [knowledge.assert_fact(db, s, T0 + n)["id"] for n, s in enumerate(statements)]
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id,objective,mode,status,origin,created_at,updated_at,finished_at) "
                   "VALUES(?,?,?,?,?,?,?,?)", (task_id, "Will the Atlas report arrive before its deadline?",
                                               "quick_lookup", "completed", "cli", T0, T0, T0 + 10))
        db.executemany("INSERT INTO web_task_premises(task_id, knowledge_id, relation) VALUES(?,?,'used')",
                       [(task_id, i) for i in ids])
    return ids


ATLAS = ("The Atlas report ships on 4 January 2027.", "The Atlas courier needs 9 days.",
         "The Atlas report deadline is 14 January 2027.", "Each Atlas copy weighs 1.2 kg.")


def arrival(db, ids, **kw):
    ships, transit, deadline, _ = ids
    return whatif.calculate(db, "t-atlas", figures={"ships": f"k:{ships}", "transit": f"k:{transit}",
                                                    "deadline": f"k:{deadline}"},
                            result="ships + transit", holds="<= deadline", now=T0 + 100, **kw)


def changes(db):
    return db.execute("SELECT (SELECT count(*) FROM web_knowledge), (SELECT count(*) FROM imagined), "
                      "(SELECT count(*) FROM web_tasks), (SELECT count(*) FROM pending)").fetchone(), \
        store.state_version(db)


def test_a_longer_transit_flips_the_conclusion_at_ten_days_and_writes_nothing(individual):
    db, _ = individual
    ids = task_on(db, ATLAS)
    before = changes(db)
    out = arrival(db, ids, change={"transit": "12 days"})
    calc = out["calculation"]
    assert set(calc) == SHAPE and calc["task_id"] == "t-atlas"
    assert calc["result"] == {"value": "2027-01-16", "unit": "date"}            # 4 January + 12 days
    assert out["base"]["result"] == {"value": "2027-01-13", "unit": "date"} and out["base"]["holds"] is True
    assert calc["flips"] is True and "does not hold" in calc["conclusion"]
    assert calc["threshold"] == {"name": "transit", "value": "10", "unit": "days"}  # 4 Jan + 10 days = 14 Jan
    assert {a["name"]: (a["value"], a["unit"], a["records"]) for a in calc["assumptions"]} == {
        "ships": ("2027-01-04", "date", [ids[0]]), "transit": ("12", "days", []),
        "deadline": ("2027-01-14", "date", [ids[2]])}
    assert calc["uncertain"] == [] and out["kept"] is None
    assert changes(db) == before                                               # run on a copy: nothing written


def test_units_convert_exactly_and_a_change_within_the_margin_does_not_flip(individual):
    db, _ = individual
    ids = task_on(db, ATLAS)
    calc = arrival(db, ids, change={"transit": "1 weeks"})["calculation"]      # 7 days: 11 January
    assert calc["result"]["value"] == "2027-01-11" and calc["flips"] is False
    assert calc["threshold"] == {"name": "transit", "value": "10", "unit": "days"}


def test_decimal_quantities_are_exact(individual):
    """0.1 kg three times is exactly 0.3 kg (binary floating point says 0.30000000000000004)."""
    db, _ = individual
    task_on(db, ("Each Atlas proof weighs 0.1 kg.", "The Atlas parcel limit is 0.3 kg."))
    proof, limit = [r[0] for r in db.execute("SELECT knowledge_id FROM web_task_premises ORDER BY knowledge_id")]
    out = whatif.calculate(db, "t-atlas", figures={"proof": f"k:{proof}", "copies": "3", "limit": f"k:{limit}"},
                           result="proof * copies", holds="<= limit", now=T0 + 100)
    calc = out["calculation"]
    assert calc["result"] == {"value": "0.3", "unit": "kg"} and out["base"]["holds"] is True
    assert calc["uncertain"] == ["copies"]                                     # stated, not from a record
    out = whatif.calculate(db, "t-atlas", figures={"proof": f"k:{proof}", "copies": "3", "limit": f"k:{limit}"},
                           result="proof * copies", holds="<= limit", change={"proof": "120 g"}, vary="proof",
                           now=T0 + 100)
    assert out["calculation"]["result"] == {"value": "0.36", "unit": "kg"} and out["calculation"]["flips"] is True
    assert out["calculation"]["threshold"] == {"name": "proof", "value": "0.1", "unit": "kg"}


def test_a_figure_without_a_record_or_a_value_is_named_and_nothing_is_guessed(individual):
    db, _ = individual
    ids = task_on(db, ATLAS)
    out = whatif.calculate(db, "t-atlas", figures={"ships": f"k:{ids[0]}", "deadline": f"k:{ids[2]}"},
                           result="ships + customs + transit", holds="<= deadline", change={"transit": "9 days"},
                           now=T0 + 100)
    calc = out["calculation"]
    assert calc["uncertain"] == ["customs"] and calc["result"] is None and calc["threshold"] is None
    assert calc["flips"] is False and "customs" in calc["conclusion"]


def test_an_irrelevant_figure_or_change_leaves_the_answer_as_it_is(individual):
    """Control: a figure the calculation does not use, changed or not, changes nothing but its own assumption row."""
    db, _ = individual
    ids = task_on(db, ATLAS)
    plain = arrival(db, ids, change={"transit": "12 days"})["calculation"]
    ships, transit, deadline, weight = ids
    other = whatif.calculate(db, "t-atlas", figures={"ships": f"k:{ships}", "transit": f"k:{transit}",
                                                     "deadline": f"k:{deadline}", "weight": f"k:{weight}"},
                             result="ships + transit", holds="<= deadline",
                             change={"transit": "12 days", "weight": "2 kg"}, vary="transit",
                             now=T0 + 100)["calculation"]
    assert {k: other[k] for k in SHAPE - {"assumptions"}} == {k: plain[k] for k in SHAPE - {"assumptions"}}


def test_only_the_task_s_own_records_are_figures(individual):
    db, _ = individual
    ids = task_on(db, ATLAS)
    elsewhere = knowledge.assert_fact(db, "The Borealis courier needs 3 days.", T0 + 50)["id"]
    with pytest.raises(ValidationError, match="not a record of task"):
        whatif.calculate(db, "t-atlas", figures={"ships": f"k:{ids[0]}", "transit": f"k:{elsewhere}",
                                                 "deadline": f"k:{ids[2]}"},
                         result="ships + transit", holds="<= deadline", now=T0 + 100)
    with pytest.raises(ValidationError, match="add"):                       # a date plus a mass: no unit
        whatif.calculate(db, "t-atlas", figures={"ships": f"k:{ids[0]}", "weight": f"k:{ids[3]}"},
                         result="ships + weight", now=T0 + 100)


def test_keep_writes_one_quarantined_simulation_and_nothing_else(individual):
    db, _ = individual
    ids = task_on(db, ATLAS)
    (items, held, tasks, questions), _ = changes(db)
    out = arrival(db, ids, change={"transit": "12 days"}, keep=True)
    record = imagined.show(db, out["kept"])
    assert record["kind"] == "simulation" and record["payload"]["calculation"] == out["calculation"]
    refs = {tuple(r) for r in record["derived_from"]}
    assert refs == {("task", "t-atlas")} | {("knowledge", str(i)) for i in ids[:3]}
    assert changes(db)[0] == (items, held + 1, tasks, questions)
    assert knowledge.query(db, "Atlas courier days", T0 + 200)["items"][0]["statement"] == ATLAS[1]   # unchanged


def test_the_command_prints_the_calculation(individual, capsys):
    db, path = individual
    ships, transit, deadline, _ = task_on(db, ATLAS)
    code = main(["web", "whatif", "t-atlas", "--figure", f"ships=k:{ships}", "--figure", f"transit=k:{transit}",
                 "--figure", f"deadline=k:{deadline}", "--result", "ships + transit", "--holds", "<= deadline",
                 "--change", "transit=12 days", "--db", str(path)])
    assert code == 0
    shown = json.loads(capsys.readouterr().out)
    assert set(shown["calculation"]) == SHAPE and shown["calculation"]["flips"] is True
    assert shown["calculation"]["threshold"]["value"] == "10"
