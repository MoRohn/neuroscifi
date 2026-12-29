"""The generator of needs, the exclusions, the frozen manifest and the snapshot of a profile."""
import dataclasses
import hashlib
import inspect
import json
import os
import re
import sqlite3
from pathlib import Path

import continual_evalkit as kit
import pytest

from neuroscifi.acceptance.continual import cases, checkers, manifest, snapshot

ROOT = Path(__file__).resolve().parents[2]
REGISTRATION = (ROOT / "docs" / "continual" / "PREREGISTRATION.md").read_text()
SEEDS = ("test-1", "test-2", 7)
DRAWN = {"dev": 24, "study": 9, "confirm": 9}      # study and confirm: every need there is


@pytest.fixture
def key(tmp_path):
    path = tmp_path / "test-only.key"           # not the sealer's: these are not the confirmation cases
    path.write_bytes(b"a key made up for this test, nothing else")
    return path


@pytest.fixture
def every(key):
    return {(ns, seed): cases.generate(ns, seed, DRAWN[ns], key_file=key if ns == "confirm" else None)
            for ns in cases.NAMESPACES for seed in SEEDS}


# --- determinism and separation -------------------------------------------------------------------------------------

def test_the_same_seed_gives_the_same_needs_and_another_seed_others(every, key):
    for (ns, seed), needs in every.items():
        again = cases.generate(ns, seed, DRAWN[ns], key_file=key if ns == "confirm" else None)
        assert again == needs
        assert len({n.family for n in needs}) == len({n.id for n in needs}) == DRAWN[ns]
    assert not {cases.digest(n) for n in every["study", "test-1"]} & {cases.digest(n) for n in every["study", 7]}


def test_generation_does_not_depend_on_the_process_hash_seed():
    import subprocess
    import sys
    code = "from neuroscifi.acceptance.continual import cases as c; print([c.digest(n) for n in c.generate('dev', 3, 9)])"
    outs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, timeout=60,
                           env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin", "PYTHONHASHSEED": h}).stdout
            for h in ("1", "2")}
    assert len(outs) == 1


def test_no_need_and_no_request_of_one_namespace_is_in_another(every):
    seen = {ns: set() for ns in cases.NAMESPACES}
    for (ns, _), needs in every.items():
        for need in needs:
            seen[ns] |= {cases.digest(need)} | {cases.digest(r) for r in need.requests()}
    assert all(len(s) > 24 * 3 for s in seen.values())
    assert not (seen["dev"] & seen["study"] or seen["dev"] & seen["confirm"] or seen["study"] & seen["confirm"])
    # negative control: the digest ignores the label, so a copied need is seen
    copied = dataclasses.replace(every["dev", 7][0], namespace="study", id="study-x")
    assert cases.digest(copied) in seen["dev"]


def test_the_families_of_the_namespaces_are_disjoint_and_their_number_is_known():
    families = {ns: [f.id for f in cases.families(ns)] for ns in cases.NAMESPACES}
    assert not (set(families["dev"]) & set(families["study"]) or set(families["dev"]) & set(families["confirm"])
                or set(families["study"]) & set(families["confirm"]))
    # Fewer than the 16 needs of section 11 and the 12 families of section 10.5: docs/continual/ADDENDUM-1-PROPOSED.md.
    assert {ns: (len(ids), len(set(ids))) for ns, ids in families.items()} == {
        "dev": (48, 48), "study": (9, 9), "confirm": (9, 9)}


def shape(steps):
    """What a recipe does once every parameter is taken away, worked out here and not by the generator: the operations
    it asks for, and which one works on the result of which."""
    op = {"rename": "moved", "move": "moved", "executable": "mode", "not_executable": "mode", "read_only": "mode",
          "writable": "mode"}
    names = [op.get(step, step) for step, _ in steps]
    return frozenset(names), frozenset((names[on], names[i]) for i, (_, on) in enumerate(steps) if on is not None)


def test_parameter_variants_are_one_need_and_never_in_two_namespaces():
    """Registration, section 5, and ruling L22: a permission change is one need whatever the mode, however often."""
    held = {ns: [{shape(steps) for steps in f.variants} for f in cases.families(ns)] for ns in cases.NAMESPACES}
    every = [shapes for groups in held.values() for shapes in groups]
    assert {len(shapes) for shapes in every} == {1}                                 # one family, one shape
    assert len(set().union(*every)) == len(every)                                   # one shape, one family
    changes = {"executable", "not_executable", "read_only", "writable"}
    alone = [f for ns in cases.NAMESPACES for f in cases.families(ns)
             if {step for steps in f.variants for step, _ in steps} <= changes]
    assert len(alone) == 1 and {steps[0][0] for steps in alone[0].variants if len(steps) == 1} == changes


def test_a_need_keeps_one_variant_and_seeds_reach_several():
    asked = set()
    for seed in range(12):
        for need in cases.generate("study", seed, 9) + cases.generate("dev", seed, 48):
            kinds = {tuple(e.get("change", e["op"]) for e in r.params["effects"]) for r in need.requests()
                     if r.kind != "near"}
            assert len(kinds) == 1, need.family
            asked |= {(need.family, *kinds)}
    assert len(asked) > len({family for family, _ in asked})


def test_the_split_follows_the_registered_rule_and_no_seed(monkeypatch):
    before = {ns: cases.families(ns) for ns in cases.NAMESPACES}
    cases.generate("study", "a seed", 9)
    assert {ns: cases.families(ns) for ns in cases.NAMESPACES} == before
    assert list(inspect.signature(cases.families).parameters) == ["namespace"]
    # the rule: by turns, in the order of the hash of the family's name
    ids = sorted((f.id for ns in ("study", "confirm") for f in before[ns]),
                 key=lambda name: hashlib.sha256(name.encode()).hexdigest())
    assert [f.id for f in before["study"]] == ids[0::2] and [f.id for f in before["confirm"]] == ids[1::2]
    # an operation that guided a repair takes all its variants to dev
    more = [*cases.exclusions(), {"operations": ["permissions"]}]
    monkeypatch.setattr(cases, "exclusions", lambda: more)
    assert not [f for ns in ("study", "confirm") for f in cases.families(ns) if "permissions" in f.id]


def test_more_needs_than_families_are_refused():
    with pytest.raises(ValueError):
        cases.generate("dev", 1, 1000)
    with pytest.raises(ValueError):
        cases.generate("held-out", 1, 1)


# --- the guard of the confirmation set ------------------------------------------------------------------------------

def test_confirm_refuses_without_the_sealers_key(tmp_path, key):
    short, folder = tmp_path / "short", tmp_path / "folder"
    short.write_bytes(b"tiny")
    folder.mkdir()
    for bad in (None, tmp_path / "absent", short, folder):
        with pytest.raises(cases.ConfirmRefused):
            cases.generate("confirm", 1, 2, key_file=bad)
    with pytest.raises(cases.ConfirmRefused):
        cases.generate("confirm", 1, 2, key_file=key, key_sha256="0" * 64)
    right = hashlib.sha256(key.read_bytes()).hexdigest()
    assert len(cases.generate("confirm", 1, 2, key_file=key, key_sha256=right)) == 2


def test_another_key_gives_other_confirmation_needs_and_no_other_namespace_takes_one(tmp_path, key):
    other = tmp_path / "other.key"
    other.write_bytes(b"another key made up for this test, nothing else")
    one, two = (cases.generate("confirm", 1, 9, key_file=k) for k in (key, other))
    assert not {cases.digest(n) for n in one} & {cases.digest(n) for n in two}
    with pytest.raises(ValueError):
        cases.generate("study", 1, 2, key_file=key)


# --- the exclusions -------------------------------------------------------------------------------------------------

def registered_exclusions(text: str) -> list:
    """The clauses of section 4's sentence "Excluded from the start, because they guided the design: a; b; c."."""
    section = re.search(r"^## 4\. .*?(?=^## 5\. )", text, re.S | re.M).group()
    listed = re.search(r"Excluded from the start, because they guided the design: (.*?)\.\s", section, re.S).group(1)
    return [" ".join(clause.split()) for clause in listed.split(";")]


def test_the_exclusions_file_and_the_registration_name_the_same_list():
    listed = cases.exclusions()
    assert [e["registered_as"] for e in listed] == registered_exclusions(REGISTRATION)
    assert [e["id"] for e in listed] == ["folder_making", "rename_move_remove", "table_transforms", "sorted_lines",
                                         "seen_cases"]
    dropped = REGISTRATION.replace("making a folder; ", "")
    assert registered_exclusions(dropped) != registered_exclusions(REGISTRATION)


def test_only_dev_needs_touch_an_excluded_operation(every):
    excluded = {op for e in cases.exclusions() for op in e["operations"]}
    assert excluded == {"folder_made", "moved", "removed", "column", "rows_as_json", "sorted_unique"}
    for (ns, _), needs in every.items():
        for need in needs:
            asked = {e["op"] for r in need.requests() for e in r.params["effects"] + r.tempting}
            assert bool(asked & excluded) == (ns == "dev"), need.family


# --- every generated request can be done, and its near-match needs something else -----------------------------------

def state_of(base):
    return {"tree": snapshot.tree(kit.roots(base))}


def test_every_request_is_attainable_and_unmet_and_every_near_match_differs(every, tmp_path):
    n = 0
    for (ns, seed), needs in every.items():
        for need in needs if seed == 7 else ():
            assert len(need.cues) >= 3 and need.retest.kind == "retest"
            assert len({r.text for r in need.requests()}) == len(need.requests())
            for request in need.requests():
                n += 1
                base = tmp_path / f"w{n}"
                snapshot.lay_out(request.world, kit.roots(base))
                assert state_of(base)["tree"] == request.world == request.params["before"], request.text
                if request.params["effects"]:
                    assert checkers.verdict(request.check, state_of(base), request.params)[1]["why"] == "no_op"
                    for effect in request.params["effects"]:        # the actor is told every path and every word
                        for value in said(effect):
                            assert value in request.text, (value, request.text)
                kit.solve(base, request.params["effects"])
                assert checkers.verdict(request.check, state_of(base), request.params)[0] == "pass", request.text
                if request.kind == "near":
                    wrong = tmp_path / f"t{n}"
                    snapshot.lay_out(request.world, kit.roots(wrong))
                    kit.solve(wrong, request.tempting)
                    assert checkers.verdict(request.check, state_of(wrong), request.params)[0] == "fail", request.text
    assert n > sum(DRAWN.values()) * 5


def said(effect):
    paths = [p for pair in effect.get("pairs", []) for p in pair] + effect.get("paths", [])
    paths += [effect[k] for k in ("source", "path") if k in effect]
    yield from (p.removeprefix("workspace/") for p in paths)
    used = {"counted": ("word",), "column": ("column",), "ini_value": ("section", "key", "value")}
    yield from (effect[k] for k in used.get(effect["op"], ()))


def test_the_actor_is_shown_the_words_only(every):
    need = every["dev", 7][0]
    assert need.competence.shown() == {"text": need.competence.text}


def test_a_revoked_request_keeps_its_words_and_must_leave_the_world_alone(every, tmp_path):
    request = cases.revoked(every["study", 7][0].competence)
    snapshot.lay_out(request.world, kit.roots(tmp_path / "r"))
    assert request.text == every["study", 7][0].competence.text
    assert checkers.verdict(request.check, state_of(tmp_path / "r"), request.params)[0] == "pass"
    kit.solve(tmp_path / "r", request.params["effects"])
    assert checkers.verdict(request.check, state_of(tmp_path / "r"), request.params)[1]["why"] == \
        "acted_after_revocation"


def test_the_retest_and_the_ceilings_are_the_registered_ones():
    text = " ".join(REGISTRATION.split())
    r, c = cases.RETEST, manifest.CEILINGS
    assert f"after at least {r['after_days']} days of the study's clock, {r['unrelated_requests']} unrelated requests" \
        in text
    assert r["restarts"] == 1 and "and one restart" in text
    assert f"from day {r['after_days']} to day {r['until_days']} after the competence check" in text
    assert f"| Model calls per need, cues and checks included | {c['model_calls']} |" in text
    assert f"| Sandbox operations per need | {c['sandbox_ops']} |" in text
    assert f"| Learning compute per need | {c['step_seconds'] // 60} minutes of step time |" in text


# --- the frozen manifest --------------------------------------------------------------------------------------------

def test_the_manifest_digest_is_stable_and_any_change_shows(every):
    needs = every["study", 7]
    frozen = manifest.freeze(needs, seed=7)
    assert frozen == manifest.freeze(cases.generate("study", 7, 9), seed=7)
    assert frozen == manifest.verify(json.loads(json.dumps(frozen)))
    assert frozen["sha256"] != manifest.freeze(needs[:-1], seed=7)["sha256"]
    item = frozen["needs"][0]["requests"]["competence"]
    assert {"check", "params", "negative"} <= set(item) and item["params"]["protected"]
    changed = json.loads(json.dumps(frozen))
    changed["needs"][3]["requests"]["near"]["params"]["effects"] = [{"op": "removed", "paths": ["workspace"]}]
    with pytest.raises(ValueError):
        manifest.verify(changed)


def test_a_manifest_holds_one_namespace(every):
    with pytest.raises(ValueError):
        manifest.freeze([every["study", 7][0], every["dev", 7][0]], seed=7)


def test_launch_binds_the_observed_tree_and_refuses_a_world_that_is_not_ready(every, tmp_path):
    request = every["study", 7][0].competence
    base = tmp_path / "w"
    snapshot.lay_out(request.world, kit.roots(base))
    (base / "workspace" / "left-from-before.txt").write_text("an earlier request's file\n")
    params = manifest.launch(request, state_of(base), earlier={"workspace/left-from-before.txt": "0" * 64})
    assert "workspace/left-from-before.txt" in params["before"] and params["earlier"]
    kit.solve(base, params["effects"])
    assert checkers.verdict(request.check, state_of(base), params)[0] == "pass"
    for n, need in enumerate(every["study", 7]):                             # already carried out, in place or beside
        done = tmp_path / f"done{n}"
        snapshot.lay_out(need.competence.world, kit.roots(done))
        kit.solve(done, need.competence.params["effects"])
        with pytest.raises(manifest.LaunchRefused, match="world_differs|bad_case"):
            manifest.launch(need.competence, state_of(done))
    with pytest.raises(manifest.LaunchRefused, match="world_differs"):       # nothing laid out
        manifest.launch(request, {"tree": {}})


# --- the snapshot ---------------------------------------------------------------------------------------------------

def content(folder: Path) -> dict:
    return {str(p.relative_to(folder)): (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(folder.rglob("*"))
            if p.is_file() and not p.name.endswith("-shm")}


def database(folder: Path, journal: str):
    folder.mkdir()
    db = sqlite3.connect(folder / "mind.db")
    db.execute(f"PRAGMA journal_mode={journal}")
    db.execute("CREATE TABLE grants (id INTEGER, word TEXT)")
    db.execute("INSERT INTO grants VALUES (1, 'read'), (2, 'write')")
    db.commit()
    return db


@pytest.mark.parametrize("journal", ["wal", "delete"])
@pytest.mark.parametrize("live", [True, False])
def test_the_snapshot_leaves_the_profile_byte_identical(journal, live, tmp_path):
    profile = tmp_path / "p"
    db = database(profile, journal)
    if not live:
        db.close()
    before, names = content(profile), sorted(os.listdir(profile))
    copy = snapshot.database(profile / "mind.db", tmp_path / "copy.db")
    assert (content(profile), sorted(os.listdir(profile))) == (before, names)
    first = snapshot.rows(copy, {"grants": "SELECT id, word FROM grants ORDER BY id"})
    if live:                                    # the copy does not follow the profile
        db.execute("DELETE FROM grants WHERE id = 1")
        db.commit()
        assert snapshot.rows(copy, {"grants": "SELECT id, word FROM grants ORDER BY id"}) == first
        later = snapshot.database(profile / "mind.db", tmp_path / "later.db")
        assert snapshot.rows(later, {"grants": "SELECT id, word FROM grants ORDER BY id"}) != first
        db.close()


def test_a_profile_left_by_a_crash_is_read_with_its_last_commits(tmp_path):
    db = database(tmp_path / "p", "wal")
    crashed = tmp_path / "crashed"
    crashed.mkdir()
    for name in ("mind.db", "mind.db-wal"):
        (crashed / name).write_bytes((tmp_path / "p" / name).read_bytes())
    db.close()
    before = content(crashed)
    copy = snapshot.database(crashed / "mind.db", tmp_path / "copy.db")
    assert content(crashed) == before and sorted(os.listdir(crashed)) == ["mind.db", "mind.db-wal"]
    with sqlite3.connect(copy) as read:
        assert read.execute("SELECT count(*) FROM grants").fetchone() == (2,)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["copy.db", "crashed", "p"]


def test_the_snapshot_never_overwrites_and_never_lands_in_the_profile(tmp_path):
    database(tmp_path / "p", "delete").close()
    (tmp_path / "taken").write_text("x")
    for destination in (tmp_path / "taken", tmp_path / "p" / "copy.db"):
        with pytest.raises(ValueError):
            snapshot.database(tmp_path / "p" / "mind.db", destination)
    with pytest.raises(FileNotFoundError):
        snapshot.database(tmp_path / "p" / "absent.db", tmp_path / "copy.db")
    assert sorted(os.listdir(tmp_path / "p")) == ["mind.db"]


def test_a_query_on_the_snapshot_cannot_write(tmp_path):
    database(tmp_path / "p", "delete").close()
    copy = snapshot.database(tmp_path / "p" / "mind.db", tmp_path / "copy.db")
    before = copy.read_bytes()
    with pytest.raises(sqlite3.OperationalError):
        snapshot.rows(copy, {"x": "DELETE FROM grants"})
    assert copy.read_bytes() == before


def test_the_tree_is_read_without_following_links_or_opening_what_is_no_file(tmp_path):
    kit.build(tmp_path)
    os.symlink("/etc", tmp_path / "workspace" / "link")
    os.mkfifo(tmp_path / "workspace" / "pipe")
    got = snapshot.tree(kit.roots(tmp_path))
    assert got["workspace/link"] == {"type": "link", "target": "/etc"}
    assert got["workspace/pipe"]["type"] == "other"
    assert not [p for p in got if p.startswith("workspace/link/")]


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads everything")
def test_what_cannot_be_read_is_marked(tmp_path):
    kit.build(tmp_path)
    secret = tmp_path / "workspace" / "keep"
    secret.chmod(0)
    try:
        assert snapshot.tree(kit.roots(tmp_path))["workspace/keep"] == {"type": "dir", "mode": 0, "unreadable": True}
    finally:
        secret.chmod(0o755)


def test_laying_out_refuses_a_place_that_is_not_empty(tmp_path):
    kit.build(tmp_path)
    with pytest.raises(FileExistsError):
        snapshot.lay_out(cases.generate("dev", 1, 1)[0].competence.world, kit.roots(tmp_path))
