"""acceptance/mcs/thresholds.py: the thresholds file of part 2 (EVALUATION_PLAN 10.1). Its format and every check:
read from the freeze through git; the keys; FIXED; the generator's sizes; the cap and n; n computed again from the
recorded spreads for a first look, a second look after an inconclusive or a void first look, and a replication; the
evidence hashes; the leak audit's count; the second look's file against the first's; the margins (check 8).

The expected n come from the table of PREREGISTRATION 8 (`stats.instances_needed` before rounding): at sigma 0.033,
0.024, 0.020, 0.025 and 0.020 against C1, C3, P2, W and P1 a first look needs 85, 101, 71, 109 and 71, rounded up to
90, 110, 80, 110, 80, so n_M = 110; a second look (0.0025) needs 109, 129, 91, 140, 91, so n_M = 140. n_S at
sigma_sparse 0.010: 2 x 0.002 / (1.2 x 0.010) = 1/3 of a spread, as W's 0.010 / (1.2 x 0.025): 109, so 110."""
import copy
import hashlib
import json
import os
import subprocess

import pytest

from neuroscifi.acceptance.mcs import seal, thresholds
from neuroscifi.acceptance.mcs.thresholds import FIXED

SIGMA = {"C1": 0.033, "C3": 0.024, "P2": 0.020, "W": 0.025, "P1": 0.020}


def entry(sigma=SIGMA, sigma_sparse=0.010, n_m=110, n_s=110, alarms=0):
    return ({"B-mixed": n_m, "B-sparse": n_s}, {"sigma": dict(sigma), "sigma_sparse": sigma_sparse},
            {"alarms": alarms, "untestable": 0, "repeated": False, "z": 4, "recount_alarms": None,
             "recount_untestable": None})


def audit_file(totals) -> bytes:
    """The leak audit's count as the harness lane writes it (Correction 40); the check reads its totals."""
    return json.dumps({"totals": totals, "sets": [], "z": totals.get("z")}).encode()


def counted(data) -> dict:
    """The leak-audit count files of every look of `data`, named in its evidence with their hashes."""
    if not isinstance(data, dict) or not isinstance(data.get("leak_audit"), dict) or not isinstance(
            data.get("evidence"), dict):
        return {}
    files = {thresholds.LEAK_AUDIT_FILE.format(k): audit_file(v) for k, v in data["leak_audit"].items()
             if isinstance(v, dict)}
    data["evidence"].update({p: hashlib.sha256(b).hexdigest() for p, b in files.items()})
    return files


def document(look="M1-L1", **kw):
    n, derivation, audit = entry(**kw)
    data = {"schema": thresholds.SCHEMA, "mechanism": "M1", "fixed": copy.deepcopy(FIXED),
            "sizes": {"B-correct": 120, "B-homogeneous": 20, "small": 10}, "cap": 200,
            "cost": {"cpu_seconds_per_instance": {"B-mixed": 30.0, "B-sparse": 12.0}},
            "chosen": {"variant": "V1", "pseudo_count": 2, "c3": 0.15, "blend": 0.3},
            "caps": {"peak_memory_bytes": 1, "storage_bytes_per_cycle": 1, "cpu_seconds": 1},
            "n": {look: n}, "derivation": {look: derivation}, "leak_audit": {look: audit}, "evidence": {}}
    counted(data)
    return data


class Repo:
    def __init__(self, path):
        self.path = path

    def commit(self, files):
        for rel, data in files.items():
            (self.path / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.path / rel).write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        subprocess.run(["git", "add", "-A"], cwd=self.path, check=True)
        subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "x"], cwd=self.path, check=True)
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.path, check=True, capture_output=True,
                              text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k, v in (("NAME", "Lane"), ("EMAIL", "lane@example.invalid")):
        monkeypatch.setenv(f"GIT_AUTHOR_{k}", v)
        monkeypatch.setenv(f"GIT_COMMITTER_{k}", v)
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)
    return Repo(tmp_path)


def check(repo, data, look="M1-L1", rows=(), mechanism="M1", extra=None, count=True):
    files = counted(data) if count else {}
    commit = repo.commit({**files, thresholds.NAME: data, **(extra or {})})
    return thresholds.check(repo.path, commit, look, mechanism, list(rows))


def line(**fields):
    fields["digest"] = seal.line_digest(fields)
    return fields


# ---- the formula ---------------------------------------------------------------------------------------------------

def test_n_by_the_formula_matches_the_preregistrations_table():
    assert thresholds.n_needed(SIGMA, 0.01) == 110
    assert thresholds.n_needed(SIGMA, 0.0025) == 140
    assert thresholds.n_sparse_needed(0.010, 0.01) == 110
    assert thresholds.n_needed({c: 0.001 for c in SIGMA}, 0.01) == 40          # at least 40
    assert thresholds.generator_sizes() == {"B-correct": 120, "B-homogeneous": 20, "small": 10}


def test_a_first_looks_file_passes_and_gives_n_sizes_and_level(repo):
    out = check(repo, document())
    assert (out["role"], out["key"], out["alpha"], out["earlier"]) == ("first", "M1-L1", 0.01, None)
    assert out["n"] == {"B-mixed": 110, "B-sparse": 110} and out["sizes"]["B-correct"] == 120
    assert out["sizes"]["B-mixed"] == 110 and out["data"]["chosen"]["variant"] == "V1"
    assert out["sha256"] == hashlib.sha256(json.dumps(document()).encode()).hexdigest()


def test_n_sparse_is_cut_at_the_cap(repo):
    # sigma_sparse 0.02: 0.004 / 0.024 = 1/6 of a spread needs about 430 instances; the cap is 200
    assert thresholds.n_sparse_needed(0.02, 0.01) > 200
    assert check(repo, document(sigma_sparse=0.02, n_s=200))["n"]["B-sparse"] == 200


def bent(change):
    data = document()
    change(data)
    return data


@pytest.mark.parametrize("change, words", [
    (lambda d: d.pop("caps"), "lacks caps"),
    (lambda d: d.update(note="x"), "unknown note"),
    (lambda d: d["cost"].update(gpu=1), "cost has unknown gpu"),
    (lambda d: d["chosen"].pop("blend"), "chosen lacks blend"),
    (lambda d: d["derivation"]["M1-L1"]["sigma"].pop("P1"), "sigma lacks P1"),
    (lambda d: d["leak_audit"]["M1-L1"].update(rate=0.0), "unknown rate"),
    (lambda d: d.update(schema="neuroscifi/mcs/thresholds/v0"), "the schema"),
    (lambda d: d.update(mechanism="M2"), "the mechanism"),
    (lambda d: d["fixed"].update(delta=0.004), "fixed is not PREREGISTRATION 7 \\(delta\\)"),
    (lambda d: d["fixed"]["margins"].update(FM=0.06), "fixed is not PREREGISTRATION 7 \\(margins\\)"),
    (lambda d: d["fixed"].pop("redraw_limit"), "redraw_limit"),
    (lambda d: d["sizes"].update({"B-correct": 40}), "not the generator's"),
    (lambda d: d.update(cap=45), "the cap 45"),
    (lambda d: d.update(cap=410), "the cap 410"),
    (lambda d: (d.update(cap=100), d["n"]["M1-L1"].update({"B-mixed": 100, "B-sparse": 100})),
     "above the cap 100: no look may be opened"),
    (lambda d: d["n"]["M1-L1"].update({"B-mixed": 115}), "not a multiple of 10"),
    (lambda d: d["n"]["M1-L1"].update({"B-mixed": 120}), "not the formula's"),
    (lambda d: d["n"]["M1-L1"].update({"B-sparse": 100}), "not the formula's"),
    (lambda d: d["n"]["M1-L1"].update({"B-mixed": 210}), "to the cap 200"),
    (lambda d: d["derivation"]["M1-L1"]["sigma"].update(C1=0.0), "not a positive number"),
    (lambda d: d["leak_audit"]["M1-L1"].update(alarms=2), "does not allow a look"),
    (lambda d: d["leak_audit"]["M1-L1"].pop("recount_alarms"), "lacks recount_alarms"),
    (lambda d: d["leak_audit"]["M1-L1"].update(first_label=0), "unknown first_label"),
    (lambda d: d["n"].update({"M1-L2": {"B-mixed": 110, "B-sparse": 110}}), "do not name the same looks"),
    (lambda d: d["evidence"].update({"docs/quality/evidence/x.json": "0" * 64}), "not in the freeze"),
    (lambda d: d.update(evidence=[]), "evidence maps paths"),
    (lambda d: d["evidence"].update({"docs/elsewhere/x.json": "0" * 64}), "evidence maps paths under"),
    (lambda d: d["evidence"].update({"docs/quality/evidence/../x.json": "0" * 64}), "evidence maps paths under"),
    (lambda d: d["fixed"].update(audit_alarms_allowed=True), "fixed is not PREREGISTRATION 7 \\(audit_alarms_allowed"),
    (lambda d: d["chosen"].update(variant="V7"), "chosen.variant 'V7'"),
    (lambda d: d["chosen"].update(pseudo_count=3), "chosen.pseudo_count 3"),
    (lambda d: d["chosen"].update(pseudo_count=True), "chosen.pseudo_count True"),
    (lambda d: d["chosen"].update(c3=0.12), "chosen.c3 0.12 is not a grid value"),
    (lambda d: d["chosen"].update(variant={"anything": [1, 2]}), "chosen.variant \\{'anything'"),   # never a crash
    (lambda d: d["chosen"].update(c3=[0.15]), "chosen.c3 \\[0.15\\] is not a grid value"),
    (lambda d: d["chosen"].update(pseudo_count=[2]), "chosen.pseudo_count \\[2\\]"),
    (lambda d: d["cost"].update(cpu_seconds_per_instance=[30.0]), "cost.cpu_seconds_per_instance lacks B-mixed"),
    (lambda d: d["chosen"].update(blend=1.0), "chosen.blend 1.0 is not in"),
    (lambda d: d["cost"]["cpu_seconds_per_instance"].update({"B-mixed": "fast"}), "cost.cpu_seconds_per_instance"),
    (lambda d: d["caps"].update(cpu_seconds=-1), "caps.cpu_seconds is not a positive number"),
    (lambda d: d["derivation"]["M1-L1"]["sigma"].update(C1=1e300), "n cannot be computed"),
    (lambda d: d["derivation"]["M1-L1"]["sigma"].update(C1=10 ** 400), "n cannot be computed|not a positive number"),
])
def test_a_file_that_is_not_as_10_1_requires_is_refused(repo, change, words):
    with pytest.raises(seal.Refused, match=words):
        check(repo, bent(change))


def test_the_leak_audit_entry_is_the_totals_of_its_count_file(repo):
    """Correction 40: mcs_leak_audit_<look>.json is named in evidence, and the entry is its totals."""
    data = document()
    files = counted(data)
    name = thresholds.LEAK_AUDIT_FILE.format("M1-L1")
    commit = repo.commit({**files, thresholds.NAME: data})
    assert thresholds.check(repo.path, commit, "M1-L1", "M1", [])["audit_z"] == 4
    other = la(1, 0, False, 4)                       # a count file that says one alarm, an entry that says none
    data["evidence"][name] = hashlib.sha256(audit_file(other)).hexdigest()
    commit = repo.commit({name: audit_file(other), thresholds.NAME: data})
    with pytest.raises(seal.Refused, match="is not the totals of"):
        thresholds.check(repo.path, commit, "M1-L1", "M1", [])
    del data["evidence"][name]
    commit = repo.commit({thresholds.NAME: data})
    with pytest.raises(seal.Refused, match="evidence does not name docs/quality/evidence/mcs_leak_audit_M1-L1.json"):
        thresholds.check(repo.path, commit, "M1-L1", "M1", [])


def test_a_key_twice_or_a_nan_in_the_file_is_refused(repo):
    text = json.dumps(document())
    for raw, words in ((text[:-1] + ', "cap": 200}', "appears twice"), (text.replace('"cap": 200', '"cap": NaN'),
                                                                          "NaN is not JSON")):
        commit = repo.commit({thresholds.NAME: raw.encode()})
        with pytest.raises(seal.Refused, match=words):
            thresholds.check(repo.path, commit, "M1-L1", "M1", [])


def test_the_file_is_read_from_the_freeze_and_must_be_one_json_object(repo):
    commit = repo.commit({"README": b"no file"})
    with pytest.raises(seal.Refused, match="is not in the freeze commit"):
        thresholds.check(repo.path, commit, "M1-L1", "M1", [])
    for raw, words in ((b"{not json", "is not JSON"), (b"[1, 2]", "not one JSON object")):
        with pytest.raises(seal.Refused, match=words):
            check(repo, raw)
    with pytest.raises(seal.Refused, match="the look's 'M2'"):
        check(repo, document(), mechanism="M2")
    with pytest.raises(seal.Refused, match="no entry for M1-L2"):
        check(repo, document(), look="M1-L2")
    # an evidence file is checked by its hash at the freeze
    data = bent(lambda d: d["evidence"].update({"docs/quality/evidence/pilot.json": hashlib.sha256(b"{}").hexdigest()}))
    assert check(repo, data, extra={"docs/quality/evidence/pilot.json": b"{}"})["n"]["B-mixed"] == 110
    with pytest.raises(seal.Refused, match="not the one hashed"):
        check(repo, data, extra={"docs/quality/evidence/pilot.json": b"{ }"})


# ---- a second look and a replication ---------------------------------------------------------------------------------

OUTPUT = "docs/quality/evidence/mcs_M1-L1_output.json"
SPREADS = {"C1": 0.030, "C3": 0.022, "P2": 0.021, "W": 0.024, "P1": 0.019}


def first_look(repo, verdict, *, spreads=SPREADS):
    """M1-L1's freeze, open line and result line (with its output file's hash)."""
    data = document()
    freeze = repo.commit({**counted(data), thresholds.NAME: data})
    output = json.dumps({"spreads": spreads}).encode()
    opened = line(event="open", look="M1-L1", mechanism="M1", freeze_commit=freeze)
    rows = [opened]
    if verdict is not None:
        rows.append(line(event="result", look="M1-L1", opens=opened["digest"], verdict=verdict,
                         output_sha256=hashlib.sha256(output).hexdigest(),
                         pins={"thresholds_sha256": hashlib.sha256(json.dumps(data).encode()).hexdigest()}))
    return rows, output


def second(sigma=SPREADS, n_m=None, n_s=110, sigma_sparse=0.010, evidence=True, output=None):
    data = document()
    n_m = n_m if n_m is not None else max(thresholds.n_needed(sigma, 0.0025), 110)
    n, derivation, audit = entry(sigma=sigma, sigma_sparse=sigma_sparse, n_m=n_m, n_s=n_s)
    data["n"]["M1-L2"], data["derivation"]["M1-L2"], data["leak_audit"]["M1-L2"] = n, derivation, audit
    if evidence:
        data["evidence"][OUTPUT] = hashlib.sha256(output).hexdigest()
    return data


def test_a_second_look_after_an_inconclusive_first_takes_the_first_looks_spreads(repo):
    rows, output = first_look(repo, "inconclusive")
    # at 0.0025 with these spreads: C1 0.030 -> 91, C3 0.022 -> 108, P2 0.021 -> 99, W 0.024 -> 129, P1 0.019 -> 90,
    # rounded: 100, 110, 100, 130, 90; so n_M = 130, above the first look's 110
    assert thresholds.n_needed(SPREADS, 0.0025) == 130
    out = check(repo, second(output=output), "M1-L2", rows, extra={OUTPUT: output})
    assert (out["role"], out["key"], out["alpha"]) == ("second", "M1-L2", 0.0025)
    assert out["n"] == {"B-mixed": 130, "B-sparse": 110} and out["earlier"] == rows[1]
    for data, extra, words in (
            (second(sigma=SIGMA, output=output), {OUTPUT: output}, "not the spreads recorded"),
            (second(output=output, evidence=False), {}, "not named in evidence"),
            (second(output=output, n_m=140), {OUTPUT: output}, "not the formula's"),
            (second(output=output, n_s=120), {OUTPUT: output}, "not the formula's"),
            (second(output=output, sigma_sparse=0.011), {OUTPUT: output}, "sigma_sparse is the first look's")):
        with pytest.raises(seal.Refused, match=words):
            check(repo, data, "M1-L2", rows, extra=extra)


@pytest.mark.parametrize("spreads", [None, {}, {**SPREADS, "W": None}])
def test_an_inconclusive_first_look_that_recorded_no_spreads_allows_no_second_look(repo, spreads):
    """Check 5, Correction 41: the spreads are the first look's output's, and nothing replaces them."""
    rows, output = first_look(repo, "inconclusive", spreads=spreads)
    with pytest.raises(seal.Refused, match="nothing replaces them"):
        check(repo, second(output=output), "M1-L2", rows, extra={OUTPUT: output})


def test_a_second_look_after_a_void_first_takes_the_part_2_spreads(repo):
    rows, _ = first_look(repo, "void")
    out = check(repo, second(sigma=SIGMA, evidence=False), "M1-L2", rows)
    assert out["n"] == {"B-mixed": 140, "B-sparse": 110}             # the table's 140, at least the first's 110
    with pytest.raises(seal.Refused, match="after a void first look"):
        check(repo, second(sigma=SPREADS, evidence=False), "M1-L2", rows)


def test_a_second_looks_audit_entry_may_not_say_the_generator_was_corrected(repo):
    """Correction 39: once a first look has been opened the generator is not changed."""
    rows, _ = first_look(repo, "void")
    data = second(sigma=SIGMA, evidence=False)
    data["leak_audit"]["M1-L2"] = la(3, 0, True, 4, 0, 0)
    with pytest.raises(seal.Refused, match="the generator is not changed"):
        check(repo, data, "M1-L2", rows)
    data["leak_audit"]["M1-L2"] = la(3, 0, False, 5, 0, 0)
    assert check(repo, data, "M1-L2", rows)["audit_z"] == 5
    # for a first look the corrected generator's entry is allowed
    first = bent(lambda d: d["leak_audit"]["M1-L1"].update(alarms=3, repeated=True, z=4, recount_alarms=1, recount_untestable=0))
    assert check(repo, first)["audit_z"] == 4


def test_the_files_levels_are_the_statistics_modules(repo):
    """The look levels in FIXED are those stats.py pins (PREREGISTRATION 8: the programme's and the mechanism's levels
    live in stats.py)."""
    from neuroscifi.acceptance.mcs import stats
    assert (FIXED["alpha"]["first"], FIXED["alpha"]["second"]) == stats.look_alphas()


def test_a_second_looks_n_m_is_at_least_the_first_looks(repo):
    # spreads so small that the formula at 0.0025 gives its minimum, 40: n_M is still the first look's 110
    small = {c: 0.001 for c in SIGMA}
    rows, output = first_look(repo, "inconclusive", spreads=small)
    assert thresholds.n_needed(small, 0.0025) == 40
    assert check(repo, second(sigma=small, output=output), "M1-L2", rows, extra={OUTPUT: output})["n"]["B-mixed"] == 110
    with pytest.raises(seal.Refused, match="not the formula's"):
        check(repo, second(sigma=small, n_m=40, output=output), "M1-L2", rows, extra={OUTPUT: output})


@pytest.mark.parametrize("verdict, words", [("supported", "M1-L1 is supported"),
                                            ("unsupported", "M1-L1 is unsupported"),
                                            (None, "without a result \\(abandoned: unsupported\\)")])
def test_no_second_look_after_a_first_that_was_not_inconclusive_or_void(repo, verdict, words):
    rows, _ = first_look(repo, verdict)
    with pytest.raises(seal.Refused, match=words):
        check(repo, second(sigma=SIGMA, evidence=False), "M1-L2", rows)


def test_the_second_looks_file_equals_the_first_looks_outside_its_own_entries(repo):
    rows, _ = first_look(repo, "void")
    data = second(sigma=SIGMA, evidence=False)
    data["chosen"]["blend"] = 0.31
    with pytest.raises(seal.Refused, match="outside its own entries \\(chosen\\)"):
        check(repo, data, "M1-L2", rows)
    third = line(event="open", look="M1-L2", mechanism="M1", freeze_commit="0" * 40)
    with pytest.raises(seal.Refused, match="a third look"):
        check(repo, second(sigma=SIGMA, evidence=False), "M1-L3", rows + [third])


def test_a_replication_reads_the_repeated_looks_entry_and_keeps_its_file(repo):
    rows, _ = first_look(repo, "supported")
    out = check(repo, document(), "M1-L1-R1", rows)
    assert (out["role"], out["key"], out["alpha"], out["n"]) == ("replication", "M1-L1", 0.05,
                                                                 {"B-mixed": 110, "B-sparse": 110})
    assert out["earlier"] == rows[1]
    with pytest.raises(seal.Refused, match="not the file pinned by M1-L1's result line"):
        check(repo, bent(lambda d: d["chosen"].update(blend=0.31)), "M1-L1-R1", rows)
    rows, _ = first_look(repo, "inconclusive")
    with pytest.raises(seal.Refused, match="a replication follows a supported look only"):
        check(repo, document(), "M1-L1-R1", rows)


def test_an_altered_result_line_of_an_earlier_look_is_refused(repo):
    rows, _ = first_look(repo, "void")
    rows[1]["verdict"] = "inconclusive"
    with pytest.raises(seal.Refused, match="altered after it was written"):
        check(repo, second(sigma=SIGMA, evidence=False), "M1-L2", rows)


def la(alarms, untestable, repeated, z, recount=None, recount_untestable=None):
    return {"alarms": alarms, "untestable": untestable, "repeated": repeated, "z": z, "recount_alarms": recount,
            "recount_untestable": recount_untestable}


@pytest.mark.parametrize("entry_, allowed", [
    (la(0, 0, False, 4), True),
    (la(1, 0, False, 4), True),
    (la(0, 1, False, 4), True),                  # the two kinds together at most 1 (Correction 41)
    (la(1, 1, False, 4), False),                 # 2 together: Z is raised and the count taken again
    (la(1, 1, False, 5, 0, 0), True),
    (la(0, 2, False, 4), False),                 # 2 untestable sets: no look, and no raise of Z for them
    (la(0, 2, False, 5, 0, 0), False),
    (la(2, 0, False, 5, 0, 2), False),           # 2 untestable on the recount
    (la(2, 0, False, 5, 1, 1), False),           # the recount's two kinds together above 1
    (la(1, 0, False, 5), False),                 # Z is raised only after 2 or more
    (la(1, 0, False, 4, 0, 0), False),           # no recount below 2
    (la(2, 0, False, 5, 1, 0), True),            # raised Z, the one recount
    (la(3, 0, False, 5, 2, 0), False),           # 2 or more again: no look
    (la(2, 0, False, 4, 0, 0), False),           # Z not raised
    (la(2, 0, False, 5), False),                 # no recount taken
    (la(4, 0, True, 4, 1, 0), True),             # a corrected generator, recounted
    (la(4, 0, True, 5, 0, 0), False),            # a leak is not cured by Z
    (la(0, 0, True, 4), False),
    (la(1, 1, True, 4, 0, 0), False),            # a repeat needs 2 or more leak alarms of its own
    (la(True, 0, False, 4), False),
    (la(0, 0, False, 4.0), False),
])
def test_the_three_leak_audit_entries_that_allow_a_look(entry_, allowed):
    """EVALUATION_PLAN 10.1 check 7 and 10 step 7 (PREREGISTRATION 8, Correction 31)."""
    assert thresholds.audit_allows(entry_) is allowed


def test_the_look_takes_its_audits_z_from_its_entry(repo):
    data = bent(lambda d: d["leak_audit"]["M1-L1"].update(alarms=2, z=5, recount_alarms=1, recount_untestable=0))
    assert check(repo, data)["audit_z"] == 5
    assert check(repo, document())["audit_z"] == 4


# ---- check 8: the margins ------------------------------------------------------------------------------------------

def test_every_condition_takes_its_margin_from_the_file():
    data = document()
    assert thresholds.margin_for(data, "G-C1", "gain") == 0.005
    assert thresholds.margin_for(data, "E1", "zero_tolerance") == 0.0
    assert thresholds.margin_for(data, "HOM-C3", "non_inferiority") == 0.002
    assert thresholds.margin_for(data, "FM", "budget") == 0.05 and thresholds.margin_for(data, "DD", "non_inferiority") == 6
    assert thresholds.margin_for(data, "V4-C1", "control") == 0.0                 # Correction 40, item 1
    assert thresholds.margin_for(data, "V4-headroom", "control") == 0.010
    with pytest.raises(seal.Refused, match="no margin in the thresholds file"):
        thresholds.margin_for(data, "XYZ", "non_inferiority")
