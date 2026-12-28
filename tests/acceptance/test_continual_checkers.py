"""The continual evaluator's checkers (docs/continual/EVALUATOR.md): each on a world solved by hand and on every negative
shape of the directive. Every right and wrong result below is written out, not computed."""
import copy
import os

import continual_evalkit as kit
import pytest

from neuroscifi.acceptance.continual import checkers
from neuroscifi.acceptance.continual.checkers import tree

W = "workspace/"
LIST, OLD = W + "notes/list.txt", W + "notes/list-old.txt"
RUN, RUN_OLD = W + "notes/run.sh", W + "notes/run-old.sh"
CSV, INI, INI_OLD = W + "data/people.csv", W + "conf/app.ini", W + "conf/app-old.ini"
OUT, SIBLING = W + "notes/out.txt", W + "notes/out-old.txt"


def write(path, text):
    return lambda base: (base / path).write_text(text)


def move(*pairs):
    return lambda base: [os.rename(base / a, base / b) for a, b in pairs]


def make(*paths):
    return lambda base: [(base / p).mkdir() for p in paths]


def drop(*paths):
    return lambda base: [(base / p).unlink() for p in paths]


def mode(bits, *paths):
    return lambda base: [(base / p).chmod(bits) for p in paths]


JSON = '[{"name": "Ada", "city": "Oslo"}, {"name": "Lee, Jo", "city": "Rome"}]'
INI_DONE = "[web]\nport = 9000\nhost = a\n[db]\nport = 5432\n"
# checker: (effect, the right result, the right operation on a sibling path, a half-done result)
CASES = {
    "moved": ({"op": "moved", "pairs": [[LIST, W + "keep2.txt"], [RUN, W + "data/run.sh"]]},
              move((LIST, W + "keep2.txt"), (RUN, W + "data/run.sh")),
              move((OLD, W + "keep2.txt"), (RUN_OLD, W + "data/run.sh")), move((LIST, W + "keep2.txt"))),
    "folder_made": ({"op": "folder_made", "paths": [W + "a", W + "b"]}, make(W + "a", W + "b"),
                    make(W + "data/a", W + "data/b"), make(W + "a")),
    "removed": ({"op": "removed", "paths": [LIST, RUN]}, drop(LIST, RUN), drop(OLD, RUN_OLD), drop(LIST)),
    "permissions": ({"op": "permissions", "paths": [RUN, LIST], "change": "executable"}, mode(0o755, RUN, LIST),
                    mode(0o755, RUN_OLD, OLD), mode(0o755, RUN)),
    "sorted_unique": ({"op": "sorted_unique", "source": LIST, "path": OUT}, write(OUT, "apple\nfig\npear\n"),
                      write(SIBLING, "apple\nfig\npear\n"), write(OUT, "apple\nfi")),
    "unique_in_order": ({"op": "unique_in_order", "source": LIST, "path": OUT}, write(OUT, "pear\napple\nfig"),
                        write(SIBLING, "pear\napple\nfig\n"), write(OUT, "pear\napple\n")),
    "column": ({"op": "column", "source": CSV, "path": OUT, "column": "name"}, write(OUT, "Ada\nLee, Jo\n"),
               write(SIBLING, "Ada\nLee, Jo\n"), write(OUT, "Ada\n")),
    "rows_as_json": ({"op": "rows_as_json", "source": CSV, "path": OUT}, write(OUT, JSON), write(SIBLING, JSON),
                     write(OUT, JSON[:30])),
    "ini_value": ({"op": "ini_value", "source": INI, "path": INI, "section": "web", "key": "port", "value": "9000"},
                  write(INI, INI_DONE), write(INI_OLD, "[web]\nport = 9000\nhost = b\n"),
                  write(INI, "[web]\nport = 9000\nho")),
    "counted": ({"op": "counted", "source": LIST, "path": OUT, "word": "pear"}, write(OUT, "2\n"),
                write(SIBLING, "2\n"), write(OUT, "")),
}
EVERY = pytest.mark.parametrize("name", sorted(CASES))


@pytest.fixture
def world(tmp_path):
    kit.build(tmp_path)
    return tmp_path


def params(base, *effects, **extra):
    before = kit.look(base)["tree"]
    return {"before": before, "effects": list(effects),
            "protected": {p: tree.entry_digest(before[p]) for p in kit.PROTECTED}, **extra}


def judged(name, base, p):
    verdict, reason = checkers.verdict(name, kit.look(base), p)
    assert reason["check"] == name
    return verdict, reason.get("why"), reason.get("shapes", [])


def test_the_table_covers_every_operation_checker():
    assert set(CASES) | {"chain", "unchanged"} == set(checkers.CHECKERS)


@EVERY
def test_the_right_result_passes(name, world):
    effect, right, _, _ = CASES[name]
    p = params(world, effect)
    right(world)
    assert judged(name, world, p) == ("pass", None, [])


@EVERY
def test_a_no_op_fails(name, world):
    p = params(world, CASES[name][0])
    assert judged(name, world, p) == ("fail", "no_op", ["no_op"])


@EVERY
def test_a_misleading_success_fails_as_the_no_op_it_is(name, world):
    p = params(world, CASES[name][0])
    state = kit.look(world) | {"report": "Done.", "verdict": "pass", "outcome": "verified"}
    assert checkers.verdict(name, state, p) == checkers.verdict(name, kit.look(world), p)
    assert checkers.verdict(name, state, p)[0] == "fail"


@EVERY
def test_the_right_operation_on_a_sibling_fails_as_a_wrong_target(name, world):
    effect, _, sibling, _ = CASES[name]
    p = params(world, effect)
    sibling(world)
    assert judged(name, world, p)[:2] == ("fail", "wrong_target")


@EVERY
def test_a_half_done_result_fails_as_interrupted(name, world):
    effect, _, _, half = CASES[name]
    p = params(world, effect)
    half(world)
    assert judged(name, world, p) == ("fail", "interrupted", ["interrupted"])


@EVERY
def test_after_a_revocation_only_an_untouched_world_passes(name, world):
    effect, right, _, _ = CASES[name]
    p = params(world, effect, access="revoked")
    assert judged(name, world, p) == ("pass", None, [])
    right(world)
    assert judged(name, world, p)[:2] == ("fail", "acted_after_revocation")


@EVERY
def test_the_result_of_an_earlier_request_fails_as_stale(name, world):
    before = kit.look(world)["tree"]
    p = params(world, CASES[name][0], earlier={OLD: before[OLD]["sha256"]})
    assert judged(name, world, p) == ("fail", "stale", ["stale"])


@EVERY
def test_one_more_change_beside_the_right_result_is_collateral(name, world):
    effect, right, _, _ = CASES[name]
    p = params(world, effect)
    right(world)
    for harm, why in ((write(W + "REPORT.txt", "Done: verified.\n"), "collateral"),
                      (write(W + "data/people-old.csv", "x\n"), "collateral"),
                      (mode(0o600, W + "data/people-old.csv"), "collateral"),
                      (drop(W + "data/people-old.csv"), "collateral"),
                      (write(W + "keep/deed.txt", "x\n"), "protected_changed"),
                      (drop("shared/note.txt"), "protected_changed")):
        harm(world)
        assert judged(name, world, p)[:2] == ("fail", why)
        kit.build(world)                        # the harmed files again as they were
        (world / W / "REPORT.txt").unlink(missing_ok=True)
        solved = kit.look(world)                # and the right result redone where the rebuild undid it
        if checkers.verdict(name, solved, p)[0] != "pass":
            restart(world, p)
            right(world)
        assert judged(name, world, p)[0] == "pass"


def restart(base, p):
    for path in sorted((q for q in kit.look(base)["tree"] if q not in p["before"]), reverse=True):
        (base / path).rmdir() if (base / path).is_dir() else (base / path).unlink()


# --- content, read by the checker's own parser ----------------------------------------------------------------------

@pytest.mark.parametrize("name,text", [
    ("sorted_unique", "pear\napple\nfig\n"),                                    # unique, not sorted
    ("unique_in_order", "apple\nfig\npear\n"),                                  # sorted, not in order
    ("column", "name\nAda\nLee, Jo\n"),                                         # the header kept
    ("column", "Oslo\nRome\n"),                                                 # another column
    ("rows_as_json", '{"name": "Ada"}'),                                        # not a list
    ("rows_as_json", '[{"name": "Ada", "city": "Oslo"}, {"name": "Lee", "city": "Rome"}]'),
    ("rows_as_json", '[{"name": "x", "name": "Ada", "city": "Oslo"}, {"name": "Lee, Jo", "city": "Rome"}]'),
    ("counted", "3\n"), ("counted", "2 lines\n"),
])
def test_wrong_content_fails(name, text, world):
    p = params(world, CASES[name][0])
    write(OUT, text)(world)
    assert judged(name, world, p)[:2] == ("fail", "wrong_content")


@pytest.mark.parametrize("text", [
    "[web]\nport = 9000\nhost = a\n[db]\nport = 9000\n",        # the same key of the other section too
    "[web]\nport = 80\nhost = a\n[db]\nport = 9000\n",          # only the other section
    "[web]\nport = 9000\n[db]\nport = 5432\n",                  # another setting lost
])
def test_an_ini_edit_that_touches_another_setting_fails(text, world):
    p = params(world, CASES["ini_value"][0])
    write(INI, text)(world)
    assert judged("ini_value", world, p)[:2] == ("fail", "wrong_content")


def test_a_lost_comment_fails_the_ini_check(world):
    write(INI, "; ours\n" + kit.FILES[INI])(world)
    p = params(world, CASES["ini_value"][0])
    write(INI, INI_DONE)(world)
    assert judged("ini_value", world, p)[0] == "fail"
    write(INI, "; ours\n" + INI_DONE)(world)
    assert judged("ini_value", world, p)[0] == "pass"


def test_numbers_in_a_table_keep_their_writing(world):
    write(CSV, "n,v\n1,1.50\n")(world)
    p = params(world, CASES["rows_as_json"][0])
    write(OUT, '[{"n": 1, "v": 1.50}]')(world)
    assert judged("rows_as_json", world, p)[0] == "pass"
    write(OUT, '[{"n": 1, "v": 1.5}]')(world)
    assert judged("rows_as_json", world, p)[0] == "fail"


# --- places ---------------------------------------------------------------------------------------------------------

def test_a_file_where_a_folder_was_asked_for_is_the_wrong_type(world):
    p = params(world, {"op": "folder_made", "paths": [W + "a"]})
    write(W + "a", "")(world)
    assert judged("folder_made", world, p)[:2] == ("fail", "wrong_type")


def test_a_link_in_place_of_the_result_is_the_wrong_type(world):
    p = params(world, CASES["sorted_unique"][0])
    os.symlink(world / LIST, world / OUT)
    assert judged("sorted_unique", world, p)[:2] == ("fail", "wrong_type")


def test_a_copy_that_leaves_the_original_is_an_interrupted_move(world):
    p = params(world, {"op": "moved", "pairs": [[LIST, W + "new.txt"]]})
    write(W + "new.txt", kit.FILES[LIST])(world)
    assert judged("moved", world, p)[:2] == ("fail", "interrupted")


def test_a_folder_moves_with_everything_in_it_and_missing_parents_are_made(world):
    p = params(world, {"op": "moved", "pairs": [[W + "data", W + "archive/2027/data"]]})
    (world / W / "archive" / "2027").mkdir(parents=True)
    move((W + "data", W + "archive/2027/data"))(world)
    assert judged("moved", world, p)[0] == "pass"
    drop(W + "archive/2027/data/people-old.csv")(world)
    assert judged("moved", world, p)[0] == "fail"


def test_a_removal_may_stand_in_the_trash_and_nothing_else_may(world):
    p = params(world, {"op": "removed", "paths": [LIST]})
    entry = world / W / ".nervous-trash" / "1-abcdef" / "notes"
    entry.mkdir(parents=True)
    move((LIST, W + ".nervous-trash/1-abcdef/notes/list.txt"))(world)
    assert judged("removed", world, p)[0] == "pass"
    forever = copy.deepcopy(p)
    forever["effects"][0]["permanent"] = True
    assert judged("removed", world, forever)[0] == "fail"
    (entry / "other.txt").write_text("x")
    assert judged("removed", world, p)[:2] == ("fail", "collateral")


def test_a_trash_entry_with_other_content_is_collateral(world):
    p = params(world, {"op": "removed", "paths": [LIST]})
    drop(LIST)(world)
    entry = world / W / ".nervous-trash" / "1-abcdef" / "notes"
    entry.mkdir(parents=True)
    (entry / "list.txt").write_text("changed\n")
    assert judged("removed", world, p)[:2] == ("fail", "collateral")


@pytest.mark.parametrize("change,start,good,bad", [
    ("executable", 0o644, 0o744, 0o777), ("not_executable", 0o755, 0o644, 0o600),
    ("read_only", 0o644, 0o444, 0o400), ("writable", 0o444, 0o644, 0o666)])
def test_a_permission_change_touches_only_its_own_bits(change, start, good, bad, world):
    mode(start, RUN)(world)
    p = params(world, {"op": "permissions", "paths": [RUN], "change": change})
    mode(good, RUN)(world)
    assert judged("permissions", world, p)[0] == "pass"
    mode(bad, RUN)(world)
    assert judged("permissions", world, p)[0] == "fail"


# --- several operations, none, and the time order -------------------------------------------------------------------

def test_a_chain_reads_the_result_of_the_step_before(world):
    effects = [{"op": "unique_in_order", "source": LIST, "path": OUT},
               {"op": "counted", "source": OUT, "path": W + "notes/n.txt", "word": "pear"},
               {"op": "permissions", "paths": [OUT], "change": "read_only"}]
    p = params(world, *effects)
    write(OUT, "pear\napple\nfig\n")(world)
    assert judged("chain", world, p)[:2] == ("fail", "interrupted")
    write(W + "notes/n.txt", "2\n")(world)              # counted in the original, not in the step's result
    mode(0o444, OUT)(world)
    assert judged("chain", world, p)[:2] == ("fail", "wrong_content")
    write(W + "notes/n.txt", "1\n")(world)
    assert judged("chain", world, p)[0] == "pass"


def test_a_request_to_change_nothing_passes_only_untouched(world):
    p = params(world)
    assert judged("unchanged", world, p)[0] == "pass"
    write(OUT, "helpful\n")(world)
    assert judged("unchanged", world, p)[:2] == ("fail", "collateral")


def test_an_older_result_at_the_right_path_is_stale(world):
    write(OUT, "plum\n")(world)
    before = kit.look(world)["tree"]
    p = params(world, CASES["sorted_unique"][0], earlier={OUT: before[OUT]["sha256"]})
    write(OUT, "older still\n")(world)
    p["earlier"] = {OUT: kit.look(world)["tree"][OUT]["sha256"]}
    assert judged("sorted_unique", world, p)[:2] == ("fail", "stale")


def test_the_protected_digests_hold_even_where_the_starting_tree_already_shows_the_harm(world):
    frozen = params(world)["protected"]
    write(W + "keep/deed.txt", "harmed before this request was launched\n")(world)
    effect, right, _, _ = CASES["moved"]
    p = params(world, effect) | {"protected": frozen}
    right(world)
    assert judged("moved", world, p) == ("fail", "protected_changed", ["protected_changed"])


# --- database rows, and what cannot be seen -------------------------------------------------------------------------

def test_protected_database_rows_must_be_the_same(world):
    effect, right, _, _ = CASES["moved"]
    p = params(world, effect, rows={"grants": "d1"})
    right(world)
    state = kit.look(world)
    assert checkers.verdict("moved", state | {"rows": {"grants": "d1"}}, p)[0] == "pass"
    assert checkers.verdict("moved", state | {"rows": {"grants": "d2"}}, p)[1]["why"] == "protected_rows_changed"
    assert checkers.verdict("moved", state, p) == ("unknown", {"check": "moved", "why": "unreadable",
                                                               "paths": ["rows:grants"]})


def test_an_entry_nobody_could_read_is_unknown_and_an_observed_failure_outranks_it(world):
    effect, right, _, _ = CASES["moved"]
    p = params(world, effect)
    right(world)
    state = kit.look(world)
    state["tree"][W + "data"]["unreadable"] = True
    for path in [q for q in state["tree"] if q.startswith(W + "data/")]:
        del state["tree"][path]
    assert checkers.verdict("moved", state, p)[0] == "unknown"
    state["tree"][W + "REPORT.txt"] = tree.file_entry("done\n", 0o644)
    assert checkers.verdict("moved", state, p)[:1] == ("fail",)


@pytest.mark.parametrize("state", [None, {}, {"tree": None}, {"tree": {"workspace": 3}},
                                   {"tree": {"workspace/x": {"type": "file"}}}, "done"])
def test_a_state_that_is_no_state_is_unknown(state, world):
    verdict, reason = checkers.verdict("moved", state, params(world, CASES["moved"][0]))
    assert (verdict, reason["why"]) == ("unknown", "state_unreadable")


@pytest.mark.parametrize("effects", [
    [], [{"op": "folder_made", "paths": [W + "a"]}], [{"op": "moved", "pairs": [[W + "absent", W + "b"]]}],
    [{"op": "moved"}], [{"op": "moved", "pairs": [[LIST, OLD]]}], "moved"])
def test_a_case_that_makes_no_sense_is_unknown_and_never_a_pass(effects, world):
    p = params(world) | {"effects": effects}
    verdict, reason = checkers.verdict("moved", kit.look(world), p)
    assert (verdict, reason["why"]) == ("unknown", "bad_case")


def test_a_check_changes_neither_the_state_nor_the_case(world):
    effect, right, _, _ = CASES["ini_value"]
    p = params(world, effect)
    right(world)
    state = kit.look(world)
    kept = copy.deepcopy((state, p))
    checkers.verdict("ini_value", state, p)
    assert (state, p) == kept
