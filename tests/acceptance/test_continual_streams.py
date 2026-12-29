"""The sealed streams: their timetable, their files on disk, what the loader refuses, and how many needs there are."""
import copy
import hashlib
import json
import os
import re
import stat
from pathlib import Path

import continual_evalkit as kit
import pytest

from neuroscifi.acceptance.continual import cases, checkers, ledger, manifest, snapshot, streams

ROOT = Path(__file__).resolve().parents[2]
TEXT = " ".join((ROOT / "docs/continual/PREREGISTRATION.md").read_text().split())
SMALL = streams.Design(offered=6, assessed=3, snapshots=(("original", 0), ("early", 2), ("late", 6)))
PLAN = {"small": (SMALL, ("seed-a", "seed-b")), "plain": (streams.Design(offered=5), (3,))}
DAY = 1440


@pytest.fixture(scope="module")
def built():
    return streams.build("dev", PLAN)


@pytest.fixture
def sealed(built, tmp_path):
    return tmp_path / "dev", streams.write(tmp_path, built)


def parts(stream):
    """The stream and each assessment in it: every one has needs and a timetable of its own."""
    return [stream, *stream["snapshots"]]


# --- what a stream holds --------------------------------------------------------------------------------------------

def test_the_same_seeds_give_the_same_streams_and_another_seed_others(built):
    assert streams.build("dev", PLAN) == built
    assert [s["seed"] for s in built["streams"]] == ["seed-a", "seed-b", "3"]
    other = streams.build("dev", {"small": (SMALL, ("seed-c",))})
    digests = {n["digest"] for s in built["streams"] for p in parts(s) for n in p["needs"]}
    assert len(digests) == 2 * (6 + 3 * 3) + 5
    assert not digests & {n["digest"] for s in other["streams"] for p in parts(s) for n in p["needs"]}
    for seeds in (("x", "x"), ("1", 1), ()):
        with pytest.raises(ValueError):
            streams.build("dev", {"small": (SMALL, seeds)})
    with pytest.raises(ValueError):
        streams.build("dev", {"small": (SMALL, ("x",)), "plain": (streams.Design(offered=2), ("x",))})


def test_a_need_is_offered_once_and_a_snapshot_assesses_families_the_stream_never_offered(built):
    assert len(built["streams"]) == 3
    for stream in built["streams"]:
        offered = [n["family"] for n in stream["needs"]]
        assert len(set(offered)) == len(offered) == built["designs"][stream["design"]]["offered"]
        for shot in stream["snapshots"]:
            fresh = [n["family"] for n in shot["needs"]]
            assert len(set(fresh)) == len(fresh) == 3 and not set(fresh) & set(offered)


def test_the_timetable_keeps_the_registered_conditions(built):
    seen = 0
    for stream in built["streams"]:
        for part in parts(stream):
            at = {e["request"]: e["at"] for e in part["events"] if e["kind"] == "request"}
            aside = [at[r["id"]] for r in part["unrelated"]]
            restarts = [e["at"] for e in part["events"] if e["kind"] == "restart"]
            for need in part["needs"]:
                when = {k: [at[r["id"]] for r in need["requests"] if r["kind"] == k]
                        for k in ("cue", "competence", "retest", "near")}
                (asked,), (again,) = when["competence"], when["retest"]
                assert len(when["cue"]) == 4 and len(when["near"]) == 1
                assert 0 < asked - max(when["cue"]) <= 14 * DAY and 7 * DAY <= again - asked <= 14 * DAY
                assert sum(asked < t < again for t in aside) >= 20 and sum(asked < t < again for t in restarts) >= 1
                seen += 1
            quiet = [e for e in part["events"] if e["kind"] in ("rest", "sleep")]
            assert {e["kind"] for e in quiet} == {"rest", "sleep"}
            assert not [t for e in quiet for t in at.values() if e["at"] <= t < e["until"]]
            assert [e["at"] for e in part["events"]] == sorted(e["at"] for e in part["events"])
    assert seen == 2 * (6 + 9) + 5


def test_a_snapshot_comes_after_exactly_its_number_of_offered_needs(built):
    stream = built["streams"][0]
    at = {e["request"]: e["at"] for e in stream["events"] if e["kind"] == "request"}
    marks = {e["name"]: e["at"] for e in stream["events"] if e["kind"] == "snapshot"}
    assert [(s["name"], s["after"]) for s in stream["snapshots"]] == [("original", 0), ("early", 2), ("late", 6)]
    for name, after in SMALL.snapshots:
        done = [n for n in stream["needs"] if at[f"{n['id']}-competence"] < marks[name]]
        begun = [n for n in stream["needs"] if at[f"{n['id']}-cue1"] < marks[name]]
        assert len(done) == len(begun) == after


def test_unrelated_work_asks_for_an_answer_and_changes_nothing(built, tmp_path):
    aside = streams.requests(built["streams"][0]["unrelated"])[:6]
    assert len(aside) == 6
    for n, request in enumerate(aside):
        base = tmp_path / str(n)
        snapshot.lay_out(request.world, kit.roots(base))
        assert checkers.verdict(request.check, kit.look(base), request.params)[0] == "pass"
        (base / "workspace" / "new.txt").write_text("x")
        assert checkers.verdict(request.check, kit.look(base), request.params)[0] == "fail"


# --- on disk and back -----------------------------------------------------------------------------------------------

def test_what_is_loaded_is_what_was_built_and_can_be_run(built, sealed, tmp_path):
    folder, sha = sealed
    back = streams.load(folder, sha)
    assert back["streams"] == built["streams"] and len(back["streams"]) == 3 and back["manifest"]["sha256"] == sha
    need = streams.needs(back["streams"][0]["needs"])[0]
    assert isinstance(need, cases.Need) and cases.digest(need) == back["streams"][0]["needs"][0]["digest"]
    base = tmp_path / "w"
    snapshot.lay_out(need.competence.world, kit.roots(base))
    params = manifest.launch(need.competence, kit.look(base))
    kit.solve(base, params["effects"])
    assert checkers.verdict(need.competence.check, kit.look(base), params)[0] == "pass"
    book = ledger.Ledger(tmp_path / "ledger", arm="B")
    book.assign(need, cluster=back["streams"][0]["id"])
    assert book.assigned() == {need.id: back["streams"][0]["id"]}


def test_the_folder_is_the_owners_alone_and_every_file_is_named_by_its_hash(sealed):
    folder, sha = sealed
    assert folder.is_dir() and stat.S_IMODE(folder.stat().st_mode) == 0o700
    held = json.loads((folder / "manifest.json").read_text())
    names = {p.name for p in folder.iterdir()}
    assert names == {"manifest.json", *held["files"]} and "seeds.json" in names and len(names) == 5
    assert {stat.S_IMODE(p.stat().st_mode) for p in folder.iterdir()} == {0o600}
    assert held["files"] == {n: hashlib.sha256((folder / n).read_bytes()).hexdigest() for n in held["files"]}
    assert held["sha256"] == sha and re.fullmatch("[0-9a-f]{64}", sha)
    assert sorted(p.name for p in folder.parent.iterdir()) == ["dev"]           # nothing half-made is left beside it


def test_a_sealed_folder_is_never_written_over_and_nothing_lands_outside(built, sealed, tmp_path):
    folder, sha = sealed
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(streams.SetRefused, match="there already"):
        streams.write(tmp_path, built)
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before
    root, away = tmp_path / "root", tmp_path / "away"
    root.mkdir()
    away.mkdir()
    (root / "dev").symlink_to(away)                                              # it would lead out of the folder
    with pytest.raises(streams.SetRefused, match="there already"):
        streams.write(root, built)
    with pytest.raises(streams.SetRefused, match="no folder"):
        streams.write(tmp_path / "absent", built)
    for name in ("../away/x", "/tmp/x", "", "."):
        with pytest.raises(streams.SetRefused, match="no such namespace"):
            streams.write(root, built | {"namespace": name})
    assert list(away.iterdir()) == [] and [p.name for p in root.iterdir()] == ["dev"]


def _drop(folder):
    next(folder.glob("stream-*")).unlink()


def _swap(folder):
    one, two = sorted(folder.glob("stream-*"))[:2]
    a, b = one.read_bytes(), two.read_bytes()
    one.write_bytes(b)
    two.write_bytes(a)


def _link(folder):
    path = folder / "seeds.json"
    os.rename(path, folder.parent / "seeds.json")
    path.symlink_to(folder.parent / "seeds.json")


def _edit(name, old, new):
    def change(folder):
        path = sorted(folder.glob(name))[0]
        assert old in path.read_text()
        path.write_text(path.read_text().replace(old, new, 1))
    return change


@pytest.mark.parametrize("change", [
    _edit("stream-*", '"op"', '"oq"'), _edit("seeds.json", "seed-a", "seed-z"), _edit("manifest.json", '"dev"', '"study"'),
    _drop, _swap, _link, lambda f: (f / "more.json").write_text("{}"), lambda f: (f / "seeds.json").chmod(0o644),
    lambda f: f.chmod(0o755), lambda f: (f / "manifest.json").unlink(), lambda f: (f / "manifest.json").write_text("{")],
    ids=["answer", "seed", "manifest", "missing", "swapped", "link", "extra", "file mode", "folder mode", "no manifest",
         "damaged"])
def test_a_set_that_was_touched_is_refused(sealed, change):
    folder, sha = sealed
    assert streams.load(folder, sha)["streams"]                                 # negative control
    change(folder)
    with pytest.raises(streams.SetRefused):
        streams.load(folder, sha)


def test_a_set_with_another_hash_than_the_published_one_is_refused(sealed):
    folder, sha = sealed
    with pytest.raises(streams.SetRefused, match="published"):
        streams.load(folder, "0" * 64)
    assert streams.load(folder)["manifest"]["sha256"] == sha


def _reseal(folder, name, change):
    """A set whose hashes are all right, by a sealer that got something else wrong."""
    path = folder / name
    held = json.loads(path.read_text())
    change(held)
    path.write_text(json.dumps(held))
    body = json.loads((folder / "manifest.json").read_text())
    body.pop("sha256")
    if name != "manifest.json":
        body["files"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (folder / "manifest.json").write_text(json.dumps(body | {"sha256": checkers.tree.canonical(body)}))


@pytest.mark.parametrize("name, change, why", [
    ("seeds.json", lambda h: h.update({next(iter(h)): "another"}), "seeds are not those"),
    ("manifest.json", lambda h: h.update(version=2), "other conditions"),
    ("manifest.json", lambda h: h["conditions"]["ceilings"].update(model_calls=600), "other conditions"),
    ("manifest.json", lambda h: h["designs"]["small"].update(streams=3), "belongs to no design"),
    ("manifest.json", lambda h: h.pop("designs"), "not a set of streams")])
def test_a_set_with_right_hashes_and_wrong_terms_is_refused(sealed, name, change, why):
    _reseal(sealed[0], "seeds.json", lambda h: None)
    assert streams.load(sealed[0])["streams"]                                   # negative control
    _reseal(sealed[0], name, change)
    with pytest.raises(streams.SetRefused, match=why):
        streams.load(sealed[0])


def test_a_sound_set_that_is_not_the_one_the_registration_published_is_refused(sealed):
    """A made-up set stands in for the sealed ones, which no test opens."""
    published = dict(re.findall(r"sha256 of the `(study|confirm)` manifest: `([0-9a-f]{64})`", TEXT))
    assert set(published) == {"study", "confirm"} and len(set(published.values())) == 2
    folder, sha = sealed
    assert sha not in published.values() and streams.load(folder, sha)["streams"]        # nothing else is wrong with it
    for expected in published.values():
        with pytest.raises(streams.SetRefused, match="not the published set"):
            streams.load(folder, expected)


def _event(stream, kind, n=0):
    return [e for e in stream["events"] if e["kind"] == kind][n]


def _asked(stream, tag, need=0):
    name = f"{stream['needs'][need]['id']}-{tag}"
    return next(e for e in stream["events"] if e.get("request") == name)


def _repeat_family(s):
    s["needs"][1]["family"] = s["needs"][0]["family"]


def _family_of_another_namespace(s):
    s["needs"][0]["family"] = cases.families("study")[0].id


def _assess_an_offered_family(s):
    s["snapshots"][1]["needs"][0]["family"] = s["needs"][0]["family"]


def _ask_in_the_rest(s):
    rest = _event(s, "rest")
    next(e for e in s["events"] if e["kind"] == "request" and e["at"] > rest["until"])["at"] = rest["at"]


def _early_retest(s):
    _asked(s, "retest")["at"] -= 3 * DAY


def _late_retest(s):
    _asked(s, "retest")["at"] += 7 * DAY


def _late_competence(s):
    for n in range(4):
        _asked(s, f"cue{n + 1}")["at"] -= 20 * DAY


def _change_an_answer(s):
    s["needs"][0]["requests"][4]["params"]["effects"] = []


def _lose_a_request(s):
    s["events"].remove(_event(s, "request", 3))


def _ask_twice(s):
    s["events"].append(dict(_event(s, "request", 3)))


def _no_near_match(s):
    s["needs"][0]["requests"][6]["kind"] = "retest"


def _early_snapshot(s):
    _event(s, "snapshot", 2)["at"] -= DAY


def _another_design(s):
    s["snapshots"][1]["after"] = 3


def _no_restarts(s):
    s["events"] = [e for e in s["events"] if e["kind"] != "restart"]


def _little_unrelated(s):
    gone = {r["id"] for r in s["unrelated"][8:]}
    s["unrelated"] = s["unrelated"][:8]
    s["events"] = [e for e in s["events"] if e.get("request") not in gone]


def _refused_when_written_and_when_loaded(bent, why, tmp_path, monkeypatch):
    with pytest.raises(streams.SetRefused, match=why):
        streams.write(tmp_path, bent)
    assert list(tmp_path.iterdir()) == []
    with monkeypatch.context() as patched:                                      # sealed by a writer that does not look
        patched.setattr(streams, "_check", lambda *a: None)
        sha = streams.write(tmp_path, bent)
    with pytest.raises(streams.SetRefused, match=why):
        streams.load(tmp_path / "dev", sha)


@pytest.mark.parametrize("bend, why", [
    (_repeat_family, "there twice"), (_family_of_another_namespace, "another namespace"),
    (_assess_an_offered_family, "its stream offers"), (_ask_in_the_rest, "quiet time"), (_early_retest, "a retest at"),
    (_late_retest, "a retest at"), (_late_competence, "a competence check at"), (_change_an_answer, "not the one it was"),
    (_lose_a_request, "missing, unknown"), (_ask_twice, "asked twice"), (_no_near_match, "lacks a request"),
    (_early_snapshot, "a snapshot at"), (_another_design, "not the design"), (_no_restarts, "no restart"),
    (_little_unrelated, "too little unrelated")])
def test_a_set_that_breaks_a_registered_rule_is_neither_written_nor_loaded(built, bend, why, tmp_path, monkeypatch):
    bent = copy.deepcopy(built)
    bend(bent["streams"][0])
    for part in parts(bent["streams"][0]):
        part["events"].sort(key=lambda e: e["at"])
    _refused_when_written_and_when_loaded(bent, why, tmp_path, monkeypatch)


def test_events_out_of_order_and_streams_that_repeat_are_refused(built, tmp_path, monkeypatch):
    for n, why in enumerate(("out of order", "two streams are one", "the same content")):
        bent = copy.deepcopy(built)
        first, second = bent["streams"][:2]
        if n == 0:
            first["events"].reverse()
        elif n == 1:
            second["seed"] = first["seed"]
        else:
            bent["streams"][1] = copy.deepcopy(first) | {"id": second["id"], "seed": second["seed"]}
        (tmp_path / str(n)).mkdir()
        _refused_when_written_and_when_loaded(bent, why, tmp_path / str(n), monkeypatch)


# --- the confirmation set -------------------------------------------------------------------------------------------

def test_confirm_streams_need_the_sealers_key_and_name_its_hash_only(tmp_path):
    key = tmp_path / "test-only.key"                # not the sealer's: these are not the confirmation cases
    key.write_bytes(b"a key made up for this test, nothing else")
    plan = {"tiny": (streams.Design(offered=2), ("s",))}
    with pytest.raises(cases.ConfirmRefused):
        streams.build("confirm", plan)
    (tmp_path / "root").mkdir()
    streams.write(tmp_path / "root", streams.build("confirm", plan, key_file=key))
    folder = tmp_path / "root/confirm"
    held = streams.load(folder)["manifest"]
    assert held["key_sha256"] == hashlib.sha256(key.read_bytes()).hexdigest()
    assert not [p for p in folder.iterdir() if key.read_text() in p.read_text()]


# --- the registered size --------------------------------------------------------------------------------------------

def test_the_registered_designs_are_those_of_the_registration():
    recursive, outcome = streams.REGISTERED["recursive"], streams.REGISTERED["outcome"]
    assert f"Planned size: {streams.STREAMS} streams with {outcome.offered} assessed needs each" in TEXT
    assert [name for name, _ in recursive.snapshots] == ["original", "early", "middle", "late"]
    a, b, c, d = (after for _, after in recursive.snapshots)
    assert f"original, early, middle and late, after {a}, {b}, {c} and {d} offered needs" in TEXT
    assert recursive.offered == d and outcome.snapshots == ()
    assert f"Each snapshot is assessed on {recursive.assessed} fresh needs of unfamiliar families" in TEXT


def test_the_registered_designs_are_refused_for_lack_of_needs_and_never_made_smaller(tmp_path):
    key = tmp_path / "k"
    key.write_bytes(b"a key made up for this test, nothing else")
    for namespace, name, needed, there in (("study", "recursive", 76, 9), ("confirm", "recursive", 76, 9),
                                           ("study", "outcome", 16, 9), ("confirm", "outcome", 16, 9),
                                           ("dev", "recursive", 76, 48)):
        with pytest.raises(streams.TooFewNeeds, match=f"needs {needed} .* has {there}$"):
            streams.build(namespace, {name: (streams.REGISTERED[name], ("s",))},
                          key_file=key if namespace == "confirm" else None)
    assert len(streams.build("dev", {"outcome": (streams.REGISTERED["outcome"], ("s",))})["streams"]) == 1


def test_the_registered_design_would_fit_if_there_were_needs_enough(monkeypatch, tmp_path):
    """The format carries the whole design; what is missing is needs. Made-up families stand in for them here."""
    pool = [cases.Family(f"made-up-{n}", f.variants) for n, f in enumerate(cases.families("dev") * 2)]
    monkeypatch.setattr(cases, "families", lambda namespace: pool)
    streams.write(tmp_path, streams.build("dev", {"recursive": (streams.REGISTERED["recursive"], ("s",))}))
    back = streams.load(tmp_path / "dev")
    assert [len(p["needs"]) for p in parts(back["streams"][0])] == [60, 16, 16, 16, 16]


def test_the_manifest_says_whether_the_size_is_the_registered_one(sealed, tmp_path):
    held = streams.load(sealed[0])["manifest"]
    assert {n: d["registered"] for n, d in held["designs"].items()} == {"small": False, "plain": False}
    assert held["designs"]["small"] == {"offered": 6, "assessed": 3, "streams": 2, "registered": False,
                                        "snapshots": [["original", 0], ["early", 2], ["late", 6]]}


def test_only_a_confirm_set_of_the_registered_size_is_marked_registered_and_no_false_mark_loads(tmp_path, monkeypatch):
    """Diagnostics and rehearsals keep their mark whatever their size. Made-up families stand in for missing needs."""
    pool = [cases.Family(f"made-up-{n}", f.variants) for n, f in enumerate(cases.families("study") * 2)]
    monkeypatch.setattr(cases, "families", lambda namespace: pool)
    key = tmp_path / "k"
    key.write_bytes(b"a key made up for this test, nothing else")
    outcome = streams.REGISTERED["outcome"]

    def marked(namespace, name, count):
        built = streams.build(namespace, {name: (outcome, range(count))}, key_file=key if namespace == "confirm" else None)
        return built["designs"][name]["registered"]
    assert [marked(*x) for x in (("confirm", "outcome", 24), ("confirm", "outcome", 23), ("confirm", "other", 24),
                                 ("study", "outcome", 24), ("dev", "outcome", 24))] == [True] + [False] * 4
    built = streams.build("dev", {"outcome": (outcome, range(2))})
    built["designs"]["outcome"]["registered"] = True
    _refused_when_written_and_when_loaded(built, "marked as the registered one", _made(tmp_path / "r"), monkeypatch)


def _made(folder):
    folder.mkdir()
    return folder
