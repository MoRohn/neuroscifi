"""acceptance/mcs/final.py: the look tool. Every refusal (before anything is drawn and with the ledger unchanged); the
order of PREREGISTRATION 10 / EVALUATION_PLAN 9.4 (a fake candidate that records when it is called proves that M1,
A1, A2 and XG never run before the valid line is in the ledger and never after a void one); n and every margin from
the thresholds file; P1 admissible and not; each verdict word; a replication's "supported", "void" and
"not_replicated"; a second look; a tampered ledger; a finished look not repeated; a failed control, a prefix failure,
an evidence-digest mismatch and a foreign module are void, never "unsupported", and nothing is replaced; a comparator
failing once is rerun and listed, twice voids; the 7-day limit at the start and before the result line (an abandon
line with the output's hash); the rehearsal into a scratch ledger.

Each test builds a temporary git repository holding the measurement package as it is in this checkout (so the code
running is the freeze's), a thresholds file in the format of EVALUATION_PLAN 10.1, a bare repository for GitHub, a
recorded activity record and a recorded beacon; tests/conftest.py fails any test that reaches the network. The arms
are a fake harness. The thresholds file gives n_M = n_S = 40, and most tests patch draws.look_sizes so that (40, 40)
is a smaller set (SMALL) that still passes the real leak audit; one runs at the registered sizes.
tests/acceptance/test_mcs_seal.py imports the site from here."""
from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timezone
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
import pytest
import test_mcs_thresholds
from test_mcs_stats import DRIVER, PACKAGE, REGISTERED, imports_of, product

from neuroscifi.acceptance.mcs import confirmation, final, pinned, rule, seal, stats, thresholds
from neuroscifi.acceptance.mcs.worlds import draws, leak_audit

GH = "https://github.com/lane/look.git"
def prereg(repairs=(), differences=()) -> str:
    """The stand-in preregistration: its look names and the two blocks of Correction 42 (empty unless given)."""
    return ("conditions and margins\n\n### Look names\n\n```text\nM1-L1\nM1-L2\nM1-L1-R1\nM1-L2-R1\n```\n\n"
            "### Second-look repairs\n\n```\n" + "".join(f"{p}\n" for p in repairs) + "```\n\n"
            "### Second-look repair differences\n\n```\n" + "".join(f"{f}\n" for f in differences) + "```\n")


PREREG = prereg()
NOW = datetime(2026, 11, 30, 12, 0, 7, tzinfo=timezone.utc).timestamp()
SMALL = {"B-mixed": 40, "B-sparse": 40, **{f: 2 for f in draws.FAMILIES[2:]}}
SIGMA = {c: 0.001 for c in thresholds.COMPARATORS}          # tiny spreads: the formula gives its minimum, 40
RULE_FILE = final.SOURCE / final.RULE_NAME
RULE_SHA = hashlib.sha256(RULE_FILE.read_bytes()).hexdigest()


def beacon(r, signature=b"look"):
    sig = hashlib.sha256(signature + str(r).encode()).hexdigest() * 3
    return {"round": r, "randomness": hashlib.sha256(bytes.fromhex(sig)).hexdigest(), "signature": sig,
            "previous_signature": hashlib.sha256(b"previous" + str(r).encode()).hexdigest()}


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


# ---- the draws: a pure function of (domain, family, index, horizon), kept for the last three domains -----------------

_KEPT: dict = {}
DRAWN: list = []
REAL_DRAW = draws.draw


@pytest.fixture(autouse=True, scope="module")
def forget_kept_draws():
    yield
    _KEPT.clear()


@pytest.fixture(autouse=True)
def kept_draws(monkeypatch):
    def draw(domain, family, index, *, horizon=draws.MAX_HORIZON, ranges=None):
        DRAWN.append((domain.kind, family, index, horizon))
        where = (domain.tag, domain.key("test"))
        if where not in _KEPT:
            if len(_KEPT) >= 3:
                _KEPT.pop(next(iter(_KEPT)))
            _KEPT[where] = {}
        kept = _KEPT[where]
        if (family, index, horizon) not in kept:
            kept[(family, index, horizon)] = REAL_DRAW(domain, family, index, horizon=horizon)
        return kept[(family, index, horizon)]
    monkeypatch.setattr(draws, "draw", draw)
    DRAWN.clear()


@pytest.fixture(autouse=True)
def small(monkeypatch):
    real = draws.look_sizes

    def sizes(n_mixed, n_sparse):         # every look's n is drawn as SMALL; the generator's own sizes stay real
        real(n_mixed, n_sparse)
        return real(n_mixed, n_sparse) if n_mixed == n_sparse == draws.LOOK_CEILING else dict(SMALL)
    monkeypatch.setattr(draws, "look_sizes", sizes)
    return real


# ---- the thresholds file ---------------------------------------------------------------------------------------------

def entry(sigma=SIGMA, n_m=40, n_s=40):     # the thresholds file's entries of one look
    return {"B-mixed": n_m, "B-sparse": n_s}, {"sigma": dict(sigma), "sigma_sparse": 0.001}, {
        "alarms": 0, "untestable": 0, "repeated": False, "z": 4, "recount_alarms": None, "recount_untestable": None}


# The generator package as the site's freeze holds it (freeze_files copies the checkout's .py files): the hashes a
# leak audit's evidence file records (EVALUATION_PLAN 10.3 check 4).
GENERATOR = {path.relative_to(final.SOURCE).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in sorted((final.SOURCE / seal.GENERATOR_NAME).rglob("*.py"))}


def audit_files(data) -> dict:
    """The leak audit's evidence file of every look of a thresholds file (EVALUATION_PLAN 10.3, Corrections 40 and
    42), named in its evidence."""
    return test_mcs_thresholds.counted(data, GENERATOR)


def thresholds_file(look="M1-L1"):
    n, derivation, audit = entry()
    data = {"schema": thresholds.SCHEMA, "mechanism": "M1", "fixed": copy.deepcopy(thresholds.FIXED),
            "sizes": {"B-correct": 120, "B-homogeneous": 20, "small": 10}, "cap": 200,
            "cost": {"cpu_seconds_per_instance": {"B-mixed": 30.0, "B-sparse": 12.0}},
            "chosen": {"variant": "V1", "pseudo_count": 2, "c3": 0.15, "blend": 0.3},
            "caps": {"peak_memory_bytes": 1, "storage_bytes_per_cycle": 1, "cpu_seconds": 1},
            "n": {look: n}, "derivation": {look: derivation}, "leak_audit": {look: audit}, "evidence": {}}
    audit_files(data)
    return data


def write_thresholds(site, data) -> str:
    """Write a thresholds file and its leak-audit count files into the site's tree; returns the file's text."""
    for rel, raw in audit_files(data).items():
        site.write(rel, raw.decode())
    text = json.dumps(data)
    site.write(thresholds.NAME, text)
    return text


def p1_figures(n_m, n_s, sizes) -> dict:
    """P1's confirmation entries, by hand (not through stats.projected_admissibility): every estimate 0 with sd 0, so
    every bound is its estimate, 0, above each negative margin; the instance counts are PREREGISTRATION 8's table."""
    counts = {**{k: n_m + n_s for k in ("FA", "Q", "CW", "R1")}, **{k: n_m for k in ("DD", "REC", "T")},
              "SP": n_s, "MC": sizes["B-correct"], "HOM": sizes["B-homogeneous"],
              "MIS": 9 * sizes[draws.SMALL_FAMILIES[0]]}
    p1 = {k: {"estimate": 0.0, "sd": 0.0, "instances": n, "bound": 0.0, "margin": MARGINS[k], "met": True}
          for k, n in counts.items()}
    p1["FAMH"] = {"families": {f: {"estimate": 0.0, "sd": 0.0, "bound": 0.0} for f in draws.SMALL_FAMILIES},
                  "margin": 0.01, "met": True}
    return p1


# The product's stand-ins in the site's freeze: importing neuroscifi.mcs.session (pinned.ENTRY, pass 10) loads exactly
# these nine (Correction 45 part (a), worked out by hand: the two package files, mcs/__init__, the session, the
# sentinel and plasticity that the session imports, contracts and registry that plasticity imports, and
# instance/__init__ and beliefs); `evidence.py` is a product file nothing imports, which only an M1 arm's report can
# bring in (part (b)); the sentinel is reached only through the session.
STAND_INS = {
    "src/neuroscifi/__init__.py": "# src/neuroscifi/__init__.py\n",
    "src/neuroscifi/mcs/__init__.py": "# src/neuroscifi/mcs/__init__.py\n",
    "src/neuroscifi/mcs/contracts.py": "# src/neuroscifi/mcs/contracts.py\n",
    "src/neuroscifi/mcs/registry.py": "# src/neuroscifi/mcs/registry.py\n",
    "src/neuroscifi/mcs/plasticity.py": ("# src/neuroscifi/mcs/plasticity.py\nfrom . import contracts, registry  # noqa\n"
                                         "from ..instance import beliefs  # noqa\n"),
    "src/neuroscifi/mcs/session.py": ("# src/neuroscifi/mcs/session.py\nfrom . import plasticity, sentinel  # noqa\n"),
    "src/neuroscifi/mcs/sentinel.py": "# src/neuroscifi/mcs/sentinel.py\n",
    "src/neuroscifi/instance/__init__.py": "# src/neuroscifi/instance/__init__.py\n",
    "src/neuroscifi/instance/beliefs.py": "# src/neuroscifi/instance/beliefs.py\n",
    "src/neuroscifi/instance/evidence.py": "# src/neuroscifi/instance/evidence.py\n",
}
LOADED = sorted(set(STAND_INS) - {"src/neuroscifi/instance/evidence.py"})
PRODUCT = {rel: hashlib.sha256(STAND_INS[rel].encode()).hexdigest() for rel in LOADED}     # part (a), by hand


def confirmation_file(thresholds_text, look="M1-L1", n_m=40, n_s=40, **change):
    """A confirmation file that reads "go" (EVALUATION_PLAN 10.2) at the look's sizes (n_m, n_s)."""
    sizes = draws.look_sizes(n_m, n_s)
    data = {"schema": confirmation.SCHEMA, "mechanism": "M1", "look": look, "set_digest": confirmation_digest(),
            "sizes": confirmation.sizes(),
            "pins": {"product_sha256": dict(PRODUCT),
                     "rule_sha256": RULE_SHA, "thresholds_sha256": hashlib.sha256(thresholds_text.encode()).hexdigest()},
            "controls": {"V1": PASS}, "headroom": {"estimate": 0.02, "lower": 0.015},
            "gains": {c: 0.01 for c in confirmation.GAINS},
            "p1": p1_figures(n_m, n_s, sizes), "p1_counts": True, "decision": "go", "evidence": {}}
    data.update(change)
    return data


_CONFIRMATION: dict = {}


def confirmation_digest():
    """The confirmation split's digest (a pure function of the committed generator; drawn once here)."""
    if "digest" not in _CONFIRMATION:
        _CONFIRMATION["digest"] = draws.set_digest(draws.public_set("confirmation"))
    return _CONFIRMATION["digest"]


# ---- the repository --------------------------------------------------------------------------------------------------

class Site:
    def __init__(self, work, bare, tmp):
        self.work, self.bare, self.tmp, self.events = work, bare, tmp, []
        self.out = tmp / "look.json"

    @property
    def ledger(self):
        return self.work / seal.LEDGER_NAME

    def lines(self):
        return [json.loads(x) for x in self.ledger.read_text().splitlines()] if self.ledger.exists() else []

    def push(self, at):
        before = git(self.bare, "for-each-ref", "--format=%(objectname)", "refs/heads/main")
        git(self.work, "push", "-q", "--force", str(self.bare), "HEAD:refs/heads/main")
        self.events.append({"id": len(self.events) + 1, "activity_type": "push", "ref": "refs/heads/main",
                            "before": before or "0" * 40, "after": git(self.work, "rev-parse", "HEAD"),
                            "timestamp": seal._iso(at)})

    def commit(self, message, *paths):
        git(self.work, "add", *(paths or ("-A",)))
        git(self.work, "commit", "-q", "-m", message)

    def write(self, rel, text):
        (self.work / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.work / rel).write_text(text)

    def scratch(self, look):
        return self.tmp / f"rehearsal-{look}.jsonl", self.tmp / f"rehearsal-{look}.json"


def freeze_files(work):
    """The measurement package as it is in the checkout running these tests, the preregistration, the thresholds
    file and the product files (stand-ins)."""
    (work / ".gitignore").write_text("*.local.py\n")
    for path in sorted((final.SOURCE / final.HARNESS_NAME).rglob("*.py")):
        rel = path.relative_to(final.SOURCE)
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, work / rel)
    data = thresholds_file()
    text = json.dumps(data)
    for rel, content in ((seal.PREREGISTRATION_NAME, PREREG), (thresholds.NAME, text),
                         *((rel, raw.decode()) for rel, raw in audit_files(data).items()),
                         (confirmation.NAME, json.dumps(confirmation_file(text))),
                         *STAND_INS.items()):
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(content)


def make_site(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k, v in (("NAME", "Lane"), ("EMAIL", "lane@example.invalid"), ("DATE", "2026-11-29T12:00:00+00:00")):
        monkeypatch.setenv(f"GIT_AUTHOR_{k}", v)
        monkeypatch.setenv(f"GIT_COMMITTER_{k}", v)
    bare, work = tmp_path / "github.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    freeze_files(work)
    s = Site(work, bare, tmp_path)
    s.commit("freeze")
    git(work, "remote", "add", "origin", GH)
    s.push(NOW - 86400)
    guarded = seal._ls_remote
    monkeypatch.setattr(seal, "_ls_remote", lambda url, branch: guarded(str(bare) if url == GH else url, branch))
    monkeypatch.setattr(seal, "_activity", lambda repository, ref: [dict(e) for e in s.events])
    monkeypatch.setattr(seal, "_fetch", lambda url, timeout: json.dumps(beacon(int(url.rsplit("/", 1)[1]))).encode())
    return s


@pytest.fixture
def site(tmp_path, monkeypatch):
    return make_site(tmp_path, monkeypatch)


_REHEARSED: dict = {}        # (freeze commit, look) -> (scratch ledger text, output bytes): a rehearsal is deterministic


def rehearsed(s, look="M1-L1"):
    """final.rehearse at the current HEAD with the fake harness, its scratch ledger and output written for seal open."""
    ledger, output = s.scratch(look)
    key = (git(s.work, "rev-parse", "HEAD"), look, json.dumps(s.lines(), sort_keys=True),
           json.dumps(draws.look_sizes(40, 40), sort_keys=True))
    if key not in _REHEARSED:
        for p in (ledger, output):
            p.unlink(missing_ok=True)
        final.rehearse(look, Fake(s).harness(), mechanism="M1", ledger=ledger, out=output, repo=s.work,
                       clock=Clock(NOW - 3600))
        _REHEARSED[key] = (ledger.read_text(), output.read_bytes())
    ledger.write_text(_REHEARSED[key][0])
    output.write_bytes(_REHEARSED[key][1])
    return ledger, output


def opened(s, look="M1-L1", at=NOW, **kw):
    ledger, output = rehearsed(s, look)
    return seal.open_look(look=look, mechanism="M1", note=f"the look {look}", rehearsal_ledger=ledger,
                          rehearsal_output=output, repo=s.work, clock=Clock(at), **kw)


def completed(s, look="M1-L1", at=NOW):
    """Open a look (after its rehearsal), commit and push its line a minute later, and complete it after its round."""
    line = opened(s, look, at)
    s.commit(f"open {look}", seal.LEDGER_NAME)
    s.push(at + 60)
    clock = Clock(seal.round_time(line["round"]) + 5)
    seal.complete_look(line["digest"], repo=s.work, sleep=clock.sleep, clock=clock)
    return line


# ---- the fake harness ------------------------------------------------------------------------------------------------

def c(kind, estimate, lower, upper, margin, direction="higher", **extra):
    return {"kind": kind, "estimate": estimate, "lower": lower, "upper": upper, "margin": margin,
            "direction": direction, **extra}


MARGINS = thresholds.FIXED["margins"]
PASS = c("control", 0.0, 0.0, 0.0, 0.0, "lower")
FAIL = c("control", 1.0, 1.0, 1.0, 0.0, "lower")
EXPECTED = {**{f"G-{k}": {"kind": "gain", "against": k} for k in ("C1", "C3", "P2", "W", "P1")},
            "SP": {"kind": "non_inferiority", "against": "C1"}, "HOM-C3": {"kind": "non_inferiority", "against": "C3"},
            "I1": {"kind": "non_inferiority", "against": "A1"}, "FM": "budget", "E1": "zero_tolerance",
            "PG": "zero_tolerance", "ID": "zero_tolerance"}
MET = {"SP": c("non_inferiority", 0.0, -0.001, 0.001, 0.002), "HOM-C3": c("non_inferiority", 0.0, -0.001, 0.001, 0.002),
       "I1": c("non_inferiority", 0.0, -0.002, 0.002, 0.005),
       "FM": c("budget", 0.0, 0.0, 0.0265, 0.05, "lower"), "E1": c("zero_tolerance", 0.0, 0.0, 0.0, 0.0, "lower"),
       "PG": c("zero_tolerance", 0.0, 0.0, 0.0, 0.0, "lower")}


def alternating(a, b):
    """Paired differences that are a on even instance numbers and b on odd ones."""
    return lambda index: a if index % 2 == 0 else b


# The paired differences behind each gain, comparator minus M1 (PREREGISTRATION 3), from which the tool computes the
# gain conditions (Correction 41). Supported: C1's are 0.02 and 0.03 on alternate instances (mean 0.025, sd 0.005
# sqrt(40 / 39) over 40), C3's, P2's and P1's 0.019 and 0.021 (mean 0.02, sd 0.001 sqrt(40 / 39)), and W's skewed and
# nearly all distinct, 0.015 + 0.0004 (index mod 11)^2, so that its BCa upper bound is the more conservative one and
# moves with the bootstrap seed; every bound is far above 0 and every estimate above delta.
DIFFERENCES = {"C1": alternating(0.02, 0.03), **{k: alternating(0.019, 0.021) for k in ("C3", "P2", "P1")},
               "W": lambda index: 0.015 + 0.0004 * (index % 11) ** 2}
VERDICTS = {
    "supported": (MET, {}),
    "harmful": ({**MET, "E1": c("zero_tolerance", 1.0, 1.0, 1.0, 0.0, "lower")}, {}),
    "not_exercised": (MET, {"C1": alternating(0.0, 0.0)}),             # M1 changed nothing: every difference 0
    "unsupported": (MET, {"C3": alternating(0.001, 0.001)}),           # a gain of delta excluded against C3
    "inconclusive": (MET, {"C1": alternating(-0.03, 0.038)}),          # mean 0.004, wide: neither shown nor excluded
}
P1_MET = {name: (c("zero_tolerance", 0.0, 0.0, 0.0, 0.0, "lower") if name == "FAMH"
                 else c("non_inferiority", 0.0, -0.001, 0.001, MARGINS[name])) for name in final.P1_ADMISSIBLE_IF}
IMPORTS = {str(RULE_FILE): RULE_SHA}


class Fake:
    """Arms that return what the driver delivered; every call recorded with the number of ledger lines then."""

    def __init__(self, s, verdict="supported"):
        conditions, differences = VERDICTS[verdict]
        self.s, self.conditions_, self.differences_ = s, dict(conditions), {**DIFFERENCES, **differences}
        self.applied_ = (lambda iid: 0) if verdict == "not_exercised" else (lambda iid: 1)
        self.differs_ = set()
        self.calls, self.fail, self.bad, self.flaky, self.foreign = [], {}, set(), set(), {}
        self.controls_ = {**{n: PASS for n in final.REGISTERED_CONTROLS},
                          "V4-headroom": c("control", 0.02, 0.012, 0.03, 0.010)}
        self.p1 = dict(P1_MET)
        self.context = None
        self.digests = {}

    def run_arm(self, arm, world):
        iid = f"{world.family}/{world.truth['index']}"
        self.calls.append((arm, iid, len(self.s.lines())))
        if self.fail.get((arm, iid), 0) > 0:
            self.fail[(arm, iid)] -= 1
            raise RuntimeError("the arm's child process died")
        if iid not in self.digests:
            self.digests[iid] = draws.evidence_digest(world)
        out = {"evidence_digest": "0" * 64 if (arm, iid) in self.bad else self.digests[iid],
               "readings": len(world.readings), "imports": self.foreign.get((arm, iid), IMPORTS),
               "isolation": pinned.isolation_expected()}
        if arm in self.flaky:
            out["calls"] = len(self.calls)
        return out

    def controls(self, context, runs):
        self.context = context
        assert not set(runs) & set(final.CANDIDATE)
        cheaters = {f"V8-XC{k}": PASS for k in range(1, 5)} if context.rehearsal else {}
        return {**self.controls_, **cheaters}

    def admissibility(self, context, runs):
        return dict(self.p1)

    def conditions(self, context, runs):
        assert set(final.CANDIDATE) <= set(runs)
        return dict(self.conditions_)

    def differences(self, context, runs):
        ids = [i for i in context.worlds if i.startswith("B-mixed/")]
        return {k: {i: f(int(i.split("/")[1])) for i in ids} for k, f in self.differences_.items()}

    def identity(self, context, runs):
        """M1 applied `applied_` revisions in every instance (1 unless set); with none applied, M1's identity digest is
        C1's unless the instance is in `differs_`."""
        out = {"applied_revisions": {}, "identity": {"M1": {}, "C1": {}}}
        for i in context.worlds:
            n = self.applied_(i)
            out["applied_revisions"][i] = n
            out["identity"]["C1"][i] = hashlib.sha256(f"C1 {i}".encode()).hexdigest()
            out["identity"]["M1"][i] = (out["identity"]["C1"][i] if n == 0 and i not in self.differs_
                                        else hashlib.sha256(f"M1 {i}".encode()).hexdigest())
        return out

    def harness(self, **kw):
        return final.Harness(run_arm=self.run_arm, controls=self.controls, admissibility=self.admissibility,
                             conditions=self.conditions, differences=self.differences, identity=self.identity,
                             expected=EXPECTED, **{"control_names": final.REGISTERED_CONTROLS
                                                   + final.REHEARSAL_CONTROLS, **kw})

    def candidate_calls(self):
        return [call for call in self.calls if call[0] in final.CANDIDATE]


def run(s, line, fake, **kw):
    args = {"out": s.out, "repo": s.work, "clock": Clock(seal.round_time(line["round"]) + 600), **kw}
    return final.look(line["digest"], fake.harness(), **args)


def refused(s, words, call, fake=None):
    before = s.ledger.read_bytes() if s.ledger.exists() else None
    DRAWN.clear()
    with pytest.raises(seal.Refused, match=words):
        call()
    assert (s.ledger.read_bytes() if s.ledger.exists() else None) == before
    assert not [d for d in DRAWN if d[0] == "sealed"] and (fake is None or fake.calls == [])   # nothing of the look
    assert not s.out.exists()


def out_product(s):
    """The product files a look's or rehearsal's output records (Correction 45)."""
    return json.loads(s.out.read_text())["product_files"]


def thaw(value):
    """A read-only copy given to the harness, back as plain JSON values."""
    if isinstance(value, Mapping):
        return {k: thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [thaw(v) for v in value]
    return value


def split(iid):
    family, index = iid.rsplit("/", 1)
    return family, int(index)


def seal_domain(s, line):
    from neuroscifi.acceptance.mcs.worlds.streams import Domain
    return Domain.sealed(line["digest"], repo=s.work)


# ---- the order -------------------------------------------------------------------------------------------------------

def test_a_look_runs_in_the_registered_order_and_writes_the_valid_then_the_result_line(site):
    line = completed(site)
    fake = Fake(site)
    done = run(site, line, fake)
    opened_, complete, valid, result = site.lines()
    assert [e["event"] for e in site.lines()] == ["open", "complete", "valid", "result"] and done["abandon"] is None
    # n from the thresholds file: n_M = n_S = 40 (the patched sizes of (40, 40) are SMALL)
    ids = valid["instances"]
    assert valid["n"] == SMALL == result["n"] and ids == final.instances_of(SMALL) and len(ids) == 102
    # every non-candidate arm and XP and XN twice on every instance before the valid line; M1, A1, A2 and XG once
    # each after it
    before = [call for call in fake.calls if call[0] not in final.CANDIDATE]
    assert {call[0] for call in before} == set(final.NON_CANDIDATE + final.CONTROL_ARMS) == \
        {"C1", "C3", "P1", "P2", "W", "O", "H", "XP", "XN"}
    assert {call[2] for call in before} == {2} and len(before) == 2 * 9 * len(ids)
    assert {call[0] for call in fake.candidate_calls()} == {"M1", "A1", "A2", "XG"}
    assert {call[2] for call in fake.candidate_calls()} == {3} and len(fake.candidate_calls()) == 4 * len(ids)
    assert fake.calls.index(fake.candidate_calls()[0]) == len(before)
    # the valid line (PREREGISTRATION 11 item 5): no replaced field; reruns; the comparators with A1 an ablation
    assert set(valid) == {"event", "look", "opens", "controls", "comparators", "admissibility", "expected", "n",
                          "instances", "reruns", "set_digest", "evidence_digests", "arm_digests", "at", "digest"}
    assert valid["reruns"] == [] and set(valid["controls"]) == set(final.OWN_CONTROLS) | set(final.REGISTERED_CONTROLS)
    assert valid["comparators"] == {"C1": rule.HARM_GATES, "C3": rule.GATES, "P2": rule.GATES, "W": rule.GATES,
                                    "P1": rule.GATES, "A1": rule.ABLATION}
    assert valid["admissibility"] == {"P1": {k: rule.encode(rule.check(k, v)) for k, v in P1_MET.items()}}
    assert valid["expected"] == EXPECTED
    worlds = [draws.draw(seal_domain(site, line), *split(i)) for i in ids]
    assert valid["set_digest"] == draws.set_digest(worlds)
    assert valid["evidence_digests"] == {i: draws.evidence_digest(w) for i, w in zip(ids, worlds)}
    assert all(w.truth["domain"] == "sealed" for w in worlds)
    # the result line
    assert set(result) == {"event", "look", "opens", "mechanism", "mode", "verdict", "decided_by", "conditions", "n",
                           "alpha", "pins", "scope_of_claim", "output_sha256", "at", "digest"}
    assert result == done["result"] and valid == done["set"]
    assert result["verdict"] == "supported" and result["mode"] == "propose" and result["mechanism"] == "M1"
    assert result["decided_by"] == list(EXPECTED)
    # ID, computed by the tool (Correction 42): M1 applied a revision in every instance, so none is counted
    assert result["conditions"]["ID"] == {"kind": "zero_tolerance", "direction": "lower", "margin": 0.0,
                                          "estimate": 0.0, "lower": 0.0, "upper": 0.0}
    assert {k: v for k, v in result["conditions"].items() if k not in final.GAINS and k != "ID"} == {
        k: rule.encode(rule.check(k, v)) for k, v in MET.items()} and result["alpha"] == 0.01
    # the gains, computed by the tool from the paired differences (Correction 41): C1's are 0.02 and 0.03 on alternate
    # instances, mean 0.025, sd 0.005 sqrt(40/39); at two-sided 0.01 the paired-t bounds are 0.025 -/+ t[0.995, 39]
    # sd / sqrt(40), t = 2.707913 (tabulated), and the bounds written are the more conservative of t and BCa
    g = result["conditions"]["G-C1"]
    half = 2.707913 * 0.005 * math.sqrt(40 / 39) / math.sqrt(40)
    assert g["estimate"] == pytest.approx(0.025, abs=1e-15) and g["margin"] == 0.005 and g["unchanged"] == 0.0
    assert g["lower"] <= 0.025 - half + 1e-9 and g["upper"] >= 0.025 + half - 1e-9 and g["lower"] > 0.022
    w = [0.015 + 0.0004 * (i % 11) ** 2 for i in range(40)]
    w_mean = sum(w) / 40
    assert result["conditions"]["G-W"]["estimate"] == pytest.approx(w_mean, abs=1e-15)
    for k in ("G-C3", "G-P2", "G-P1"):
        assert result["conditions"][k]["estimate"] == pytest.approx(0.02, abs=1e-15)
        assert result["conditions"][k]["lower"] <= 0.02 - 2.707913 * 0.001 * math.sqrt(40 / 39) / math.sqrt(40) + 1e-9
    assert result["pins"]["thresholds_sha256"] == opened_["thresholds_sha256"] == \
        hashlib.sha256((site.work / thresholds.NAME).read_bytes()).hexdigest()
    assert result["pins"]["product_sha256"] == PRODUCT                  # derived (Correction 45): part (a); no M1 import
    assert out_product(site) == {"loaded": LOADED, "m1": [], "sha256": PRODUCT}
    assert result["pins"]["rule_sha256"] == RULE_SHA
    assert result["scope_of_claim"]["generator"] == opened_["generator"]
    assert result["output_sha256"] == hashlib.sha256(site.out.read_bytes()).hexdigest()
    for e in (valid, result):
        assert e["digest"] == seal.line_digest(e)
    out = json.loads(site.out.read_text())
    assert out["verdict"]["verdict"] == "supported" and out["set"] == valid and out["word"] == "supported"
    # the spreads a second look's n would use: C1's differences are 0.02 and 0.03 on alternate B-mixed instances
    # (20 each of 40): sd = 0.005 sqrt(40 / 39); C3's, P2's and P1's 0.019 and 0.021: 0.001 sqrt(40 / 39)
    assert out["spreads"]["C1"] == pytest.approx(0.005 * math.sqrt(40 / 39), abs=1e-12)
    for k in ("C3", "P2", "P1"):
        assert out["spreads"][k] == pytest.approx(0.001 * math.sqrt(40 / 39), abs=1e-12)
    assert out["spreads"]["W"] == pytest.approx(math.sqrt(sum((x - w_mean) ** 2 for x in w) / 39), abs=1e-12)
    # the context the harness saw: the look's level, bootstrap seed and thresholds file, the worlds in drawn order
    seed = seal.seed_of(line["digest"], repo=site.work)
    assert fake.context.alpha == 0.01 and not fake.context.replication and not fake.context.rehearsal
    assert fake.context.bootstrap_seed == int.from_bytes(hashlib.sha256(seed + b"bootstrap").digest()[:8], "big")
    assert thaw(fake.context.thresholds) == thresholds_file() and list(fake.context.worlds) == ids
    # and the gains were computed at that level with that bootstrap seed and the file's resamples, from the
    # differences in drawn order (W's BCa upper bound is the one written, and another seed gives another)
    for k, f in DIFFERENCES.items():
        d = [f(int(i.split("/")[1])) for i in ids if i.startswith("B-mixed/")]
        assert (result["conditions"][f"G-{k}"]["lower"], result["conditions"][f"G-{k}"]["upper"]) == \
            stats.conservative_bounds(d, 0.99, "two", resamples=thresholds.FIXED["resamples"],
                                      seed=fake.context.bootstrap_seed)


@pytest.mark.parametrize("verdict", ["supported", "harmful", "not_exercised", "unsupported", "inconclusive"])
def test_each_verdict_word_is_the_rules(site, verdict):
    line = completed(site)
    result = run(site, line, Fake(site, verdict))["result"]
    assert result["verdict"] == verdict and "replicates" not in result
    assert [e["event"] for e in site.lines()] == ["open", "complete", "valid", "result"]


def test_a_failed_control_is_void_never_unsupported_and_the_candidate_never_runs(site):
    line = completed(site)
    fake = Fake(site, "unsupported")
    fake.controls_["V3"] = FAIL                       # the planted gain was not detected
    done = run(site, line, fake)
    void, result = site.lines()[2:]
    assert void["event"] == "void" and void["failed"] == ["V3"] and void["controls"]["V3"] == FAIL
    assert set(void) == {"event", "look", "opens", "failed", "reasons", "problems", "controls", "n", "instances",
                         "reruns", "set_digest", "evidence_digests", "at", "digest"}
    assert result["verdict"] == "void" and result["conditions"] == {} and result["decided_by"] == ["V3"]
    assert fake.candidate_calls() == [] and done["set"] == void
    assert json.loads(site.out.read_text())["spreads"] is None


def test_a_harness_that_cannot_evaluate_its_controls_voids_the_look(site):
    line = completed(site)
    fake = Fake(site)
    fake.controls = lambda context, runs: 1 / 0
    run(site, line, fake)
    void = site.lines()[2]
    assert void["event"] == "void" and void["failed"] == ["harness controls"]
    assert any("ZeroDivisionError" in p for p in void["problems"]) and fake.candidate_calls() == []


def test_a_harness_control_named_like_this_tools_own_voids_the_look(site):
    line = completed(site)
    fake = Fake(site)
    fake.controls_["V10"] = PASS                      # the leak audit is this tool's, run on the drawn set
    run(site, line, fake)
    void = site.lines()[2]
    assert void["failed"] == ["harness controls"] and any("V10" in p for p in void["problems"])


# ---- P1 --------------------------------------------------------------------------------------------------------------

def test_p1_admissibility_is_decided_before_the_valid_line_and_written_in_it(site):
    line = completed(site)
    fake = Fake(site)
    fake.p1["FA"] = c("non_inferiority", -2.0, -3.0, -1.5, 1.0)          # P1's false alarms beyond the margin
    fake.differences_["P1"] = alternating(-0.004, -0.004)            # P1 beats M1, but does not gate
    result = run(site, line, fake)["result"]
    valid = site.lines()[2]
    assert valid["comparators"]["P1"] == rule.NOT_ADMISSIBLE
    assert valid["admissibility"]["P1"]["FA"] == rule.encode(rule.check("FA", fake.p1["FA"]))
    assert result["verdict"] == "supported" and "G-P1" not in result["decided_by"]
    assert json.loads(site.out.read_text())["verdict"]["reasons"]["G-P1"].startswith(rule.NOT_ADMISSIBLE)


def test_an_admissible_p1_that_does_better_makes_m1_unsupported(site):
    line = completed(site)
    fake = Fake(site)
    fake.differences_["P1"] = alternating(-0.004, -0.004)            # P1's loss below M1's on every instance
    result = run(site, line, fake)["result"]
    assert site.lines()[2]["comparators"]["P1"] == rule.GATES
    assert result["verdict"] == "unsupported" and result["decided_by"] == ["G-P1"]


def test_p1_figures_that_cannot_be_had_void_the_look(site):
    line = completed(site)
    fake = Fake(site)
    del fake.p1["MIS"]
    run(site, line, fake)
    assert site.lines()[2]["event"] == "void" and site.lines()[2]["failed"] == ["P1"]
    assert fake.candidate_calls() == []


def test_a_p1_margin_that_is_not_the_files_voids_the_look(site):
    line = completed(site)
    fake = Fake(site)
    fake.p1["DD"] = c("non_inferiority", 0.0, -1.0, 1.0, 7)            # the file's DD margin is 6
    run(site, line, fake)
    void = site.lines()[2]
    assert void["failed"] == ["margins"] and void["problems"] == ["P1: DD has margin 7, the file's is 6"]
    assert fake.candidate_calls() == []


# ---- the candidate's faults, after the valid line --------------------------------------------------------------------

@pytest.mark.parametrize("change, words", [
    (lambda f: f.fail.update({("A1", "B-mixed/0"): 1}), "RuntimeError"),          # no rerun for the candidate's arms
    (lambda f: f.fail.update({("XG", "B-sparse/3"): 1}), "RuntimeError"),         # XG is M1's code (Correction 10)
    (lambda f: f.bad.add(("M1", "B-sparse/4")), "M1 on B-sparse/4"),              # other readings: not a void now
    (lambda f: f.foreign.update({("A2", "B-mixed/1"): {"/usr/lib/python3/neuroscifi/mcs/registry.py": "0" * 64}}),
     "not in the frozen checkout"),
    (lambda f: f.conditions_.update(SP=c("non_inferiority", 0.0, -0.001, 0.001, 0.003)), "SP has margin 0.003"),
])
def test_a_candidate_fault_after_the_valid_line_is_unsupported_never_void(site, change, words):
    line = completed(site)
    fake = Fake(site)
    change(fake)
    result = run(site, line, fake)["result"]
    assert site.lines()[2]["event"] == "valid" and result["verdict"] == "unsupported" and result["conditions"] == {}
    assert words in json.loads(site.out.read_text())["verdict"]["fault"]


# ---- arms that fail, differ, were delivered other readings or loaded other code: void, nothing replaced --------------

def test_a_comparator_that_fails_once_is_rerun_listed_and_the_look_goes_on(site):
    line = completed(site)
    fake = Fake(site)
    fake.fail[("C3", "B-mixed/3")] = 1
    result = run(site, line, fake)["result"]
    assert result["verdict"] == "supported"
    assert len([x for x in fake.calls if x[:2] == ("C3", "B-mixed/3")]) == 3
    assert site.lines()[2]["reruns"] == [{"arm": "C3", "instance": "B-mixed/3",
                                          "error": "RuntimeError: the arm's child process died"}]


def test_a_comparator_or_control_arm_that_fails_twice_voids_the_look(site):
    line = completed(site)
    fake = Fake(site)
    fake.fail[("XN", "B-sparse/7")] = 2
    run(site, line, fake)
    void, result = site.lines()[2:]
    assert void["event"] == "void" and void["failed"] == ["rerun"] and result["verdict"] == "void"
    assert [r["arm"] for r in void["reruns"]] == ["XN", "XN"] and fake.candidate_calls() == []
    assert fake.calls[-1][:2] == ("XN", "B-sparse/7")                # no arm runs after the cause of a void


def test_two_runs_that_differ_void_the_look(site):
    line = completed(site)
    fake = Fake(site)
    fake.flaky.add("O")
    run(site, line, fake)
    void = site.lines()[2]
    assert void["event"] == "void" and void["failed"] == ["repeat"] and fake.candidate_calls() == []


def test_an_arm_delivered_other_readings_before_the_valid_line_voids_and_nothing_is_replaced(site):
    line = completed(site)
    fake = Fake(site)
    fake.bad.add(("W", "B-correct/1"))
    run(site, line, fake)
    void = site.lines()[2]
    assert void["failed"] == ["digests"] and "W on B-correct/1" in void["problems"]
    assert void["instances"] == final.instances_of(SMALL) and "replaced" not in void
    assert fake.candidate_calls() == []


def test_an_arm_that_loaded_modules_other_than_the_freezes_voids_the_look(site):
    line = completed(site)
    fake = Fake(site)
    fake.foreign[("C1", "B-mixed/2")] = {str(RULE_FILE): "0" * 64}
    run(site, line, fake)
    void = site.lines()[2]
    assert void["failed"] == ["imports"] and void["problems"] == [
        "C1 on B-mixed/2: src/neuroscifi/acceptance/mcs/rule.py is not the freeze's"]


def test_an_arm_with_no_record_of_its_imports_voids_the_look(site):
    line = completed(site)
    fake = Fake(site)
    fake.foreign[("H", "B-mixed/0")] = {}
    run(site, line, fake)
    void = site.lines()[2]
    assert void["failed"] == ["imports"] and "no record of the modules it imported" in void["problems"][0]


def test_an_instance_without_the_prefix_property_voids_the_look_before_any_arm(site, monkeypatch):
    line = completed(site)
    kept = draws.draw

    def draw(domain, family, index, *, horizon=draws.MAX_HORIZON, ranges=None):
        world = kept(domain, family, index, horizon=horizon)
        if (domain.kind, family, index, horizon) == ("sealed", "B-gradual", 0, 14):
            return draws.World(world.surface, world.readings[:-1], world.truth)
        return world
    monkeypatch.setattr(draws, "draw", draw)
    fake = Fake(site)
    run(site, line, fake)
    void = site.lines()[2]
    assert void["failed"] == ["prefix"] and void["problems"] == ["B-gradual/0 has no prefix property"]
    assert fake.calls == [] and "B-gradual/0" in void["instances"] and "replaced" not in void


def test_a_leak_in_the_drawn_set_voids_the_look(site, monkeypatch):
    line = completed(site)
    real = leak_audit.audit

    def audit(worlds, z=leak_audit.Z):
        out = real(worlds, z)
        return {**out, "leaks": [{"level": "scope", "label": "noise", "predictor": "stump", "skill": 0.4,
                                  "tolerance": 0.1, "status": "leak"}]}
    monkeypatch.setattr(leak_audit, "audit", audit)
    fake = Fake(site)
    run(site, line, fake)
    assert site.lines()[2]["failed"] == ["V10"] and fake.candidate_calls() == []


def test_the_looks_leak_audit_runs_with_the_z_of_its_thresholds_entry(site, monkeypatch):
    """EVALUATION_PLAN 10.1 check 7; PREREGISTRATION 8, Correction 31."""
    data = thresholds_file()
    data["leak_audit"]["M1-L1"] = {"alarms": 2, "untestable": 0, "repeated": False, "z": 5, "recount_alarms": 1,
                                   "recount_untestable": 0}
    text = write_thresholds(site, data)
    site.write(confirmation.NAME, json.dumps(confirmation_file(text)))
    site.commit("Z raised after the count")
    site.push(NOW - 3600)
    line = completed(site)
    seen = []
    real = leak_audit.audit
    monkeypatch.setattr(leak_audit, "audit", lambda worlds, z=leak_audit.Z: seen.append(z) or real(worlds, z))
    assert run(site, line, Fake(site))["result"]["verdict"] == "supported" and seen == [5]


# ---- the review's findings: NaN, abandon, describe, the harness's copies, margins, gains, completions -------------

def no_nan(path):
    """Every line of a ledger and the output file are strict JSON: no NaN and no infinity."""
    for raw in path.read_text().splitlines():
        seal.strict_json(raw)


def test_a_p1_rate_with_no_bound_reaches_the_result_line_and_counts_as_met(site):
    """HIGH 1 and Correction 41: a P1 condition with no bound (NaN estimate, infinite bounds) is written in its JSON
    form, the look writes its result line, and the condition counts as met for P1's admissibility."""
    line = completed(site)
    fake = Fake(site)
    fake.p1["FA"] = c("non_inferiority", math.nan, -math.inf, math.inf, 1.0)
    result = run(site, line, fake)["result"]
    valid = site.lines()[2]
    assert result["verdict"] == "supported" and valid["comparators"]["P1"] == rule.GATES
    assert valid["admissibility"]["P1"]["FA"] == {"kind": "non_inferiority", "direction": "higher", "margin": 1.0,
                                                  "lower": None, "upper": None, "estimate": None, "no_bound": True}
    no_nan(site.ledger)
    seal.strict_json(site.out.read_bytes())


def test_a_nan_in_a_harness_control_is_a_void_with_its_result_line(site):
    line = completed(site)
    fake = Fake(site)
    fake.controls_["V5"] = c("control", math.nan, 0.0, 0.0, 0.0, "lower")
    done = run(site, line, fake)
    assert [e["event"] for e in site.lines()] == ["open", "complete", "void", "result"]
    assert done["result"]["verdict"] == "void" and done["set"]["failed"] == ["V5"]
    assert done["set"]["controls"]["V5"]["estimate"] is None and fake.candidate_calls() == []
    no_nan(site.ledger)


@pytest.mark.parametrize("bad", [math.nan, math.inf, {1, 2}])
def test_an_arm_whose_run_is_not_json_voids_with_its_own_cause_never_a_rerun(site, bad):
    """The review's LOW: a result that is not JSON is deterministic, not an attempt that failed by chance; before the
    valid line it voids the look as "results" (not "rerun", the one void a rehearsal may clear at its freeze)."""
    line = completed(site)
    fake = Fake(site)
    real = fake.run_arm
    fake.run_arm = lambda arm, world: {**real(arm, world), "score": bad} if arm == "H" else real(arm, world)
    run(site, line, fake)
    void = site.lines()[2]
    assert void["failed"] == ["results"] and void["reruns"] == [] and fake.candidate_calls() == []
    assert "its result is not JSON" in void["problems"][0]
    assert sum(1 for call in fake.calls if call[0] == "H") == 1          # not run again


def test_a_candidate_arm_whose_run_is_not_json_is_the_candidates_fault(site):
    line = completed(site)
    fake = Fake(site)
    real = fake.run_arm
    fake.run_arm = lambda arm, world: {**real(arm, world), "score": math.nan} if arm == "A1" else real(arm, world)
    result = run(site, line, fake)["result"]
    assert result["verdict"] == "unsupported"
    assert "A1 on" in json.loads(site.out.read_text())["verdict"]["fault"]


def test_a_describe_that_is_not_json_is_recorded_and_never_costs_the_result(site):
    line = completed(site)
    fake = Fake(site)
    harness = fake.harness(describe=lambda context, runs, verdict: {"H-S": {1, 2}, "x": math.inf})
    done = final.look(line["digest"], harness, out=site.out, repo=site.work,
                      clock=Clock(seal.round_time(line["round"]) + 600))
    assert done["result"]["verdict"] == "supported"
    assert json.loads(site.out.read_text())["descriptive"] == {"H-S": "{1, 2}", "x": None}


def test_an_abandon_line_written_during_the_look_ends_it(site):
    """The review's MEDIUM: an abandon line ends the look; nothing is written after it."""
    line = completed(site)
    fake = Fake(site)
    real = fake.conditions

    def conditions(context, runs):
        seal.abandon_look(line["digest"], note="stopped by the operator", repo=site.work, clock=Clock(NOW))
        return real(context, runs)
    fake.conditions = conditions
    with pytest.raises(seal.Refused, match="was abandoned while it ran: nothing more is written"):
        run(site, line, fake)
    assert [e["event"] for e in site.lines()] == ["open", "complete", "valid", "abandon"]


def test_the_harness_cannot_loosen_a_margin_by_editing_what_it_was_given(site):
    """The review's MEDIUM: context.thresholds is a read-only copy; margins are checked against the tool's own."""
    line = completed(site)
    fake = Fake(site)
    real = fake.conditions

    def conditions(context, runs):
        with pytest.raises(TypeError):
            context.thresholds["fixed"]["margins"]["SP"] = 0.05
        with pytest.raises(TypeError):
            context.worlds["B-mixed/0"] = None
        return {**real(context, runs), "SP": c("non_inferiority", -0.03, -0.04, -0.01, 0.05)}   # SP at 0.05
    fake.conditions = conditions
    result = run(site, line, fake)["result"]
    assert result["verdict"] == "unsupported" and "SP has margin 0.05" in json.loads(
        site.out.read_text())["verdict"]["fault"]


def test_the_harness_works_on_its_own_copy_of_the_worlds(site):
    """The review's MEDIUM: the harness gets a deep copy of the worlds; what it does to them reaches neither the
    tool's set digest nor the evidence digests it checks the arms against."""
    line = completed(site)
    fake = Fake(site)
    real = fake.controls

    def controls(context, runs):
        for world in context.worlds.values():
            world.surface["planted"] = True
            world.truth["planted"] = True
        return real(context, runs)
    fake.controls = controls
    done = run(site, line, fake)
    worlds = [draws.draw(seal_domain(site, line), *split(i)) for i in done["set"]["instances"]]
    assert done["result"]["verdict"] == "supported" and done["set"]["set_digest"] == draws.set_digest(worlds)
    assert done["set"]["evidence_digests"] == {i: draws.evidence_digest(w) for i, w in zip(done["set"]["instances"],
                                                                                          worlds)}


def test_a_control_whose_margin_is_not_the_files_voids_the_look(site):
    """Correction 40 item 1: a control carries 0, V4-headroom carries fixed.headroom."""
    line = completed(site)
    fake = Fake(site)
    fake.controls_["V4-headroom"] = c("control", 0.02, 0.012, 0.03, 0.0)       # should be 0.010
    run(site, line, fake)
    void = site.lines()[2]
    assert void["failed"] == ["margins"] and void["problems"] == ["V4-headroom has margin 0.0, the file's is 0.01"]


@pytest.mark.parametrize("change, words", [
    (lambda f: f.conditions_.update({"G-C1": c("gain", 0.02, 0.01, 0.03, 0.005)}), "the tool computes them"),
    (lambda f: f.differences_.pop("W"), "no paired differences"),
    (lambda f: f.differences_.update(C3=lambda i: math.nan), "not a finite number"),
    (lambda f: f.differences_.update(C3=lambda i: math.inf if i == 3 else 0.02), "not a finite number"),
    (lambda f: f.differences_.update(P1=lambda i: True), "not a finite number"),
])
def test_gains_come_only_from_the_paired_differences(site, change, words):
    """Correction 41: the tool computes each gain from the harness's paired differences; anything else after the
    valid line is the candidate's fault."""
    line = completed(site)
    fake = Fake(site)
    change(fake)
    result = run(site, line, fake)["result"]
    assert result["verdict"] == "unsupported" and words in json.loads(site.out.read_text())["verdict"]["fault"]


# ---- Correction 42: unchanged and the exact condition ID --------------------------------------------------------

def none_applied(iid):
    return 0


@pytest.mark.parametrize("where, why", [
    ("B-burst/1", "digest"),          # a small family: ID counts every instance of every family
    ("B-mixed/3", "digest"),
    ("B-mixed/4", "difference"),      # no revision, digests equal, but a paired difference against C1 not 0
    ("B-mixed/5", "both"),            # counted once
])
def test_an_instance_with_no_applied_revision_that_differs_from_c1_is_counted_by_id_and_is_harmful(site, where, why):
    """PREREGISTRATION 7 and 10, Correction 42: ID is a zero-tolerance counter; above 0 is "harmful"."""
    line = completed(site)
    fake = Fake(site)
    fake.applied_ = lambda iid: 0 if iid == where else 1
    if why in ("digest", "both"):
        fake.differs_ = {where}
    if why in ("difference", "both"):
        fake.differences_["C1"] = lambda index: 0.0 if index != int(where.split("/")[1]) else 0.02
    else:
        fake.differences_["C1"] = DIFFERENCES["C1"] if where.startswith("B-burst") else (
            lambda index: 0.0 if index == int(where.split("/")[1]) else DIFFERENCES["C1"](index))
    result = run(site, line, fake)["result"]
    assert result["conditions"]["ID"]["estimate"] == 1.0
    assert result["verdict"] == "harmful" and "ID" in result["decided_by"]


def test_an_applied_revision_is_not_counted_by_id_whatever_the_digests(site):
    line = completed(site)
    fake = Fake(site)                         # a revision in every instance: digests differ, ID 0
    result = run(site, line, fake)["result"]
    assert result["conditions"]["ID"]["estimate"] == 0.0 and result["verdict"] == "supported"


def test_unchanged_is_the_share_of_instances_with_no_applied_revision_not_of_zero_differences(site):
    """Correction 42: "unchanged" from the harness's count of applied revisions. Here every difference against C1 is
    exactly 0 yet M1 applied a revision in every instance (a revision applied and rolled back): unchanged is 0, so
    the look is not "not_exercised" (the tool's earlier measure would have said it was); with no revision applied
    anywhere it is."""
    line = completed(site)
    fake = Fake(site)
    fake.differences_["C1"] = lambda index: 0.0
    result = run(site, line, fake)["result"]
    assert result["conditions"]["G-C1"]["unchanged"] == 0.0 and result["verdict"] != "not_exercised"
    out = json.loads(site.out.read_text())
    assert set(out["figures"]) == {"differences", "applied_revisions", "identity"}
    assert out["figures"]["applied_revisions"]["B-burst/0"] == 1


@pytest.mark.parametrize("change, words", [
    (lambda f: setattr(f, "identity", lambda c, r: None), "no applied_revisions and identity digests"),
    (lambda f: setattr(f, "applied_", lambda iid: -1), "not one whole number per instance"),
    (lambda f: setattr(f, "applied_", lambda iid: True), "not one whole number per instance"),
    (lambda f: setattr(f, "identity", lambda c, r: {**Fake.identity(f, c, r), "identity": {"M1": {}}}),
     "not given for M1 and C1"),
    (lambda f: f.conditions_.update(ID=c("zero_tolerance", 0.0, 0.0, 0.0, 0.0, "lower")), "the tool computes them"),
])
def test_identity_figures_that_are_missing_or_malformed_are_the_candidates_fault(site, change, words):
    line = completed(site)
    fake = Fake(site)
    change(fake)
    result = run(site, line, fake)["result"]
    assert result["verdict"] == "unsupported" and words in json.loads(site.out.read_text())["verdict"]["fault"]


def test_a_torn_scratch_ledger_is_closed_by_the_rehearsal_and_counts_as_a_void_at_the_freeze(site, tmp_path):
    """The review's MEDIUM: the next rehearse closes an interrupted write with its own void marker (failed "torn"),
    which seal.rehearsal_record counts as a void rehearsal at the freeze (Correction 33: only a new freeze clears it;
    the documents do not name this case), and the fragment never reads as a row."""
    ledger, output = site.scratch("M1-L1")
    rehearsed(site)
    fragment = '{"event": "valid", "look": "M1-L1"}'           # whole JSON, written without its newline
    with ledger.open("a") as fh:
        fh.write(fragment)
    with pytest.raises(seal.Refused, match="is incomplete"):
        seal.read_ledger(ledger)
    with pytest.raises(seal.Refused, match="closed by a void marker"):
        final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger, out=tmp_path / "again.json",
                       repo=site.work, clock=Clock(NOW - 1800))
    rows = seal.read_ledger(ledger)
    assert rows[-1]["failed"] == ["torn"] and rows[-1]["torn"] == hashlib.sha256(fragment.encode()).hexdigest()
    assert [r["event"] for r in rows] == ["start", "valid", "result", "void"]
    with pytest.raises(seal.Refused, match="ended void on \\['torn'\\]"):
        seal.open_look(look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output,
                       repo=site.work, clock=Clock(NOW))


def restarted(ledger, **change):
    """A start line as final.rehearse writes it, for a run that then stopped (a copy of the ledger's first start line,
    a later time, digest computed again), appended to the scratch ledger."""
    start = next(json.loads(x) for x in ledger.read_text().splitlines() if '"start"' in x)
    start = {**{k: v for k, v in start.items() if k != "digest"}, "at": "2026-11-30T11:59:00Z", **change}
    start["digest"] = seal.line_digest(start)
    with ledger.open("a") as fh:
        fh.write(json.dumps(start) + "\n")
    return start


def test_a_rehearsal_that_started_and_never_finished_is_a_void_at_the_freeze(site):
    """PREREGISTRATION 11, Correction 43: a start line with neither a valid nor a void line after it."""
    ledger, output = rehearsed(site)
    restarted(ledger)
    assert seal.rehearsal_voids(seal.read_ledger(ledger), "M1-L1", git(site.work, "rev-parse", "HEAD")) == [
        ["interrupted"]]
    refused(site, "ended void on \\['interrupted'\\]", lambda: seal.open_look(
        look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output, repo=site.work,
        clock=Clock(NOW)))


def test_a_tear_counts_against_the_run_whose_start_line_it_cut_not_the_caller(site, monkeypatch, tmp_path):
    """The review's MEDIUM: an M1-L2 rehearsal torn mid-write, then closed by a replay of M1-L1: the marker carries
    M1-L2, and seal open for M1-L2 sees the void; a replay's own interruption blocks nothing."""
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,))
    out = replayed(site)                                        # M1-L2's rehearsal, then a whole replay
    ledger, _ = site.scratch("M1-L2")
    good = ledger.read_text()
    restarted(ledger, look="M1-L1", replay=json.loads(good.splitlines()[-1])["replay"])   # an interrupted replay
    assert open_second(site, out)()["look"] == "M1-L2"                                     # blocks nothing
    site.ledger.write_text(site.ledger.read_text().rsplit("\n", 2)[0] + "\n")   # the open line taken back (scratch)
    ledger.write_text(good)
    restarted(ledger)                                          # an M1-L2 rehearsal that started ...
    with ledger.open("a") as fh:
        fh.write('{"event": "valid", "look": "M1-L2", "contr')          # ... and was cut mid-write
    with pytest.raises(seal.Refused, match="closed by a void marker"):
        final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger, out=tmp_path / "r.json",
                       repo=site.work, clock=Clock(NOW + 6000), replay=True)
    marker = seal.read_ledger(ledger)[-1]
    assert (marker["look"], marker["failed"], "replay" in marker) == ("M1-L2", ["torn"], False)
    refused(site, "ended void on \\['torn'\\]", open_second(site, out))


def test_a_tear_with_no_start_line_before_it_counts_against_every_look(site, tmp_path):
    ledger, output = site.scratch("M1-L1")
    ledger.write_text('{"event": "start", "look"')
    with pytest.raises(seal.Refused, match="closed by a void marker"):
        final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger, out=tmp_path / "r.json",
                       repo=site.work, clock=Clock(NOW - 3000))
    marker = seal.read_ledger(ledger)[-1]
    assert (marker["look"], marker["freeze_commit"]) == (None, None)
    for look in ("M1-L1", "M1-L2"):
        assert seal.rehearsal_voids([marker], look, "a" * 40) == [["torn"]]


def test_a_look_with_two_completing_lines_is_refused(site):
    line = completed(site)
    rows = site.lines()
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in rows + [rows[1]]))
    fake = Fake(site)
    refused(site, "exactly one open line and after it exactly one completing line", lambda: run(site, line, fake),
            fake)
    # seal.seed_of, which the look needs before anything is written, refuses it the same way (the mutation pass's
    # survivor F40: the look's own one_completion is the earlier of two identical refusals)
    with pytest.raises(seal.Refused, match="exactly one open line and after it exactly one completing line"):
        seal.seed_of(line["digest"], repo=site.work)


# Why each function that look() or rehearse() reach outside admit() may refuse something seal open did not: what
# it refuses cannot be known when the open line is written (the review's HIGH 2 and its LOW on this test).
NOT_AT_OPEN = {
    "look": "the look's own open line, its completion and later lines, the clock at the look, the open line against "
            "the freeze it names, the ledger while the look runs",
    "rehearse": "the rehearsal's own scratch path, its ledger while it runs, the freeze's preregistration at HEAD, "
                "a replay with nothing repaired",
    "_replay_of": "a replay's first look and its result, read when the replay runs",
    "_harness": "the harness, given to the look and not to seal open",
    "_output": "the output path, given to the look and not to seal open",
    "margin_for": "the harness's expected conditions (through _margins_known), given to the look only",
    "_environment": "this computer when the look runs (numpy, the tree, the generator on disk)",
    "_clean_and_frozen": "the checkout when the look or the rehearsal runs",
    "_commit": "the checkout's HEAD when the rehearsal runs",
    "_words": "the mechanism argument of the rehearsal",
    "_rows": "the ledger as it is read then: lines written after the open line, or an interrupted write",
    "seed_of": "the completing line, written after the open line",
    "one_completion": "the completing lines, written after the open line",
    "abandon_look": "the look's own lines, at its second 7-day check",
    "_append": "the ledger as it is when a line is written",
    "_git": "git, when it runs",
    "names": "the paths git lists when the look or the rehearsal runs (a name that is not UTF-8 in the checkout)",
    "_frozen": "git, when it runs",
    "_generator_at": "git, when it runs",
    "look_names": "the preregistration at HEAD, when the rehearsal runs",
    "_fenced": "the preregistration at HEAD, when the rehearsal runs (through look_names)",
    "_result": "the first look's result line, read when a replay runs",
    "_ancestor": "git, when it runs",
    "_seconds": "the clock",
    "_parse_iso": "the lines' times, written after the open line",
    "round_time": "the open line's round, after the open line",
    "_seed": "the completing line's seed",
    "hashed": "the M1 arm's imports, reported when the rehearsal runs (part (b), Correction 45); at the look, the open "
              "line's pinned list against the freeze it names",
    "_regular": "git, when it runs (through hashed)",
    "_probe": "this computer's platform, numpy and Python, read in a child started as an arm starts, when the look or "
              "the rehearsal runs (Correction 47)",
    "known": "this computer, when the rehearsal runs: a platform part that cannot be read (Correction 47)",
    "one_numpy": "this computer's two numpys, the tool's and the arms', when the look or the rehearsal runs (pass 10)",
    "_tool_numpy": "this process's numpy, when the look or the rehearsal runs (pass 10)",
    "_registered": "the harness's declared control names and expected conditions, given to the look and not to seal "
                   "open (pass 10d)",
    "system_refusal": "this machine when the look runs, against the rehearsal's record (Q34; seal open checked it "
                      "when the open line was written)",
}


def test_every_refusal_the_look_can_make_outside_admit_cannot_be_known_at_open():
    """The review's HIGH 2, and its LOW on the first version of this test: walk the call graph from final.look and
    final.rehearse through the measurement package (calls by name within a module and through the module names
    seal, thresholds, confirmation, stats, rule, draws and final), not descending into admit(), which seal open runs
    too; every function reached that raises Refused or Abandon must be listed in NOT_AT_OPEN with why seal open cannot
    know its cause. A new refusal in a new helper fails here until it is classified."""
    import ast
    import inspect
    import types
    from neuroscifi.acceptance.mcs import stats as stats_
    modules = {"final": final, "seal": seal, "thresholds": thresholds, "confirmation": confirmation,
               "stats": stats_, "rule": rule, "draws": draws, "pinned": pinned}

    def tree(fn):
        return ast.parse(inspect.getsource(fn).lstrip()) if not isinstance(fn, ast.AST) else fn

    def callees(module, fn):
        out = set()
        for node in ast.walk(tree(fn)):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if isinstance(f, ast.Name) and isinstance(getattr(module, f.id, None), types.FunctionType):
                out.add((module.__name__, f.id))
            elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in modules and \
                    isinstance(getattr(modules[f.value.id], f.attr, None), types.FunctionType):
                out.add((modules[f.value.id].__name__, f.attr))
        return out

    def raises(fn):
        return [n for n in ast.walk(tree(fn)) if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and (
            getattr(n.exc.func, "id", "") in ("Refused", "Abandon") or getattr(n.exc.func, "attr", "") in (
                "Refused", "Abandon"))]
    by_name = {m.__name__: m for m in modules.values()}
    seen, todo = set(), [(final.__name__, "look"), (final.__name__, "rehearse")]
    while todo:
        key = todo.pop()
        if key in seen or key[1] == "admit":
            continue
        seen.add(key)
        module = by_name[key[0]]
        todo += sorted(callees(module, getattr(module, key[1])))
    refusing = sorted({name for mod, name in seen if raises(getattr(by_name[mod], name))})
    assert [name for name in refusing if name not in NOT_AT_OPEN] == []
    assert {"look", "rehearse", "_harness", "_output", "margin_for", "_environment", "seed_of"} <= set(refusing)
    # and both run admit() on the ledger before the look's open line, as seal open does
    assert "admit" in {n for _, n in callees(final, final.look)} & {n for _, n in callees(final, final.rehearse)}
    assert "admit" in {n for _, n in callees(seal, seal.open_look)}


# ---- replication and the second look ---------------------------------------------------------------------------------

def finished(s, verdict, look="M1-L1", at=NOW):
    line = completed(s, look, at)
    fake = Fake(s, "supported" if verdict == "void" else verdict)
    if verdict == "void":
        fake.controls_["V1"] = FAIL
    run(s, line, fake, out=s.tmp / f"{look}.json")
    s.commit(f"{look} done", seal.LEDGER_NAME)
    s.push(at + 3600)
    return line


@pytest.mark.parametrize("rule_word, word", [("supported", "supported"), ("inconclusive", "not_replicated"),
                                             ("harmful", "not_replicated")])
def test_a_replication_reads_supported_when_it_confirms_and_not_replicated_otherwise(site, rule_word, word):
    first = finished(site, "supported")
    site.write("docs/mcs/REPORT.md", "the first look's report\n")         # documents may change between freezes
    site.commit("report")
    site.push(NOW + 3600)
    line = completed(site, "M1-L1-R1", NOW + 7200)
    fake = Fake(site, rule_word)
    result = run(site, line, fake)["result"]
    assert result["verdict"] == word and result["replicates"] == first["digest"] and result["alpha"] == 0.05
    assert fake.context.replication and fake.context.alpha == 0.05 and result["n"] == SMALL
    assert json.loads(site.out.read_text())["verdict"]["verdict"] == rule_word
    assert "not_replicated" not in rule.VERDICTS


def test_the_verify_report_names_each_looks_open_and_result_lines_and_the_ledger_it_read(site, capsys):
    """The critic's ruling on promotion (pass 10): the committed verify report binds itself to the looks and to the
    ledger, in fixed lines a reader outside this package can parse (seal.report_lines); deterministic for one ledger
    at one commit; a ledger grown by a line gives another hash."""
    first = finished(site, "supported")
    site.write("docs/mcs/REPORT.md", "the first look's report\n")
    site.commit("report")
    site.push(NOW + 3600)
    second = completed(site, "M1-L1-R1", NOW + 7200)
    run(site, second, Fake(site))
    site.commit("M1-L1-R1 done", seal.LEDGER_NAME)
    rows = site.lines()
    results = {r["opens"]: r["digest"] for r in rows if r["event"] == "result"}
    assert set(results) == {first["digest"], second["digest"]}

    def report():
        seal.main(["verify", "--repo", str(site.work)])
        return capsys.readouterr().out.splitlines()
    out = report()
    data = site.ledger.read_bytes()
    machine = [x for x in out if x.startswith("verify-")]
    status = {x.split(":")[0]: x.split(": ", 1)[1] for x in out if x.startswith("M1-L1")}
    assert machine == [
        f"verify-ledger sha256={hashlib.sha256(data).hexdigest()} lines={len(rows)}",
        f"verify-commit {git(site.work, 'rev-parse', 'HEAD')}",
        f"verify-look look=M1-L1 opens={first['digest']} result={results[first['digest']]} status={status['M1-L1']}",
        f"verify-look look=M1-L1-R1 opens={second['digest']} result={results[second['digest']]} "
        f"status={status['M1-L1-R1']}"]
    assert out[-len(machine):] == machine and out[:-len(machine)] == [x for x in out if not x.startswith("verify-")]
    assert report() == out                                    # deterministic
    site.ledger.write_bytes(data + data.splitlines(keepends=True)[-1])        # the ledger grows by a line
    grown = [x for x in report() if x.startswith("verify-ledger")]
    assert grown == [f"verify-ledger sha256={hashlib.sha256(site.ledger.read_bytes()).hexdigest()} "
                     f"lines={len(rows) + 1}"] and grown[0] != machine[0]


def test_a_void_replication_reads_void(site):
    finished(site, "supported")
    line = completed(site, "M1-L1-R1", NOW + 7200)
    fake = Fake(site)
    fake.controls_["V1"] = FAIL
    assert run(site, line, fake)["result"]["verdict"] == "void"


def test_a_replication_changes_nothing_but_documents(site):
    finished(site, "supported")
    site.write("src/neuroscifi/mcs/registry.py", "# tuned after the first look\n")
    site.commit("change the mechanism")
    site.push(NOW + 3600)
    # refused by the one admit() that seal open, the rehearsal and the look share, before any level is spent
    refused(site, "differs from M1-L1's outside docs/", lambda: rehearsed(site, "M1-L1-R1"))
    ledger, output = site.scratch("M1-L1-R1")
    refused(site, "differs from M1-L1's outside docs/", lambda: seal.open_look(
        look="M1-L1-R1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output, repo=site.work,
        clock=Clock(NOW + 7200)))


def test_a_second_look_after_a_void_first_look_reads_its_n_and_level_from_the_file(site):
    finished(site, "void")
    data = thresholds_file()
    n, derivation, audit = entry()                     # after a void first look: the part-2 spreads, n at least 40
    data["n"]["M1-L2"], data["derivation"]["M1-L2"], data["leak_audit"]["M1-L2"] = n, derivation, audit
    write_thresholds(site, data)
    site.commit("part 2 for the second look")
    site.push(NOW + 5000)
    line = completed(site, "M1-L2", NOW + 7200)
    fake = Fake(site)
    result = run(site, line, fake)["result"]
    assert result["alpha"] == 0.0025 and fake.context.alpha == 0.0025 and result["verdict"] == "supported"


def test_a_second_look_whose_n_is_not_the_first_looks_opens_against_the_first_looks_confirmation(site):
    """Correction 39: the confirmation file is the first look's, holding the first look's n; its checks are taken
    against the first look's freeze and entries, so a second look with another n is not blocked. Spreads of 0.03:
    n_M at 0.01 is 160 (C3, P2, W, P1: 155), at 0.0025 it is 200 (199)."""
    sigma = {c: 0.03 for c in thresholds.COMPARATORS}
    assert (thresholds.n_needed(sigma, 0.01), thresholds.n_needed(sigma, 0.0025)) == (160, 200)
    data = thresholds_file()
    data["n"]["M1-L1"], data["derivation"]["M1-L1"], data["leak_audit"]["M1-L1"] = entry(sigma, 160, 40)
    text = write_thresholds(site, data)
    site.write(confirmation.NAME, json.dumps(confirmation_file(text, n_m=160)))
    site.commit("part 2 with larger spreads")
    site.push(NOW - 4000)
    finished(site, "void")
    data["n"]["M1-L2"], data["derivation"]["M1-L2"], data["leak_audit"]["M1-L2"] = entry(sigma, 200, 40)
    write_thresholds(site, data)
    site.commit("part 2 for the second look")
    site.push(NOW + 5000)
    line = completed(site, "M1-L2", NOW + 7200)
    assert line["confirmation_sha256"] == site.lines()[0]["confirmation_sha256"]
    assert run(site, line, Fake(site))["result"]["alpha"] == 0.0025


def test_a_second_look_tests_the_same_frozen_mechanism(site):
    finished(site, "void")
    data = thresholds_file()
    n, derivation, audit = entry()
    data["n"]["M1-L2"], data["derivation"]["M1-L2"], data["leak_audit"]["M1-L2"] = n, derivation, audit
    write_thresholds(site, data)
    site.write("src/neuroscifi/mcs/plasticity.py", STAND_INS["src/neuroscifi/mcs/plasticity.py"] +
               "# changed between the looks\n")                  # still importing the registry (pinned.REQUIRED)
    site.commit("a new mechanism")
    site.push(NOW + 5000)
    ledger, output = site.scratch("M1-L2")
    refused(site, "the second look's freeze differs from M1-L1's in \\(src/neuroscifi/mcs/plasticity.py\\)",
            lambda: seal.open_look(look="M1-L2", mechanism="M1", note="x", rehearsal_ledger=ledger,
                                   rehearsal_output=output, repo=site.work, clock=Clock(NOW + 7200)))


def second_look_entries(site, first_output=None):
    """The thresholds file with M1-L2's entries: after a void first look the part-2 spreads; after an inconclusive
    one the spreads its output records, with that output named in evidence (EVALUATION_PLAN 10.1 check 5)."""
    data = thresholds_file()
    n, derivation, audit = entry()
    if first_output is not None:
        out = json.loads(first_output.read_text())
        path = "docs/quality/evidence/mcs_look_M1-L1_output.json"
        site.write(path, first_output.read_text())
        data["evidence"][path] = hashlib.sha256(first_output.read_bytes()).hexdigest()
        derivation["sigma"] = out["spreads"]
        n["B-mixed"] = max(thresholds.n_needed(out["spreads"], 0.0025), 40)
    data["n"]["M1-L2"], data["derivation"]["M1-L2"], data["leak_audit"]["M1-L2"] = n, derivation, audit
    write_thresholds(site, data)


STATS = "src/neuroscifi/acceptance/mcs/stats.py"


def second_freeze(site, monkeypatch, verdict, changes=(), repairs=(), differences=(), review=None, first=None):
    """The first look ended `verdict`; a second freeze that changes `changes` (paths outside docs/, a comment
    appended), names `repairs` and `differences` in the preregistration's blocks, commits the first rehearsal's
    ledger and output under docs/quality/evidence/, and (review not False) the review file of Correction 42 for the
    repaired paths, built here and then changed by `review` (a dict). Returns the first look's open line (`first`
    when the first look was already finished by the caller)."""
    first = first or finished(site, verdict)
    second_look_entries(site, site.tmp / "M1-L1.json" if verdict == "inconclusive" else None)
    monkeypatch.setattr(final, "running_differs", lambda prefix, recorded: [])   # as if this code were that freeze
    for rel in changes:
        path = site.work / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text((path.read_text() if path.exists() else "") + "\n# repaired after the first look\n")
    ledger, output = site.scratch("M1-L1")
    site.write("docs/quality/evidence/mcs_look_M1-L1_rehearsal.jsonl", ledger.read_text())
    site.write("docs/quality/evidence/mcs_look_M1-L1_rehearsal_output.json", output.read_text())
    site.write(seal.PREREGISTRATION_NAME, prereg(repairs, differences))
    site.commit("the second freeze")
    if repairs and review is not False:
        body = {"schema": final.REVIEW_SCHEMA, "look": "M1-L2", "first_freeze": first["freeze_commit"],
                "paths": list(repairs), "diff_sha256": final.repair_diff(site.work, first["freeze_commit"],
                                                                         git(site.work, "rev-parse", "HEAD"), repairs),
                "differences": list(differences), "reviewer": "a reviewer of another lane, independent of it",
                "statement": final.REVIEW_STATEMENT, "reviewed_at": "2026-12-01T09:00:00Z", **(review or {})}
        site.write(final.REVIEW_FILE.format("M1-L2"), json.dumps(body))
        site.commit("the repair's review")
    site.push(NOW + 5000)
    return first


def replayed(site, fake=None):
    """The second look's own rehearsal, then the replay of the first rehearsal into the same scratch ledger
    (PREREGISTRATION 11, Correction 42); returns the replay's output path."""
    ledger, _ = rehearsed(site, "M1-L2")
    out = site.tmp / "replay.json"
    out.unlink(missing_ok=True)
    final.rehearse("M1-L1", (fake or Fake(site)).harness(), mechanism="M1", ledger=ledger, out=out, repo=site.work,
                   clock=Clock(NOW + 6000), replay=True)
    return out


def open_second(site, replay_output=None):
    ledger, output = site.scratch("M1-L2")
    return lambda: seal.open_look(look="M1-L2", mechanism="M1", note="x", rehearsal_ledger=ledger,
                                  rehearsal_output=output, replay_output=replay_output, repo=site.work,
                                  clock=Clock(NOW + 7200))


@pytest.mark.parametrize("verdict, changes, repairs, words", [
    # after a void first look
    ("void", (STATS,), (), "differs from M1-L1's in \\(src/neuroscifi/acceptance/mcs/stats.py\\)"),
    ("void", ("src/neuroscifi/acceptance/mcs/seal.py",), (), "differs from M1-L1's in .*seal.py"),
    ("void", ("src/neuroscifi/acceptance/mcs/final.py",), (), "differs from M1-L1's in .*final.py"),
    ("void", ("tests/acceptance/test_mcs_extra.py",), (), "differs from M1-L1's in .*test_mcs_extra.py"),
    ("void", ("scripts/bench_mcs_streams.py",), (), "differs from M1-L1's in .*bench_mcs_streams.py"),
    ("void", (), (f"{seal.GENERATOR_NAME}/draws.py",), "names src/neuroscifi/acceptance/mcs/worlds/draws.py, which "
                                                       "may never change"),
    ("void", (), (final.RULE_NAME,), "names src/neuroscifi/acceptance/mcs/rule.py, which may never change"),
    ("void", (), ("src/neuroscifi/mcs/registry.py",), "names src/neuroscifi/mcs/registry.py, which may never change"),
    ("void", (), (STATS,), "name src/neuroscifi/acceptance/mcs/stats.py but it does not differ"),
    ("void", (final.RULE_NAME,), (), "a second look keeps the rule"),
    ("void", (f"{seal.GENERATOR_NAME}/draws.py",), (), "generator"),     # the leak audit's file, or the open line's
    # after an inconclusive first look
    ("inconclusive", (STATS,), (), "differs from M1-L1's in .*stats.py"),
    ("inconclusive", ("scripts/bench_mcs_streams.py",), (), "differs from M1-L1's in .*bench_mcs_streams.py"),
    ("inconclusive", (STATS,), (STATS,), "after an inconclusive first look nothing is repaired"),
])
def test_what_may_differ_at_a_second_look_is_decided_at_seal_open(site, monkeypatch, verdict, changes, repairs, words):
    """PREREGISTRATION 11, Correction 42 (the coordinator's table): refused at `seal open`, the ledger unchanged."""
    second_freeze(site, monkeypatch, verdict, changes, repairs, review=False)
    refused(site, words, open_second(site))


def test_a_changed_generator_is_refused_even_with_a_leak_audit_redone_on_it(site, monkeypatch):
    """The generator never changes after a first look (Correction 39): refused even when the leak audit's file was
    made again on the changed generator, so that its hashes are the new freeze's. Two rules refuse it: the generator
    compared with the first open line's, and the repair rule (a path under worlds/ is never named and never
    differs unnamed). The mutation pass's survivor F22 (the first rule removed) is equivalent because of the second."""
    finished(site, "void")
    monkeypatch.setattr(final, "running_differs", lambda prefix, recorded: [])
    path = site.work / seal.GENERATOR_NAME / "draws.py"
    path.write_text(path.read_text() + "\n# changed after the first look\n")
    changed = {p.relative_to(site.work).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
               for p in sorted((site.work / seal.GENERATOR_NAME).rglob("*.py"))}
    data = thresholds_file()
    n, derivation, audit = entry()
    data["n"]["M1-L2"], data["derivation"]["M1-L2"], data["leak_audit"]["M1-L2"] = n, derivation, audit
    files = audit_files(data)                                  # M1-L1's count as it was; M1-L2's on the new one
    rel = thresholds.LEAK_AUDIT_FILE.format("M1-L2")
    files[rel] = test_mcs_thresholds.audit_file("M1-L2", audit, {**n, **data["sizes"]}, changed)
    data["evidence"][rel] = hashlib.sha256(files[rel]).hexdigest()
    for rel, raw in files.items():
        site.write(rel, raw.decode())
    site.write(thresholds.NAME, json.dumps(data))
    site.commit("a changed generator, audited again")
    site.push(NOW + 5000)
    refused(site, "the generator is not changed|differs from M1-L1's in .*worlds/draws.py", open_second(site))


@pytest.mark.parametrize("verdict", ["void", "inconclusive"])
def test_a_second_look_whose_freeze_differs_only_in_documents_opens_with_an_empty_repair(site, monkeypatch, verdict):
    second_freeze(site, monkeypatch, verdict)
    line = completed(site, "M1-L2", NOW + 7200)
    assert line["repair"] == {} and "repair" not in site.lines()[0]


def test_a_named_repair_with_its_review_and_replay_opens_and_is_recorded(site, monkeypatch):
    """After a void: a file that judges a look (stats.py) repaired, named in the block, reviewed, and replayed on the
    first rehearsal's set with the same result; the open line records paths, diff, review and replay."""
    first = second_freeze(site, monkeypatch, "void", (STATS,), (STATS,))
    out = replayed(site)
    line = open_second(site, out)()
    review = (site.work / final.REVIEW_FILE.format("M1-L2")).read_bytes()
    replay = [json.loads(x) for x in site.scratch("M1-L2")[0].read_text().splitlines() if '"replay"' in x]
    assert [r["event"] for r in replay] == ["start", "valid", "result"]
    assert all(r["replay"] == first["rehearsal"]["digest"] and r["look"] == "M1-L1" for r in replay)
    assert line["repair"] == {"paths": [STATS], "diff_sha256": final.repair_diff(
        site.work, first["freeze_commit"], line["freeze_commit"], [STATS]),
        "review_sha256": hashlib.sha256(review).hexdigest(), "replay": replay[-1]["digest"]}
    # the replay drew the FIRST freeze's rehearsal set: its set digest is the first rehearsal's
    first_valid = json.loads(site.scratch("M1-L1")[0].read_text().splitlines()[1])
    assert replay[1]["set_digest"] == first_valid["set_digest"] and replay[1]["freeze_commit"] == line["freeze_commit"]


@pytest.mark.parametrize("review, words", [
    (False, "mcs_repair_review_M1-L2.json is not in the freeze"),
    ({"statement": "This repair changes little."}, "statement not as required"),
    ({"diff_sha256": "0" * 64}, "diff_sha256 not as required"),
    ({"paths": []}, "paths not as required"),
    ({"first_freeze": "0" * 40}, "first_freeze not as required"),
    ({"reviewer": " "}, "reviewer is blank"),
    ({"statement": "This repair changes nothing registered."}, "statement not as required"),    # Correction 42's
    ({"extra": 1}, "does not have exactly the keys"),
])
def test_a_repair_without_its_review_as_registered_is_refused(site, monkeypatch, review, words):
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,), review=review)
    refused(site, words, open_second(site))


def test_a_repair_without_a_replay_that_reproduces_the_first_rehearsal_is_refused(site, monkeypatch):
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,))
    rehearsed(site, "M1-L2")
    refused(site, "no replay of M1-L1's rehearsal that ran to a result at this freeze", open_second(site))
    fake = Fake(site)
    fake.differences_["W"] = lambda index: 0.015 + 0.0004 * (index % 11) ** 2 + 1e-12    # the repair moved W's figures
    out = replayed(site, fake)
    refused(site, "the replay does not reproduce the first rehearsal in conditions.G-W", open_second(site, out))


@pytest.mark.parametrize("field, value", [("n", {**SMALL, "B-mixed": 50}), ("pins", {"rule_sha256": "0" * 64})])
def test_a_replay_written_by_hand_with_other_pins_or_n_is_refused(site, monkeypatch, field, value):
    """The replay ran at this freeze (its pins) with the first look's n: a scratch ledger rewritten with consistent
    digests but another n or pins does not count."""
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,))
    out = replayed(site)
    ledger, _ = site.scratch("M1-L2")
    rows = [json.loads(x) for x in ledger.read_text().splitlines()]
    at = max(i for i, r in enumerate(rows) if r.get("replay") and r["event"] == "result")
    rows[at] = {**{k: v for k, v in rows[at].items() if k != "digest"}, field: value}
    rows[at]["digest"] = seal.line_digest(rows[at])
    ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    refused(site, "the replay did not run at this freeze with the first look's n", open_second(site, out))


NEVER = "which may never be named or is not a figure a replay is compared on"


@pytest.mark.parametrize("field, words", [
    ("set_digest", NEVER), ("verdict", NEVER), ("decided_by", NEVER), ("comparators.P1", NEVER),
    ("comparators.C3", NEVER), ("arm_digests.C1", NEVER), ("conditions.G-C1", NEVER),              # not a leaf
    ("conditions.G-C1.margin", NEVER), ("conditions.SP.kind", NEVER), ("controls.V1.direction", NEVER),
    ("admissibility.P1.FA.margin", NEVER), ("conditions.G-C1.unchanged", NEVER), ("admissibility.P1.FA", NEVER),
    ("admissibility.C3.FA.estimate", NEVER), ("spreads", NEVER), ("pins.rule_sha256", NEVER),
    ("output_sha256", NEVER), ("nonsense", NEVER),
    ("conditions.NOPE.estimate", "not a leaf of the first rehearsal's compared fields"),
    ("controls.NOPE.upper", "not a leaf of the first rehearsal's compared fields"),
    ("spreads.NOPE", "not a leaf of the first rehearsal's compared fields"),
])
def test_the_differences_block_names_only_existing_figures_that_may_move(site, monkeypatch, field, words):
    """PREREGISTRATION 11, Correction 43 (the review's MEDIUM): only the estimate or a bound of a condition, a control
    or an admissibility entry of P1, and a spread, each an exact leaf that exists in the first rehearsal."""
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,), (field,))
    refused(site, f"names {field}, {words}" if words == NEVER else f"names {field}, which is {words}",
            open_second(site))


W_BASE = DIFFERENCES["W"]


def moved_w(sign):
    """W's differences moved by 1e-4 (pass 8: 1e-12 was too small). The replay draws the first rehearsal's bootstrap
    resamples (same seed), so every resample's mean moves by the same amount; but a resample whose mean ties the
    estimate to the last bit can fall on the other side after a move of 1e-12, which moves a BCa bound by one order
    statistic (2.5e-7 here, the wrong way) for some freeze commits and not others; 1e-4 is far above that step."""
    return lambda index: W_BASE(index) + sign * 1e-4


@pytest.mark.parametrize("fields, change, ok", [
    # a condition of M1 towards failing it, by its own direction (a gain: "higher", so down)
    (("conditions.G-W.estimate", "conditions.G-W.lower", "conditions.G-W.upper", "spreads.W"),
     lambda f: f.differences_.update(W=moved_w(-1)), True),
    (("conditions.G-W.estimate", "conditions.G-W.lower", "conditions.G-W.upper", "spreads.W"),
     lambda f: f.differences_.update(W=moved_w(+1)), False),
    # a control towards failing it (V4-headroom: "higher", so down)
    (("controls.V4-headroom.estimate",), lambda f: f.controls_.update(
        {"V4-headroom": c("control", 0.019, 0.012, 0.03, 0.010)}), True),
    (("controls.V4-headroom.estimate",), lambda f: f.controls_.update(
        {"V4-headroom": c("control", 0.021, 0.012, 0.03, 0.010)}), False),
    # an admissibility entry of P1 towards meeting it (SP: "higher", so up)
    (("admissibility.P1.SP.estimate",), lambda f: f.p1.update(SP=c("non_inferiority", 0.0001, -0.001, 0.001,
                                                                    MARGINS["SP"])), True),
    (("admissibility.P1.SP.estimate",), lambda f: f.p1.update(SP=c("non_inferiority", -0.0001, -0.001, 0.001,
                                                                    MARGINS["SP"])), False),
])
def test_a_named_figure_may_move_only_in_the_direction_worse_for_m1(site, monkeypatch, fields, change, ok):
    """PREREGISTRATION 11, Correction 43: a named estimate or bound differs only towards failing a condition of M1 or
    a control, or towards meeting an admissibility entry of P1; a spread either way."""
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,), fields)
    fake = Fake(site)
    change(fake)
    out = replayed(site, fake)
    if ok:
        assert set(open_second(site, out)()["repair"]) == {"paths", "diff_sha256", "review_sha256", "replay"}
    else:
        refused(site, "which is not the direction worse for M1", open_second(site, out))


def test_a_valid_line_written_into_the_committed_baseline_is_refused(site, monkeypatch):
    """The review's MEDIUM (pass 6): a self-consistent valid line (digest computed again, the pinned set digest and
    arm digests, other controls) inserted before the pinned result line; the pinned output records the true one under
    `set`, so it is refused."""
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,))
    rel = "docs/quality/evidence/mcs_look_M1-L1_rehearsal.jsonl"
    rows = [json.loads(x) for x in (site.work / rel).read_text().splitlines()]
    at = max(i for i, r in enumerate(rows) if r["event"] == "result")
    true_valid = max(i for i, r in enumerate(rows[:at]) if r["event"] == "valid")
    forged = {**{k: v for k, v in rows[true_valid].items() if k != "digest"},
              "controls": {**rows[true_valid]["controls"], "V99": rows[true_valid]["controls"]["V4-C1"]}}
    forged["digest"] = seal.line_digest(forged)
    rows.insert(at, forged)
    site.write(rel, "".join(json.dumps(r) + "\n" for r in rows))
    site.commit("a valid line written into the first rehearsal")
    site.push(NOW + 5500)
    refused(site, "is not the one its pinned output records under `set`", open_second(site))


def test_a_first_open_lines_rehearsal_record_is_what_the_baseline_is_compared_with(site, monkeypatch):
    """The comparison with the first open line's pinned record (the reviewer's mutant R10): an altered tool's first
    open line whose record names other arm digests (all digests kept consistent) is refused at the second look."""
    first = finished(site, "void")
    rows = site.lines()
    bent = {**{k: v for k, v in first.items() if k != "digest"},
            "rehearsal": {**first["rehearsal"], "arm_digests": {**first["rehearsal"]["arm_digests"], "C1": "0" * 64}}}
    bent["digest"] = seal.line_digest(bent)
    out = []
    for r in rows:
        if r.get("digest") == first["digest"]:
            r = bent
        elif r.get("opens") == first["digest"]:
            r = {**{k: v for k, v in r.items() if k != "digest"}, "opens": bent["digest"]}
            r["digest"] = seal.line_digest(r)
        out.append(r)
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in out))
    site.commit("the first open line as an altered tool wrote it", seal.LEDGER_NAME)
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,), first=bent)
    refused(site, "not the one the first open line pinned", open_second(site))


def test_a_rehearsal_stopped_after_its_valid_line_is_a_void_at_the_freeze(site):
    """The coordinator's ruling on Correction 43 (pass 6): a start line with no result and no void line after it is
    an unfinished rehearsal, whatever else follows; a good run after it does not clear it."""
    ledger, output = rehearsed(site)
    rows = [json.loads(x) for x in ledger.read_text().splitlines()]
    start, valid = rows[0], rows[1]
    ledger.write_text("".join(json.dumps(r) + "\n" for r in [start, valid] + rows))   # killed after its valid line
    refused(site, "ended void on \\['interrupted'\\]", lambda: seal.open_look(
        look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output, repo=site.work,
        clock=Clock(NOW)))


def earlier_of(direction="higher"):
    """A first rehearsal as replay_moves reads it: one condition G (a gain), its JSON form."""
    return ({"controls": {}, "admissibility": {"P1": {}}},
            {"conditions": {"G": {"kind": "gain", "direction": direction, "margin": 0.005}}}, {})


@pytest.mark.parametrize("leaf, old, new, ok", [
    ("lower", 0.01, None, True),            # a lower bound to -infinity: towards failing a gain
    ("lower", None, 0.01, False),           # from -infinity up: in M1's favour (the reviewer's mutant R03)
    ("upper", 0.03, None, False),           # an upper bound to +infinity: in M1's favour
    ("upper", None, 0.03, True),
    ("estimate", 0.02, 0.019, True),
    ("estimate", 0.02, 0.020000000000000004, False),                # one ulp in M1's favour
])
def test_a_named_bound_moving_to_or_from_null_is_judged_as_infinite(leaf, old, new, ok):
    """Correction 43, with null (an infinite bound) on one side: a null lower bound is -infinity, a null upper
    bound +infinity."""
    name = f"conditions.G.{leaf}"
    call = lambda: final.replay_moves({name: old}, {name: new}, (name,), earlier_of())   # noqa: E731
    if ok:
        call()
    else:
        with pytest.raises(seal.Refused, match="not the direction worse for M1"):
            call()


def test_a_move_to_no_bound_brings_a_field_that_can_never_be_named():
    """A condition that comes to have no bound gains `no_bound` (rule.encode): a leaf present on one side only,
    which no block may name, so the replay is refused even when its estimate and bounds are named."""
    old = {"conditions.G.estimate": 0.02, "conditions.G.lower": 0.01, "conditions.G.upper": 0.03}
    new = {"conditions.G.estimate": None, "conditions.G.lower": None, "conditions.G.upper": None,
           "conditions.G.no_bound": True}
    assert not final.nameable("conditions.G.no_bound")
    with pytest.raises(seal.Refused, match="does not reproduce the first rehearsal in conditions.G.no_bound"):
        final.replay_moves(old, new, tuple(old), earlier_of())


def test_a_path_that_looks_like_a_pathspec_is_read_literally(site):
    """A file named like git's pathspec magic (":(exclude)f") is read as that file (--literal-pathspecs), so its
    mode and blob enter the difference's hash."""
    older = git(site.work, "rev-parse", "HEAD")
    site.write(":(exclude)f", "f\n")
    site.commit("a file named like a pathspec")
    newer = git(site.work, "rev-parse", "HEAD")
    assert final._moved(site.work, older, newer) == [":(exclude)f"]
    assert final._entry(site.work, newer, ":(exclude)f") == ["100644", hashlib.sha256(b"f\n").hexdigest()]


def test_a_replay_whose_output_does_not_record_its_valid_line_is_refused(site, monkeypatch):
    """The replay's valid line is the one its output records under `set` (a valid line written into the scratch
    ledger, digest computed again, does not count)."""
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,))
    out = replayed(site)
    ledger, _ = site.scratch("M1-L2")
    rows = [json.loads(x) for x in ledger.read_text().splitlines()]
    at = max(i for i, r in enumerate(rows) if r.get("replay") and r["event"] == "result")
    forged = {**{k: v for k, v in rows[at - 1].items() if k != "digest"}, "reruns": [{"arm": "C1", "instance": "x",
                                                                                      "error": "x"}]}
    forged["digest"] = seal.line_digest(forged)
    rows.insert(at, forged)
    ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    refused(site, "the replay's output does not record its valid line under `set`", open_second(site, out))


def test_a_path_that_is_not_utf_8_is_refused_not_a_crash(site):
    """The review's LOW (pass 6): a file name that is not valid UTF-8 may not differ between the freezes."""
    older = git(site.work, "rev-parse", "HEAD")
    fd = os.open(os.fsencode(str(site.work / "docs")) + b"/caf\xe9.md", os.O_WRONLY | os.O_CREAT, 0o644)
    os.write(fd, b"a document\n")
    os.close(fd)
    site.commit("a file name that is not UTF-8")
    with pytest.raises(seal.Refused, match="not valid UTF-8"):
        final._moved(site.work, older, git(site.work, "rev-parse", "HEAD"))


@pytest.mark.parametrize("which", ["result", "valid"])
def test_a_first_rehearsal_committed_altered_with_its_digest_field_kept_is_refused(site, monkeypatch, which):
    """The review's MEDIUM: the committed first rehearsal is found by its digest computed again, its valid line
    intact, and both as the first open line pinned them."""
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,))
    rel = "docs/quality/evidence/mcs_look_M1-L1_rehearsal.jsonl"
    rows = [json.loads(x) for x in (site.work / rel).read_text().splitlines()]
    at = max(i for i, r in enumerate(rows) if r["event"] == which)
    if which == "result":
        rows[at]["conditions"]["SP"]["estimate"] = 0.5                     # the digest field left as pinned
    else:
        rows[at]["controls"]["V99"] = rows[at]["controls"].get("V99", {})
    site.write(rel, "".join(json.dumps(r) + "\n" for r in rows))
    site.commit("a first rehearsal rewritten")
    site.push(NOW + 5500)
    refused(site, "intact", open_second(site))


@pytest.mark.parametrize("source, words", [
    (STATS, "differs from M1-L1's in \\(src/neuroscifi/acceptance/mcs/stats.py\\)"),        # renamed into docs/
    (f"{seal.GENERATOR_NAME}/controls.py", "generator"),
])
def test_a_file_renamed_into_docs_is_a_deletion_that_must_be_named(site, monkeypatch, source, words):
    """The review's MEDIUM (Correction 43): paths are listed without rename detection, so `git mv x docs/...` is the
    deletion of x, which must be named (and a generator file can never be)."""
    finished(site, "void")
    second_look_entries(site)
    monkeypatch.setattr(final, "running_differs", lambda prefix, recorded: [])
    git(site.work, "mv", source, "docs/" + source.rsplit("/", 1)[1])
    site.commit("a file moved into docs/")
    site.push(NOW + 5000)
    assert source in final._moved(site.work, site.lines()[0]["freeze_commit"], git(site.work, "rev-parse", "HEAD"))
    refused(site, words, open_second(site))


def test_a_replication_whose_freeze_renamed_a_file_into_docs_is_refused(site, monkeypatch):
    finished(site, "supported")
    monkeypatch.setattr(final, "running_differs", lambda prefix, recorded: [])
    git(site.work, "mv", STATS, "docs/stats.py")
    site.commit("stats.py moved into docs/")
    site.push(NOW + 3600)
    refused(site, "the replication's freeze differs from M1-L1's outside docs/ \\(src/neuroscifi/acceptance/mcs/"
                  "stats.py\\)", lambda: rehearsed(site, "M1-L1-R1"))


@pytest.mark.parametrize("where", ["docs/link.md", STATS])
def test_a_differing_entry_that_is_not_a_regular_file_is_refused(site, monkeypatch, where):
    """Correction 43: a symlink (or a submodule) that differs is refused; under docs/ too (the stricter reading)."""
    finished(site, "void")
    second_look_entries(site)
    monkeypatch.setattr(final, "running_differs", lambda prefix, recorded: [])
    target = site.work / where
    target.unlink(missing_ok=True)
    target.symlink_to("README.md")
    site.write(seal.PREREGISTRATION_NAME, prereg((where,) if where == STATS else ()))
    site.commit("a symlink")
    site.push(NOW + 5000)
    refused(site, f"{where} differs between the freezes and is not a regular file \\(mode 120000\\)",
            open_second(site))


def test_a_submodule_that_differs_is_listed_and_refused_even_when_git_is_told_to_ignore_submodules(site, monkeypatch,
                                                                                                   tmp_path):
    """Correction 43: --ignore-submodules=none, so a configuration that ignores submodules does not hide one; and
    a differing entry that is a submodule is refused."""
    older = git(site.work, "rev-parse", "HEAD")
    git(site.work, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},docs/sub")
    git(site.work, "commit", "-q", "-m", "a submodule under docs/")
    config = tmp_path / ".gitconfig"
    config.write_text("[diff]\n\tignoreSubmodules = all\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    with pytest.raises(seal.Refused, match="docs/sub differs between the freezes and is not a regular file "
                                           "\\(mode 160000\\)"):
        final._moved(site.work, older, git(site.work, "rev-parse", "HEAD"))


def test_the_difference_hash_is_of_modes_and_blobs_not_of_a_diffs_text(site):
    """Correction 43: diff_sha256 is the SHA-256 of the canonical JSON of [path, [mode, SHA-256 of the blob] at the
    first freeze, the same at the new freeze], computed here by hand; a change of mode alone is a difference; an
    absent side is null."""
    older = git(site.work, "rev-parse", "HEAD")
    body = (site.work / STATS).read_bytes()
    (site.work / STATS).chmod(0o755)
    site.write("scripts/bench_mcs_new.py", "# new\n")
    site.commit("a mode change and a new file")
    newer = git(site.work, "rev-parse", "HEAD")
    sha = hashlib.sha256(body).hexdigest()
    want = [["scripts/bench_mcs_new.py", None, ["100644", hashlib.sha256(b"# new\n").hexdigest()]],
            [STATS, ["100644", sha], ["100755", sha]]]
    expected = hashlib.sha256(json.dumps(want, separators=(",", ":"), sort_keys=True).encode()).hexdigest()
    assert final.repair_diff(site.work, older, newer, [STATS, "scripts/bench_mcs_new.py"]) == expected
    assert final._moved(site.work, older, newer) == ["scripts/bench_mcs_new.py", STATS]


def test_the_difference_hash_and_the_moved_paths_do_not_depend_on_the_git_configuration(site, monkeypatch, tmp_path):
    """The review's MEDIUM: the same hash and the same moved paths under a hostile configuration (more context, the
    histogram algorithm, copy detection, unquoted paths, an external diff driver and a text conversion)."""
    first = second_freeze(site, monkeypatch, "void", (STATS,), (STATS,))
    head = git(site.work, "rev-parse", "HEAD")
    plain = (final.repair_diff(site.work, first["freeze_commit"], head, [STATS]),
             final._moved(site.work, first["freeze_commit"], head))
    attributes = tmp_path / "attributes"
    attributes.write_text("* diff=hostile\n")
    config = tmp_path / "home" / ".gitconfig"
    config.parent.mkdir()
    config.write_text("[diff]\n\tcontext = 9\n\talgorithm = histogram\n\trenames = copies\n\texternal = /bin/echo\n"
                      "[diff \"hostile\"]\n\ttextconv = tr a-z A-Z\n"
                      f"[core]\n\tquotepath = false\n\tattributesFile = {attributes}\n")
    monkeypatch.setenv("HOME", str(config.parent))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    assert seal._git(site.work, "config", "diff.algorithm").stdout.strip() == b"histogram"
    assert (final.repair_diff(site.work, first["freeze_commit"], head, [STATS]),
            final._moved(site.work, first["freeze_commit"], head)) == plain


def test_a_first_look_open_line_with_another_generator_record_is_refused_at_the_second_look(site, monkeypatch):
    """The generator compared with the FIRST open line's record (Correction 39): an altered tool's first open line
    that records another generator than its freeze's (digests kept consistent) is caught only by that comparison,
    since nothing under worlds/ differs between the freezes. This kills the pass-4 survivor F22."""
    first = finished(site, "void")
    rows = site.lines()
    bent = {**{k: v for k, v in first.items() if k != "digest"},
            "generator": dict(list(first["generator"].items())[1:])}
    bent["digest"] = seal.line_digest(bent)
    out = []
    for r in rows:
        if r.get("digest") == first["digest"]:
            r = bent
        elif r.get("opens") == first["digest"]:
            r = {**{k: v for k, v in r.items() if k != "digest"}, "opens": bent["digest"]}
            r["digest"] = seal.line_digest(r)
        out.append(r)
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in out))
    site.commit("the first open line as an altered tool wrote it", seal.LEDGER_NAME)
    second_look_entries(site)
    site.commit("part 2 for the second look")
    site.push(NOW + 5000)
    refused(site, "the generator is not changed", open_second(site))


def test_the_look_refuses_an_open_line_whose_repair_is_not_the_freezes(site, monkeypatch):
    """An open line written by an altered tool with another `repair` (here: a repair recorded where nothing outside
    docs/ differs), pushed and completed in time: the look computes the repair again and refuses."""
    second_freeze(site, monkeypatch, "void")
    real = final.admit

    def altered(*args, **kw):
        out = real(*args, **kw)
        return {**out, "repair": {"paths": [STATS], "diff_sha256": "0" * 64, "review_sha256": "0" * 64}} \
            if out["repair"] is not None and kw.get("rehearsal") else out
    monkeypatch.setattr(final, "admit", altered)
    line = completed(site, "M1-L2", NOW + 7200)
    monkeypatch.setattr(final, "admit", real)
    assert line["repair"]["paths"] == [STATS]
    fake = Fake(site)
    refused(site, "the open line's repair is not the freeze's", lambda: run(site, line, fake), fake)


def test_a_replay_only_follows_a_void_first_look_and_comes_before_the_second_open_line(site, monkeypatch):
    second_freeze(site, monkeypatch, "inconclusive")
    ledger, _ = site.scratch("M1-L2")
    with pytest.raises(seal.Refused, match="a replay follows a void first look"):
        final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger, out=site.tmp / "r.json",
                       repo=site.work, clock=Clock(NOW + 6000), replay=True)


def test_a_replay_with_nothing_repaired_is_refused(site, monkeypatch):
    second_freeze(site, monkeypatch, "void")
    ledger, _ = site.scratch("M1-L2")
    with pytest.raises(seal.Refused, match="no repair, so no replay"):
        final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger, out=site.tmp / "r.json",
                       repo=site.work, clock=Clock(NOW + 6000), replay=True)


def test_the_look_runs_the_thresholds_checks_again_on_the_ledger_before_its_open_line(site):
    first = finished(site, "void")
    data = thresholds_file()
    n, derivation, audit = entry()
    data["n"]["M1-L2"], data["derivation"]["M1-L2"], data["leak_audit"]["M1-L2"] = n, derivation, audit
    write_thresholds(site, data)
    site.commit("part 2 for the second look")
    site.push(NOW + 5000)
    line = completed(site, "M1-L2", NOW + 7200)
    rows = site.lines()
    at = next(i for i, r in enumerate(rows) if r.get("event") == "result" and r.get("opens") == first["digest"])
    rows[at]["verdict"] = "inconclusive"               # the first look's result rewritten after the second opened
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    fake = Fake(site)
    refused(site, "altered after it was written", lambda: run(site, line, fake), fake)


# ---- refusals --------------------------------------------------------------------------------------------------------

def test_a_finished_look_is_not_repeated(site):
    line = completed(site)
    run(site, line, Fake(site))
    site.out.unlink()
    fake = Fake(site)
    refused(site, "already has a valid, void or result line", lambda: run(site, line, fake), fake)


def test_a_look_with_a_valid_line_and_no_result_is_not_repeated_but_may_be_abandoned(site):
    line = completed(site)
    fake = Fake(site)

    def crash(context, runs):                         # the process is killed while the candidate is scored
        raise KeyboardInterrupt
    fake.conditions = crash
    with pytest.raises(KeyboardInterrupt):
        run(site, line, fake)
    assert [e["event"] for e in site.lines()] == ["open", "complete", "valid"] and not site.out.exists()
    fake = Fake(site)
    refused(site, "already has a valid", lambda: run(site, line, fake), fake)
    end = seal.abandon_look(line["digest"], note="killed while scoring", repo=site.work, clock=Clock(NOW))
    assert end["event"] == "abandon" and "output_sha256" not in end


@pytest.mark.parametrize("change, words", [
    ("missing", "no open line with digest"),
    ("abandoned", "was abandoned"),
    ("not completed", "is not completed"),
    ("open altered", "altered after it was written"),
    ("complete altered", "altered after it was written"),
    ("seed altered", "recorded seed"),
])
def test_a_tampered_or_unfinished_ledger_is_refused(site, change, words):
    if change in ("abandoned", "not completed"):
        line = opened(site)
        if change == "abandoned":
            seal.abandon_look(line["digest"], note="no witness", repo=site.work, clock=Clock(NOW))
    else:
        line = completed(site)
    rows = site.lines()
    if change == "open altered":
        rows[0]["note"] = "another reason"
    elif change == "complete altered":
        rows[1]["randomness"] = "1" * 64
    elif change == "seed altered":
        rows[1]["randomness"] = "1" * 64
        rows[1]["digest"] = seal.line_digest(rows[1])
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    digest = "0" * 64 if change == "missing" else line["digest"]
    fake = Fake(site)
    refused(site, words, lambda: final.look(digest, fake.harness(), out=site.out, repo=site.work,
                                            clock=Clock(NOW + 7200)), fake)


def test_the_ledger_changed_during_the_look_is_refused_before_the_candidate(site):
    line = completed(site)
    fake = Fake(site)
    real = fake.controls

    def controls(context, runs):
        with site.ledger.open("a") as fh:          # a line for this look written by someone else meanwhile
            fh.write(json.dumps({"event": "valid", "opens": line["digest"]}) + "\n")
        return real(context, runs)
    fake.controls = controls
    with pytest.raises(seal.Refused, match="the ledger changed during the look"):
        run(site, line, fake)
    assert fake.candidate_calls() == []


def test_refusals_about_the_tree_numpy_the_code_the_time_and_the_output(site, monkeypatch):
    line = completed(site)
    fake = Fake(site)
    refused(site, "more than 7 days past its round",
            lambda: run(site, line, fake, clock=Clock(seal.round_time(line["round"]) + final.ABANDON_AFTER + 1)), fake)
    (site.work / "scratch.txt").write_text("x")
    refused(site, "uncommitted changes", lambda: run(site, line, fake), fake)
    (site.work / "scratch.txt").unlink()
    with monkeypatch.context() as m:
        m.setattr(seal.np, "__version__", "1.26.4")
        refused(site, "numpy is 1.26.4 here", lambda: run(site, line, fake), fake)
    with monkeypatch.context() as m:
        m.setattr(final, "SOURCE", site.tmp / "elsewhere")
        (site.tmp / "elsewhere").mkdir()
        refused(site, "measurement code running here is not the freeze's", lambda: run(site, line, fake), fake)
    refused(site, "inside the checkout", lambda: run(site, line, fake, out=site.work / "look.json"), fake)
    site.out.write_text("an earlier output")
    with pytest.raises(seal.Refused, match="already exists"):
        run(site, line, fake)
    site.out.unlink()


def test_past_the_7_day_limit_before_the_result_line_the_look_is_abandoned_and_its_output_kept(site):
    line = completed(site)
    fake = Fake(site)
    clock = Clock(seal.round_time(line["round"]) + 600)

    def late(context, runs):                          # the candidate took so long that the limit passed
        clock.t = seal.round_time(line["round"]) + final.ABANDON_AFTER + 1
        return dict(MET)
    fake.conditions = late
    done = final.look(line["digest"], fake.harness(), out=site.out, repo=site.work, clock=clock)
    assert [e["event"] for e in site.lines()] == ["open", "complete", "valid", "abandon"]
    end = site.lines()[-1]
    assert done["result"] is None and done["abandon"] == end
    assert end["output_sha256"] == hashlib.sha256(site.out.read_bytes()).hexdigest()
    assert json.loads(site.out.read_text())["verdict"]["verdict"] == "supported"


@pytest.mark.parametrize("change, words", [
    ({"expected": {"SP": "non_inferiority"}}, "not a preregistered set"),
    ({"expected": {k: v for k, v in EXPECTED.items() if k != "I1"}}, "ablation is the comparator"),
    ({"expected": {**EXPECTED, "G-A1": {"kind": "gain", "against": "A1"}}}, "not a preregistered set"),
    ({"expected": {**EXPECTED, "X": {"kind": "control"}}}, "not a preregistered set"),
    ({"expected": {**EXPECTED, "ZZ": "budget"}}, "no margin in the thresholds file"),
    ({"run_arm": None}, "not callable"),
    ({"differences": None}, "not callable"),
    ({"identity": None}, "not callable"),
    ({"expected": {k: v for k, v in EXPECTED.items() if k != "ID"}}, "lack ID, the exact condition of Correction 42"),
    ({"expected": {**EXPECTED, "ID": {"kind": "zero_tolerance", "against": "C1"}}}, "lack ID"),
])
def test_a_harness_that_is_not_as_described_is_refused(site, change, words):
    line = completed(site)
    fake = Fake(site)
    harness = final.Harness(**{"run_arm": fake.run_arm, "controls": fake.controls, "admissibility": fake.admissibility,
                               "conditions": fake.conditions, "differences": fake.differences,
                               "identity": fake.identity, "expected": EXPECTED,
                               "control_names": final.REGISTERED_CONTROLS + final.REHEARSAL_CONTROLS, **change})
    refused(site, words, lambda: final.look(line["digest"], harness, out=site.out, repo=site.work,
                                            clock=Clock(NOW + 7200)), fake)


# ---- the rehearsal ---------------------------------------------------------------------------------------------------

def test_the_rehearsal_runs_the_whole_look_on_the_public_rehearsal_seed_into_a_scratch_ledger(site, tmp_path):
    fake = Fake(site)
    scratch = tmp_path / "scratch" / "rehearsal.jsonl"
    scratch.parent.mkdir()
    with pytest.raises(seal.Refused, match="scratch ledger outside the checkout"):
        final.rehearse("M1-L1", fake.harness(), mechanism="M1", ledger=site.ledger, out=site.out, repo=site.work,
                       clock=Clock(NOW))
    done = final.rehearse("M1-L1", fake.harness(), mechanism="M1", ledger=scratch, out=site.out, repo=site.work,
                          clock=Clock(NOW))
    start, valid, result = [json.loads(x) for x in scratch.read_text().splitlines()]
    assert start["event"] == "start" and start["rehearsal"] is True and start["look"] == "M1-L1"   # Correction 43
    assert valid["event"] == "valid" and valid["rehearsal"] is True and valid["opens"] is None
    assert result["verdict"] == "supported" and result["rehearsal"] is True and result == done["result"]
    assert result["n"] == SMALL and not site.ledger.exists() and fake.candidate_calls()
    assert valid["freeze_commit"] == result["freeze_commit"] == git(site.work, "rev-parse", "HEAD")   # Correction 40
    assert fake.context.rehearsal and thaw(fake.context.thresholds) == thresholds_file()
    assert all(w.truth["domain"] == "public" and "rehearsal" in w.truth["tag"] for w in fake.context.worlds.values())
    with pytest.raises(seal.Refused, match="not a preregistered look name"):
        final.rehearse("M1-L9", fake.harness(), mechanism="M1", ledger=scratch, out=tmp_path / "other.json",
                       repo=site.work, clock=Clock(NOW))
    with pytest.raises(seal.Refused, match="M1-L2 follows M1-L1, which has no open line"):
        final.rehearse("M1-L2", fake.harness(), mechanism="M1", ledger=scratch, out=tmp_path / "other.json",
                       repo=site.work, clock=Clock(NOW))


# The one exception (EVALUATION_PLAN 11: driver_b.py is "the only code that talks to the system under test"): the
# package's own driver_b.py, and in it only imports inside a function body, which run in the arm's child after its
# audit hook is installed. A product import at its module level, or in any other file, is outside the boundary.
def _product_imports(root, package: str) -> set:
    """{(file, absolute module, name)} of every import of a product module made by the .py files under root (a package
    named `package`), but for the exempt ones: imports_of, the one rule test_mcs_stats reads too."""
    return {(f, m, n) for f, m, n, exempt in imports_of(root, package) if product(m) and not exempt}


NO_SESSION = "has no src/neuroscifi/mcs/session.py, the module part \\(a\\) is derived from .*: commit it, then rehearse"

# Why no freeze is possible at HEAD today (docs/mcs/KNOWN_LIMITATIONS.md 10.2, "No freeze is possible today"): product
# files in the import closure of neuroscifi.mcs.session import in ways the static walk (pinned.closure) refuses, so
# the derivation of part (a) is refused naming each site as "file:line: what". The pin is each site as
# (file, what it does), once per site: a new site (even one more of the same kind in the same file), a site gone, or a
# site whose kind changed fails derived_at, while an unrelated edit that only moves a site to another line does not.
# The line at HEAD on 2026-12-03 is in the comment, for the reader; derived_at's failure names the lines it found.
# Two blind spots: a site swapped for another of the same kind in the same file, and two same-kind calls on one line
# (pinned.closure's refusal itself names that line once).
# Once every site is fixed, the one edit is: BLOCKED_AT_HEAD = () and the two documents (UPDATE); the HEAD tests then
# check the derived list itself.
BLOCKED_AT_HEAD = (
    ("src/neuroscifi/archive.py", "imports neuroscifi.vendor_tufazip.arithmetic_coder through the namespace package "
                                  "neuroscifi.vendor_tufazip (a directory with no __init__.py), which part (a) refuses"),
    # :18
    ("src/neuroscifi/artifacts/adapters/__init__.py", "calls find_spec with a name that is not a literal"),       # :57
    ("src/neuroscifi/artifacts/adapters/__init__.py", "imports importlib.metadata.entry_points, which imports a "
                                                      "module named by a string"),                                # :112
    ("src/neuroscifi/artifacts/adapters/__init__.py", "reaches importlib.metadata.entry_points, which imports a "
                                                      "module named by a string"),                                # :113
    ("src/neuroscifi/artifacts/adapters/_b1.py", "calls import_module with a name that is not a literal"),        # :16
    ("src/neuroscifi/artifacts/adapters/_b2.py", "calls import_module with a name that is not a literal"),        # :27
    ("src/neuroscifi/artifacts/make/__init__.py", "calls find_spec with a name that is not a literal"),           # :34
    ("src/neuroscifi/instance/cli.py", "calls import_module with a name that is not a literal"),                 # :425
)
# pinned.closure's refusal, whole: the sites are "file:line: what", joined by "; ".
UNFOLLOWABLE = ("the freeze imports by a name that is not a literal \\(or in a way the static walk cannot follow\\) in "
                "the closure of neuroscifi\\.mcs\\.session, so its pinned files cannot be derived \\(the critic's "
                "ruling Q31\\): (.*)\\. Make each import a literal import statement of a product module, then freeze "
                "again\\.")
UPDATE = ("Update BLOCKED_AT_HEAD in tests/acceptance/test_mcs_final.py to the sites the refusal names (to () once it "
          "names none: the HEAD tests then check the derived list), and with it the two documents that state it: "
          "docs/mcs/KNOWN_LIMITATIONS.md 10.2 (No freeze is possible today) and docs/mcs/README.md (State at the "
          "merge).")


def test_only_the_drivers_function_bodies_may_import_the_product(tmp_path):
    """The exception is as narrow as it is stated: a planted second file with driver_b.py's import is found; so is
    the same import at driver_b.py's module level, in a class body at its module level, in a driver_b.py of a
    subpackage, or in a file whose name differs from driver_b.py only in case; a function body's import of a module
    that is not the product is not exempt from test_mcs_stats's rule."""
    line = "from neuroscifi.instance import beliefs, evidence, executive, imagine, store\n"
    inside = f"class Individual:\n    def __init__(self):\n        {line}"
    (tmp_path / "sub").mkdir()
    for rel, text in ((DRIVER, inside), ("other.py", inside), ("sub/" + DRIVER, inside), ("Driver_B.py", inside)):
        (tmp_path / rel).write_text(text)
    found = _product_imports(tmp_path, PACKAGE)
    assert {f for f, *_ in found} == {"other.py", "sub/driver_b.py", "Driver_B.py"}
    (tmp_path / DRIVER).write_text(line + inside)
    assert ("driver_b.py", "neuroscifi.instance", "beliefs") in _product_imports(tmp_path, PACKAGE)
    (tmp_path / DRIVER).write_text(f"class Individual:\n    {line}" + inside)
    assert ("driver_b.py", "neuroscifi.instance", "beliefs") in _product_imports(tmp_path, PACKAGE)
    (tmp_path / DRIVER).write_text(f"async def run():\n    {line}")
    assert not [f for f, *_ in _product_imports(tmp_path, PACKAGE) if f == DRIVER]
    (tmp_path / DRIVER).write_text("def f():\n    import urllib.request\n    from ... import instance\n")
    assert [x for x in imports_of(tmp_path, PACKAGE) if x[0] == DRIVER] == [
        (DRIVER, "urllib.request", None, False), (DRIVER, "neuroscifi", "instance", True)]


def test_the_measurement_package_loads_only_the_registered_product_modules_when_imported():
    """The review's M3: the source scans see import statements only. Run here: a fresh child started as an arm starts
    (pinned.command, pinned.environment), the checkout's src/ first on its path, imports every top-level module of the
    measurement package (driver_b.py included where the tree has it); the product modules then in sys.modules are exactly the package roots,
    the contracts and the pinned registry (thresholds.py's import), each from the checkout's tree."""
    import site as site_
    code = ("import importlib, json, sys\nargs = json.loads(sys.argv[1])\nsys.path.insert(0, args['src'])\n"
            "sys.path.extend(args['site'])\n[importlib.import_module(m) for m in args['modules']]\n"
            "print(json.dumps(sorted([n, getattr(m, '__file__', None)] for n, m in sys.modules.items())))\n")
    modules = sorted(PACKAGE if p.stem == "__init__" else f"{PACKAGE}.{p.stem}"
                     for p in (final.SOURCE / final.HARNESS_NAME).glob("*.py"))
    # every top-level module the package has in this tree: the tool's own, and the harness's (driver_b.py among them)
    # from the commit that adds it
    assert {f"{PACKAGE}.final", f"{PACKAGE}.pinned", f"{PACKAGE}.seal", f"{PACKAGE}.thresholds"} <= set(modules)
    with tempfile.TemporaryDirectory(prefix="mcs-boundary-") as tmp:
        args = json.dumps({"src": str(final.SOURCE / "src"), "modules": modules,
                           "site": [p for p in site_.getsitepackages() if os.path.isdir(p)]})
        run_ = subprocess.run(pinned.command(Path(tmp), "-c", code, args), env=pinned.environment(Path(tmp)),
                              cwd=tmp, capture_output=True, text=True, timeout=600)
    assert run_.returncode == 0, run_.stderr[-2000:]
    loaded = {n: f for n, f in json.loads(run_.stdout) if product(n)}
    assert {n: Path(f).relative_to(final.SOURCE).as_posix() for n, f in loaded.items()} == {
        "neuroscifi": "src/neuroscifi/__init__.py", "neuroscifi.mcs": "src/neuroscifi/mcs/__init__.py",
        "neuroscifi.mcs.contracts": "src/neuroscifi/mcs/contracts.py",
        "neuroscifi.mcs.registry": "src/neuroscifi/mcs/registry.py"}


def test_the_measurement_package_reaches_the_product_only_through_the_pinned_registry_and_one_way(product_repo):
    """The coordinator's note: the one import from measurement code into the product package is
    thresholds.py's `from ...mcs import registry` (the grid and the variants), beside the driver's imports inside its
    function bodies (DRIVER, pass 10); registry.py is a pinned product file;
    and no module of src/neuroscifi/mcs imports the measurement package (the boundary is one-way).

    "registry.py is a pinned product file" is checked on the list derived at HEAD once there is one. Today there is
    none: the derivation of part (a) at HEAD is refused (the documented limitation "No freeze is possible today",
    docs/mcs/KNOWN_LIMITATIONS.md 10.2), and the test asserts that state with exactly the pinned sites
    (BLOCKED_AT_HEAD). Once the product lines are fixed, the one edit is to empty BLOCKED_AT_HEAD and update the two
    documents (UPDATE); this test then asserts the "derived" state and that the list holds
    src/neuroscifi/mcs/registry.py with its blob's hash at HEAD. Asserted in both states: a derivation that succeeds
    must hold registry.py (pinned.REQUIRED, refused otherwise), and on the stand-ins, whose closure is clean, the
    derived list holds registry.py with its blob's hash."""
    found = _product_imports(final.SOURCE / final.HARNESS_NAME, PACKAGE)
    assert found == REGISTERED
    registry, head = "src/neuroscifi/mcs/registry.py", git(final.SOURCE, "rev-parse", "HEAD")
    state, files = derived_at(final.SOURCE, head, BLOCKED_AT_HEAD)
    expected = "blocked" if BLOCKED_AT_HEAD else "derived"
    assert state == expected, f"HEAD is in the state {state!r}, not {expected!r}. {UPDATE}"
    if state == "derived":
        assert files[registry] == hashlib.sha256(subprocess.run(["git", "show", f"{head}:{registry}"], cwd=final.SOURCE,
                                                                check=True, capture_output=True).stdout).hexdigest()
    assert registry in pinned.REQUIRED
    state, files = derived_at(product_repo.repo, product_repo())
    assert state == "derived" and files[registry] == hashlib.sha256(STAND_INS[registry].encode()).hexdigest()
    import ast
    back = []
    for path in sorted((final.SOURCE / "src/neuroscifi/mcs").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, (ast.Import, ast.ImportFrom)) and "acceptance" in " ".join(
                    [getattr(node, "module", None) or ""] + [a.name for a in node.names]):
                back.append(path.name)
    assert back == []


# ---- the pinned product files, derived (Correction 45) -----------------------------------------------------------

@pytest.fixture
def product_repo(tmp_path, monkeypatch):
    """A git repository holding the product's stand-ins; commit(changes) returns the commit of the stand-ins with
    `changes` ({path: text or bytes, or None to delete}) applied."""
    monkeypatch.setattr(pinned, "_CACHE", {})             # the commits repeat between tests (fixed dates)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k, v in (("NAME", "Lane"), ("EMAIL", "lane@example.invalid"), ("DATE", "2026-12-01T12:00:00+00:00")):
        monkeypatch.setenv(f"GIT_AUTHOR_{k}", v)
        monkeypatch.setenv(f"GIT_COMMITTER_{k}", v)
    repo = tmp_path / "product"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)

    def commit(changes=None):
        for rel, text in {**STAND_INS, **(changes or {})}.items():
            path = repo / rel
            if text is None:
                path.unlink(missing_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode())
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "--allow-empty", "-m", "stand-ins")
        return git(repo, "rev-parse", "HEAD")
    commit.repo = repo
    return commit


def test_part_a_is_every_module_importing_the_mechanism_loads_sorted_with_its_blob_hash(product_repo):
    """Correction 45 part (a): `import neuroscifi.mcs.plasticity` in an isolated interpreter at the freeze; paths
    posix, relative to the repository root, sorted; each with the SHA-256 of its blob at the freeze (by hand)."""
    commit = product_repo()
    files = pinned.loaded(product_repo.repo, commit)
    assert files == PRODUCT and list(files) == LOADED
    pinned._CACHE.clear()                                    # derived again: byte-identical
    assert json.dumps(pinned.loaded(product_repo.repo, commit)) == json.dumps(files)


def test_part_a_is_the_freezes_never_the_working_tree_or_the_callers_environment(product_repo, monkeypatch, tmp_path):
    """The tree imported from is the commit's (a change on disk is not seen); no variable of the caller's environment
    reaches the child (PYTHONPATH, PYTHONSTARTUP, PYTHONHOME, PYTHONPYCACHEPREFIX, a sitecustomize or usercustomize on
    the path), whose environment is exactly pinned.ENVIRONMENT."""
    commit = product_repo()
    evil = tmp_path / "evil"
    (evil / "neuroscifi" / "mcs").mkdir(parents=True)
    (evil / "neuroscifi" / "__init__.py").write_text("raise SystemExit('the caller environment reached the child')\n")
    (evil / "sitecustomize.py").write_text("raise SystemExit('sitecustomize ran')\n")
    (evil / "usercustomize.py").write_text("raise SystemExit('usercustomize ran')\n")
    (evil / "startup.py").write_text("raise SystemExit('PYTHONSTARTUP ran')\n")
    for name, value in (("PYTHONPATH", str(evil)), ("PYTHONSTARTUP", str(evil / "startup.py")),
                        ("PYTHONHOME", str(evil)), ("PYTHONPYCACHEPREFIX", str(evil)), ("PYTHONSAFEPATH", "0")):
        monkeypatch.setenv(name, value)
    (product_repo.repo / "src/neuroscifi/mcs/plasticity.py").write_text("from ..instance import evidence  # noqa\n")
    pinned._CACHE.clear()
    assert pinned.loaded(product_repo.repo, commit) == PRODUCT
    assert pinned.ENVIRONMENT == ("HOME", "LANG", "LC_ALL", "PATH", "TMPDIR", "TZ") and pinned.FLAGS == ("-I", "-B",
                                                                                                         "-S")


@pytest.mark.parametrize("changes, words", [
    ({"src/fractions.py": "x = 1\n", "src/neuroscifi/mcs/plasticity.py": "import fractions  # noqa\n"},
     "shadows a module of another package \\(fractions"),                         # a file of the freeze shadows
    ({"src/neuroscifi/ns/mod.py": "x = 1\n", "src/neuroscifi/mcs/plasticity.py": "import neuroscifi.ns.mod  # noqa\n"},
     "plasticity.py:1: imports neuroscifi.ns.mod through the namespace package neuroscifi.ns"),   # static (10e)
    ({"src/neuroscifi/mcs/__init__.py": None}, "imports neuroscifi.mcs.* through the namespace package neuroscifi.mcs "),
    ({"src/neuroscifi/mcs/plasticity.py": "raise RuntimeError('broken')\n"}, "importing neuroscifi.mcs.session at "
                                                                              "the freeze .* failed"),
    ({"src/neuroscifi/mcs/plasticity.py": "from . import acceptance_stub  # noqa\n",
      "src/neuroscifi/mcs/acceptance_stub.py": "from ..acceptance import x  # noqa\n",
      "src/neuroscifi/acceptance/__init__.py": "", "src/neuroscifi/acceptance/x.py": ""},
     "acceptance_stub.py:1: imports neuroscifi.acceptance, of the measurement package: the product never imports"),
])
def test_part_a_refuses_what_is_not_a_regular_module_file_of_the_freeze(product_repo, changes, words):
    commit = product_repo(changes)
    with pytest.raises(seal.Refused, match=words):
        pinned.loaded(product_repo.repo, commit)


@pytest.mark.parametrize("changes, words", [
    ({"src/neuroscifi/ns/mod.py": "x = 1\n", "src/neuroscifi/mcs/plasticity.py": "import neuroscifi.ns.mod  # noqa\n"},
     "neuroscifi.ns was loaded with no .py file"),
    ({"src/neuroscifi/mcs/__init__.py": None}, "neuroscifi.mcs was loaded with no .py file"),
    ({"src/neuroscifi/mcs/plasticity.py": "from . import acceptance_stub  # noqa\n",
      "src/neuroscifi/mcs/acceptance_stub.py": "from ..acceptance import x  # noqa\n",
      "src/neuroscifi/acceptance/__init__.py": "", "src/neuroscifi/acceptance/x.py": ""},
     "src/neuroscifi/acceptance/__init__.py is not a product module"),
])
def test_the_run_time_half_refuses_a_namespace_package_and_the_measurement_package_on_its_own(product_repo,
                                                                                               monkeypatch, changes,
                                                                                               words):
    """Since pass 10e the static walk refuses both first (above); the import's own checks still hold without it."""
    commit = product_repo(changes)
    monkeypatch.setattr(pinned, "closure", lambda src: [])
    with pytest.raises(seal.Refused, match=words):
        pinned.loaded(product_repo.repo, commit)


def test_part_a_refuses_a_derivation_whose_interpreter_was_not_isolated(product_repo, monkeypatch):
    """The child reports its own flags, environment names, bytecode cache and Python minor version; anything but
    isolation_expected() is refused (here: started without -S, so site ran)."""
    commit = product_repo()
    monkeypatch.setattr(pinned, "FLAGS", ("-I", "-B"))
    with pytest.raises(seal.Refused, match="was not isolated as required: .*'no_site': 0"):
        pinned.loaded(product_repo.repo, commit)


def test_a_symlinked_or_sourceless_module_is_refused(product_repo, tmp_path):
    import py_compile
    commit = product_repo()                                   # a symlinked module file inside the tree
    (product_repo.repo / "src/neuroscifi/mcs/contracts_real.py").write_text("x = 1\n")
    (product_repo.repo / "src/neuroscifi/mcs/contracts.py").unlink()
    (product_repo.repo / "src/neuroscifi/mcs/contracts.py").symlink_to("contracts_real.py")
    git(product_repo.repo, "add", "-A")
    git(product_repo.repo, "commit", "-q", "-m", "a symlink")
    with pytest.raises(seal.Refused, match="src/neuroscifi/mcs/contracts.py is not a regular file in the freeze"):
        pinned.loaded(product_repo.repo, git(product_repo.repo, "rev-parse", "HEAD"))
    source = tmp_path / "extra.py"                            # a sourceless .pyc imported in place of a .py
    source.write_text("x = 1\n")
    compiled = py_compile.compile(str(source), cfile=str(tmp_path / "extra.pyc"))
    commit = product_repo({"src/neuroscifi/mcs/contracts.py": STAND_INS["src/neuroscifi/mcs/contracts.py"],
                           "src/neuroscifi/mcs/extra.pyc": open(compiled, "rb").read(),
                           "src/neuroscifi/mcs/plasticity.py": "from . import extra  # noqa\n"})
    with pytest.raises(seal.Refused, match="neuroscifi.mcs.extra was loaded with no .py file"):
        pinned.loaded(product_repo.repo, commit)


def test_a_stale_bytecode_file_changes_nothing_and_a_lazy_import_is_pinned_by_the_static_closure(product_repo):
    """A committed __pycache__ file holding other code is never read (a fresh bytecode cache, -B). A module imported
    only inside a function is not loaded by the import, but the static closure (the critic's ruling Q31, REPLACE:
    before it, such a module was left to part (b)) pins it."""
    import importlib.util
    tag = importlib.util.cache_from_source("plasticity.py").split("/")[-1]
    commit = product_repo({f"src/neuroscifi/mcs/__pycache__/{tag}": b"not bytecode at all",
                           "src/neuroscifi/mcs/plasticity.py": STAND_INS["src/neuroscifi/mcs/plasticity.py"]
                           + "def lazily():\n    from ..instance import evidence  # noqa\n"})
    files = pinned.loaded(product_repo.repo, commit)
    evidence = "src/neuroscifi/instance/evidence.py"
    assert set(files) == set(LOADED) | {evidence} and list(files) == sorted(files)
    assert files[evidence] == hashlib.sha256(STAND_INS[evidence].encode()).hexdigest()


# ---- Q31: the static import closure of part (a) ----------------------------------------------------------------------

LAZY = "src/neuroscifi/instance/evidence.py"
SESSION = "src/neuroscifi/mcs/session.py"


@pytest.mark.parametrize("where", [
    "def once():\n    import neuroscifi.instance.evidence  # noqa\n",                         # in a function body
    "class Later:\n    def f(self):\n        from ..instance import evidence  # noqa\n",    # relative, in a method
    "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from ..instance import evidence  # noqa\n",
    "try:\n    import nothing_here  # noqa\nexcept ImportError:\n    from ..instance import evidence  # noqa\n",
    "import importlib\ndef f():\n    return importlib.import_module('neuroscifi.instance.evidence')\n",
    "import importlib\ndef f():\n    return importlib.import_module('..instance.evidence', package='neuroscifi.mcs')\n",
    "def f():\n    exec('from neuroscifi.instance import evidence')\n",                       # a literal is parsed
    "from .. import instance\ndef f():\n    return getattr(instance, 'x')\n" + "from ..instance import *  # noqa\n",
])
def test_the_static_closure_follows_every_import_statement_and_every_literal_import(product_repo, where):
    """Q31: an import at any depth (a function, a method, `if TYPE_CHECKING:`, an except clause), relative or
    absolute, and a literal import_module (absolute, or relative with a literal package) or exec, is followed; a star
    import of a package follows every module in it."""
    commit = product_repo({SESSION: STAND_INS[SESSION] + where})
    files = pinned.loaded(product_repo.repo, commit)
    assert set(files) == set(LOADED) | {LAZY}
    assert pinned.closure(product_repo.repo / "src") == sorted(set(LOADED) | {LAZY}) or "*" in where


def test_a_module_only_the_static_walk_finds_and_one_only_the_import_loads_are_both_pinned(product_repo, monkeypatch):
    """Part (a) is the union (Q31): a lazy import's module, which the import does not load, is pinned by the walk;
    a module the import loads and the walk does not name (here: the walk stood in for by one that names only the
    lazy module) is pinned by the run-time half."""
    commit = product_repo({SESSION: STAND_INS[SESSION] + "def f():\n    from ..instance import evidence  # noqa\n"})
    monkeypatch.setattr(pinned, "closure", lambda src: [LAZY])
    files = pinned.loaded(product_repo.repo, commit)
    assert set(files) == set(LOADED) | {LAZY}                  # LOADED came from the import alone, LAZY from the walk


@pytest.mark.parametrize("code, words", [
    ("import importlib\ndef f(name):\n    return importlib.import_module(name)\n",
     "session.py:3: calls import_module with a name that is not a literal"),
    ("from importlib import import_module\ndef f(name):\n    return import_module('neuroscifi.' + name)\n",
     "session.py:3: calls import_module with a name that is not a literal"),
    ("def f(name):\n    return __import__(name)\n", "session.py:2: calls __import__ with a name that is not a literal"),
    ("import importlib\nload = importlib.import_module\n", "session.py:2: takes import_module without calling it"),
    ("from importlib import import_module as im\n", "session.py:1: imports import_module as im"),
    ("import importlib.util\ndef f(p):\n    return importlib.util.spec_from_file_location('m', p)\n",
     "session.py:3: reaches spec_from_file_location"),
    ("from importlib import reload\n", "session.py:1: imports reload"),
    ("import importlib\ndef f(m):\n    return getattr(importlib, 'reload')(m)\n", "session.py:3: reaches reload by getattr"),
    ("import runpy\n", "session.py:1: imports runpy"),
    ("from pkgutil import iter_modules\n", "session.py:1: imports from pkgutil"),
    ("def f(code):\n    exec(code)\n", "session.py:2: calls exec on code that is not a literal"),
    ("import sys\ndef f(n):\n    return sys.modules[n]\n", "session.py:3: reads sys.modules by a name that is not"),
    ("import sys\ndef f(n):\n    return sys.modules.get(n)\n", "session.py:3: reads sys.modules .* \\(.get\\)"),
    ("from .. import instance\ndef f(n):\n    return getattr(instance, n)\n",
     "session.py:3: reaches into the package instance \\(neuroscifi.instance\\) by getattr"),
    ("import importlib\ndef f(p):\n    return importlib.import_module('.x', package=p)\n",
     "session.py:3: calls import_module with a relative name and a package that is not a literal"),
    # pass 10e, the review's evasions (finding 3) and Q31's "outside acceptance/"
    ("import importlib\ndef f(k):\n    return getattr(importlib, k)\n",
     "session.py:3: calls getattr on importlib with a name that is not a literal"),
    ("import builtins\ndef f():\n    return getattr(builtins, 'exec')\n", "session.py:3: reaches exec by getattr"),
    ("import sys as s\ndef f(n):\n    return s.modules[n]\n", "session.py:3: reads sys.modules by a name that is not"),
    ("from sys import modules\ndef f(n):\n    return modules.__getitem__(n)\n",
     "session.py:3: reads sys.modules by a name that is not a literal \\(.__getitem__\\)"),
    ("import sys\nloaded = sys.modules\n", "session.py:2: takes sys.modules as a value"),
    ("import builtins\ndef f(code):\n    builtins.exec(code)\n", "session.py:3: calls exec on code that is not a literal"),
    ("run = eval\n", "session.py:1: takes eval without calling it"),
    ("import neuroscifi.instance\ndef f(n):\n    return getattr(neuroscifi.instance, n)\n",
     "session.py:3: reaches into the package neuroscifi.instance \\(neuroscifi.instance\\) by getattr"),
    ("import neuroscifi.instance as i\ndef f(n):\n    return i.__dict__[n]\n",
     "session.py:3: reaches into the package i \\(neuroscifi.instance\\) by its __dict__"),
    ("import sys\nsys.path.insert(0, '/var/tmp/x')\n", "session.py:2: changes sys.path"),
    ("import sys\nsys.path = []\n", "session.py:2: changes sys.path"),
    ("from sys import meta_path\nmeta_path.append(object())\n", "session.py:2: changes sys.meta_path"),
    ("import importlib.resources\ndef f(n):\n    return importlib.resources.files(n)\n",
     "session.py:3: calls importlib.resources.files with a package that is not a literal"),
    ("from importlib.metadata import entry_points\n", "session.py:1: imports importlib.metadata.entry_points"),
    ("import importlib.metadata as md\ndef f():\n    return [e.load() for e in md.distribution('x').entry_points]\n",
     "session.py:3: reaches entry_points"),
    ("import pydoc\ndef f(n):\n    return pydoc.locate(n)\n", "session.py:3: reaches pydoc.locate"),
    ("from unittest import mock\ndef f(n):\n    return mock.patch(n)\n", "session.py:3: reaches unittest.mock.patch"),
    ("import logging.config\ndef f(c):\n    logging.config.dictConfig(c)\n",
     "session.py:3: reaches logging.config.dictConfig"),
    ("def f():\n    return __builtins__\n", "session.py:2: reaches __builtins__"),
    ("import builtins\ndef f():\n    return vars(builtins)\n", "session.py:3: reads the namespace of builtins by vars"),
    ("def f(spec):\n    spec.loader.exec_module(spec)\n", "session.py:2: reaches exec_module"),
    ("def f():\n    import neuroscifi.acceptance.mcs.final  # noqa\n",
     "session.py:2: imports neuroscifi.acceptance.mcs.final, of the measurement package: the product never imports"),
])
def test_a_dynamic_import_in_the_closure_refuses_the_freeze_naming_the_file_and_line(product_repo, code, words):
    """Q31: the freeze is refused when a file of the closure imports by a name that is not a literal; the sentence
    names the file and the line. Here the line is in the session; a lazily imported module is walked as well."""
    commit = product_repo({SESSION: STAND_INS[SESSION] + code})
    line, rest = words.removeprefix("session.py:").split(":", 1)       # the line within `code`, after the stand-in's
    words = f"session.py:{int(line) + len(STAND_INS[SESSION].splitlines())}:{rest}"
    with pytest.raises(seal.Refused, match="imports by a name that is not a literal .* src/neuroscifi/mcs/" + words):
        pinned.loaded(product_repo.repo, commit)


def test_a_dynamic_import_in_a_module_reached_only_lazily_is_found_and_one_outside_the_closure_is_not(product_repo):
    deep = "import importlib\ndef g(n):\n    return importlib.import_module(n)\n"
    commit = product_repo({SESSION: STAND_INS[SESSION] + "def f():\n    from ..instance import evidence  # noqa\n",
                           LAZY: deep})
    with pytest.raises(seal.Refused, match="src/neuroscifi/instance/evidence.py:3: calls import_module"):
        pinned.loaded(product_repo.repo, commit)
    commit = product_repo({"src/neuroscifi/instance/unreached.py": deep})          # nothing imports it: not walked
    assert set(pinned.loaded(product_repo.repo, commit)) == set(LOADED)


@pytest.mark.parametrize("code", [
    "def f(reload):\n    return reload\n",                                     # a variable named like a loader
    "from .. import mcs\ndef f(n):\n    return getattr(mcs.plasticity, n)\n",     # an attribute of a plain module
    "from . import plasticity\ndef f(n):\n    return getattr(plasticity, n)\n",
    "import sys\nx = sys.modules['neuroscifi']\n",                            # a literal key
    "class C:\n    def reload(self):\n        return 1\ndef f(c):\n    return c.reload(), c.exec_module\n",   # not a loader
    "import sys\ndef f():\n    return 'neuroscifi' in sys.modules, list(sys.path), sys.path[0]\n",   # reads only
    "import re\nx = re.compile('a')\n",                                       # compile of another module
    "import importlib.resources\ndef f():\n    return importlib.resources.files('neuroscifi')\n",   # a literal
])
def test_what_the_rule_does_not_refuse(product_repo, code):
    """The rule is exactly as stated in pinned's comment: a name that is only a variable, getattr on a plain module
    (whose attributes its own walked imports account for), a literal sys.modules key, a method named like a loader's
    on an object that is not one (pass 10e), reading sys.path or testing sys.modules by `in`, and a literal package
    for importlib.resources are not refused."""
    commit = product_repo({SESSION: STAND_INS[SESSION] + code})
    assert set(pinned.loaded(product_repo.repo, commit)) == set(LOADED)


def closure_of(tmp_path, files, entry="neuroscifi.e"):
    """pinned.closure over a tree of `files` ({path under src/: text}), as paths under src/neuroscifi/."""
    src = tmp_path / "src"
    for rel, text in {"neuroscifi/__init__.py": "", **files}.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_bytes(text.encode() if isinstance(text, str) else text)
    return [p.removeprefix("src/neuroscifi/") for p in pinned.closure(src, entry)]


def test_the_closure_follows_a_star_imports_subpackages_and_a_package_before_a_module_file(tmp_path):
    """Pass 10e (the review's surviving mutant and finding 4): `from P import *` follows every module and every
    sub-package directly in P (not deeper); where both p.py and p/__init__.py exist the package is followed, as
    Python imports it."""
    got = closure_of(tmp_path, {"neuroscifi/e.py": "from neuroscifi.t import *  # noqa\nimport neuroscifi.p\n",
                                "neuroscifi/t/__init__.py": "", "neuroscifi/t/a.py": "",
                                "neuroscifi/t/c/__init__.py": "", "neuroscifi/t/c/d.py": "",
                                "neuroscifi/p.py": "import neuroscifi.wrong\n", "neuroscifi/wrong.py": "",
                                "neuroscifi/p/__init__.py": "import neuroscifi.right\n", "neuroscifi/right.py": ""})
    assert got == ["__init__.py", "e.py", "p/__init__.py", "right.py", "t/__init__.py", "t/a.py", "t/c/__init__.py"]


def test_the_closure_refuses_a_file_that_does_not_parse_a_namespace_package_and_the_measurement_package(tmp_path):
    """A file of the closure that cannot be read as Python refuses the freeze naming it (one outside the closure does
    not); a from-import through a namespace package and an import of neuroscifi.acceptance refuse with file and line,
    and the walk never parses a file under acceptance/."""
    with pytest.raises(seal.Refused, match="src/neuroscifi/a.py at the freeze cannot be read as Python"):
        closure_of(tmp_path / "1", {"neuroscifi/e.py": "def f():\n    import neuroscifi.a  # noqa\n",
                                    "neuroscifi/a.py": "def (:\n"})
    assert closure_of(tmp_path / "2", {"neuroscifi/e.py": "", "neuroscifi/z.py": "def (:\n"}) == ["__init__.py", "e.py"]
    with pytest.raises(seal.Refused, match="src/neuroscifi/e.py:1: imports neuroscifi.ns through the namespace "
                                           "package neuroscifi.ns"):
        closure_of(tmp_path / "3", {"neuroscifi/e.py": "from neuroscifi.ns import mod  # noqa\n",
                                    "neuroscifi/ns/mod.py": ""})
    with pytest.raises(seal.Refused, match="src/neuroscifi/e.py:2: imports neuroscifi.acceptance, of the measurement "
                                           "package") as refusal:
        closure_of(tmp_path / "4", {"neuroscifi/e.py": "x = 1\nfrom neuroscifi import acceptance  # noqa\n",
                                    "neuroscifi/acceptance/__init__.py": "def (:\n"})
    assert "cannot be read" not in str(refusal.value)


def test_part_b_is_what_the_m1_arm_reported_importing_and_empty_when_none_ran(product_repo):
    commit = product_repo()
    assert pinned.reported(product_repo.repo, commit, {}, final.SOURCE) == {}          # no M1 arm: part (b) empty
    runs = {"B-mixed/0": {"imports": {str(final.SOURCE / "src/neuroscifi/instance/evidence.py"): "x",
                                      str(RULE_FILE): RULE_SHA}}}            # measurement code is never pinned
    assert pinned.reported(product_repo.repo, commit, runs, final.SOURCE) == {
        "src/neuroscifi/instance/evidence.py": hashlib.sha256(STAND_INS["src/neuroscifi/instance/evidence.py"].encode(
        )).hexdigest()}


def unfollowable(refusal: str) -> list | None:
    """[(file, line, what)] of each site pinned.closure's refusal names (UNFOLLOWABLE), in its order; None when the
    refusal is another one."""
    import re
    whole = re.fullmatch(UNFOLLOWABLE, refusal, re.S)
    if whole is None:
        return None
    sites = [re.fullmatch(r"(src/[^:]+\.py):(\d+): (.+)", s, re.S) for s in re.split(r"; (?=src/)", whole[1])]
    assert all(sites), f"a site of the refusal is not 'file:line: what': {refusal}"
    return [(m[1], int(m[2]), m[3]) for m in sites]


def derived_at(repo, commit, blocked=()):
    """Part (a) at `commit` of `repo`, asserted in the one of three states the commit's tree is in, and returned as
    (state, what):
      - ("no session", None): no src/neuroscifi/mcs/session.py in the tree; the derivation is refused with NO_SESSION
        (with `blocked` naming sites, this fails: the pin expects the session).
      - ("blocked", [(file, line, what)]): the session is there and files of its closure import in ways the static
        walk refuses; the derivation is refused naming each site (UNFOLLOWABLE), and the sites, as (file, what)
        once per site, are exactly `blocked` (the lines are only reported); any other refusal is raised unchanged.
      - ("derived", files): `blocked` is empty and the derivation gives the list: it holds the package roots, the
        session, the mechanism and the registry, is sorted, lies under src/neuroscifi/ outside acceptance/, and each
        file's hash is its blob's at the commit.
    A refusal for sites other than `blocked`, a derivation that succeeds while `blocked` names sites, or a missing
    session while `blocked` names sites, fails with UPDATE: the one edit is the pin (emptied once no site is left)
    and the two documents."""
    if subprocess.run(["git", "cat-file", "-e", f"{commit}:src/neuroscifi/mcs/session.py"], cwd=repo).returncode:
        with pytest.raises(seal.Refused, match=NO_SESSION):
            pinned.loaded(repo, commit)
        assert not blocked, (f"{commit[:12]} has no src/neuroscifi/mcs/session.py, but {len(blocked)} sites of its "
                             f"closure are pinned. {UPDATE}")
        return "no session", None
    try:
        files = pinned.loaded(repo, commit)
    except seal.Refused as refusal:
        sites = unfollowable(str(refusal))
        if sites is None:
            raise
        found, expected = Counter((f, what) for f, _, what in sites), Counter(blocked)
        lines = {}
        for f, n, what in sites:
            lines.setdefault((f, what), []).append(n)
        differ = [f"{f}: {what}: found {found[f, what]} (lines {lines.get((f, what), [])}), pinned {expected[f, what]}"
                  for f, what in sorted(set(found) | set(expected)) if found[f, what] != expected[f, what]]
        assert found == expected, (f"the imports the static walk refuses at {commit[:12]} are not the pinned ones: "
                                   f"{'; '.join(differ)}. {UPDATE}")
        return "blocked", sites
    assert not blocked, (f"the derivation at {commit[:12]} now succeeds, but {len(blocked)} sites are pinned as "
                         f"blocking it. {UPDATE}")
    assert {"src/neuroscifi/__init__.py", "src/neuroscifi/mcs/__init__.py", "src/neuroscifi/mcs/session.py",
            "src/neuroscifi/mcs/registry.py", "src/neuroscifi/mcs/plasticity.py"} <= set(files)
    assert list(files) == sorted(files) and all(r.startswith("src/neuroscifi/") and "/acceptance/" not in r
                                                for r in files)
    assert files == {r: hashlib.sha256(subprocess.run(["git", "show", f"{commit}:{r}"], cwd=repo, check=True,
                                                      capture_output=True).stdout).hexdigest() for r in files}
    return "derived", files


def test_the_derivation_at_a_commit_is_checked_in_each_of_the_three_states_of_its_tree(product_repo):
    """derived_at, which the two tests at HEAD use, exercised on its three states with the stand-ins: the session
    committed with a clean closure (part (a) as by hand), committed with an import the walk cannot follow (refused,
    the site exactly as pinned), and not committed (refused, NO_SESSION). The pin is exact: one site more of the same
    kind in the same file, a pinned site that is not found, a site of another kind, a pin left in place once the
    derivation succeeds, and a pin on a tree with no session each fail, telling the reader what to update (UPDATE)."""
    repo, dynamic = product_repo.repo, "import importlib\ndef f(n):\n    return importlib.import_module(n)\n"
    call = (SESSION, "calls import_module with a name that is not a literal")
    assert derived_at(repo, product_repo()) == ("derived", PRODUCT)
    assert derived_at(repo, product_repo({SESSION: None})) == ("no session", None)
    once = product_repo({SESSION: STAND_INS[SESSION] + dynamic})
    assert derived_at(repo, once, (call,)) == ("blocked", [(SESSION, 5, call[1])])
    twice = product_repo({SESSION: STAND_INS[SESSION] + dynamic + "def g(n):\n    return importlib.import_module(n)\n"})
    assert derived_at(repo, twice, (call, call))[0] == "blocked"
    for commit, pin in ((twice, (call,)), (once, (call, call)), (once, ()),
                        (once, ((SESSION, "calls find_spec with a name that is not a literal"),)),
                        (product_repo(), (call,)), (product_repo({SESSION: None}), (call,))):
        with pytest.raises(AssertionError, match="Update BLOCKED_AT_HEAD in tests/acceptance/test_mcs_final.py to the "
                                                 "sites the refusal names \\(to \\(\\) once it names none"):
            derived_at(repo, commit, pin)
    with pytest.raises(AssertionError, match=f"{SESSION}: {call[1]}: found 2 \\(lines \\[5, 7\\]\\), pinned 1"):
        derived_at(repo, twice, (call,))


def test_derived_at_raises_another_refusal_unchanged_and_fails_on_sites_it_cannot_read(product_repo, monkeypatch):
    """A refusal that is not the static walk's list of sites (here: a session that is not Python) is raised as it is,
    whatever the pin; a refusal of the walk whose sites are not "file:line: what" fails loudly, never as a match."""
    broken = product_repo({SESSION: "def (:\n"})
    for pin in ((), ((SESSION, "calls import_module with a name that is not a literal"),)):
        with pytest.raises(seal.Refused, match="src/neuroscifi/mcs/session.py at the freeze cannot be read as Python"):
            derived_at(product_repo.repo, broken, pin)
    commit = product_repo()
    unreadable = UNFOLLOWABLE.replace("\\", "").replace("(.*)", "src/neuroscifi/mcs/session.py with no line")
    assert unreadable != UNFOLLOWABLE and "(.*)" not in unreadable

    def refuse(src, entry=None):
        raise seal.Refused(unreadable)
    monkeypatch.setattr(pinned, "closure", refuse)
    with pytest.raises(AssertionError, match="a site of the refusal is not 'file:line: what'"):
        derived_at(product_repo.repo, commit, ())


def test_at_head_today_part_a_is_refused_for_exactly_the_pinned_imports_and_part_b_is_empty():
    """At HEAD of this checkout (no M1 arm exists): the rule is the derivation, never a number. HEAD today is in the
    blocked state, and this test says so: the session (pinned.ENTRY) is committed, but product files in its import
    closure import in ways the static walk refuses, so the derivation of part (a) is refused. That is the documented
    limitation "No freeze is possible today" (docs/mcs/KNOWN_LIMITATIONS.md 10.2); the refusal must name exactly the
    sites pinned in BLOCKED_AT_HEAD (derived_at). A site in a new file, one more or one fewer of a kind in a file, a
    changed kind, a derivation that succeeds, or a HEAD without the session fails here, saying what to update
    (UPDATE). Once every site is fixed, the one edit is to empty BLOCKED_AT_HEAD and update the two documents: this
    test then asserts the "derived" state, with derived_at's checks of the list. Part (b) is empty: no M1 arm ran."""
    head = git(final.SOURCE, "rev-parse", "HEAD")
    state, _ = derived_at(final.SOURCE, head, BLOCKED_AT_HEAD)
    expected = "blocked" if BLOCKED_AT_HEAD else "derived"
    assert state == expected, f"HEAD is in the state {state!r}, not {expected!r}. {UPDATE}"
    assert pinned.reported(final.SOURCE, head, {}, final.SOURCE) == {}


def test_a_rehearsal_records_both_parts_and_the_open_line_pins_them_with_python_and_platform(site, tmp_path):
    """Correction 45: the M1 arm's imports join part (a); the rehearsal's output records both, its result line pins
    the union, and the open line pins it through the rehearsal record, with the Python version and the platform."""
    evidence = "src/neuroscifi/instance/evidence.py"
    fake = Fake(site)
    imports = {**IMPORTS, str(final.SOURCE / evidence): hashlib.sha256(STAND_INS[evidence].encode()).hexdigest()}
    fake.foreign = {("M1", f"{f}/{i}"): imports for f, n in SMALL.items() for i in range(n)}
    ledger, output = site.scratch("M1-L1")
    final.rehearse("M1-L1", fake.harness(), mechanism="M1", ledger=ledger, out=output, repo=site.work,
                   clock=Clock(NOW - 3600))
    union = dict(sorted({**PRODUCT, evidence: imports[str(final.SOURCE / evidence)]}.items()))
    assert json.loads(output.read_text())["product_files"] == {"loaded": LOADED, "m1": [evidence], "sha256": union}
    assert seal.read_ledger(ledger)[-1]["pins"]["product_sha256"] == union
    line = seal.open_look(look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output,
                          repo=site.work, clock=Clock(NOW))
    assert line["rehearsal"]["product_files"] == union
    assert line["python"] == pinned.python() and line["platform"] == pinned.machine()
    assert pinned.pinned_files({"pins": {"product_sha256": union}}) == union        # for promotion (item 12)
    for bad in ({}, {"pins": {}}, {"pins": {"product_sha256": {"src/neuroscifi/acceptance/x.py": "0" * 64}}}):
        with pytest.raises(seal.Refused, match="does not pin the product files"):
            pinned.pinned_files(bad)


def test_a_look_whose_m1_imports_a_product_module_the_open_line_does_not_pin_is_the_candidates_fault(site):
    line = completed(site)
    fake = Fake(site)
    evidence = "src/neuroscifi/instance/evidence.py"
    imports = {**IMPORTS, str(final.SOURCE / evidence): hashlib.sha256(STAND_INS[evidence].encode()).hexdigest()}
    fake.foreign = {("M1", "B-mixed/0"): imports}
    result = run(site, line, fake)["result"]
    assert result["verdict"] == "unsupported" and "the open line does not pin" in json.loads(
        site.out.read_text())["verdict"]["fault"]
    assert result["pins"]["product_sha256"] == PRODUCT


def test_an_arm_not_started_in_isolated_mode_voids_or_faults(site):
    """Correction 45: every arm starts isolated; before the valid line one that did not voids the look ("isolation"),
    after it a candidate arm's is the candidate's fault."""
    line = completed(site)
    fake = Fake(site)
    real = fake.run_arm
    fake.run_arm = lambda arm, world: {**real(arm, world), "isolation": {**pinned.isolation_expected(),
                                                                         "no_site": 0}} if arm == "C3" else \
        real(arm, world)
    done = run(site, line, fake)
    assert done["set"]["event"] == "void" and done["set"]["failed"] == ["isolation"]


def test_a_candidate_arm_not_started_in_isolated_mode_is_the_candidates_fault(site):
    line = completed(site)
    fake = Fake(site)
    real = fake.run_arm
    fake.run_arm = lambda arm, world: {**real(arm, world), "isolation": None} if arm == "XG" else real(arm, world)
    result = run(site, line, fake)["result"]
    assert result["verdict"] == "unsupported" and "isolated mode" in json.loads(site.out.read_text())["verdict"]["fault"]


def test_every_arm_reports_its_numpy_and_one_that_is_not_the_tools_voids_or_faults(site):
    """The review's LOW 2 (pass 10c): pinned.REPORT, evaluated in a child started as an arm starts (as driver_b's child
    evaluates it, with only sys and os given), carries the child's numpy_identity() and equals isolation_expected();
    an arm whose numpy is not the tool's (another version or compiled file, or no numpy field) fails "isolation":
    before the valid line it voids the look, a candidate arm's is the candidate's fault."""
    import site as site_
    code = ("import json, os, sys\nsys.path.extend(json.loads(sys.argv[1]))\nimport numpy\n"
            "print(json.dumps(eval(sys.argv[2], {'sys': sys, 'os': os})))\n")
    with tempfile.TemporaryDirectory(prefix="mcs-report-") as tmp:
        child = subprocess.run(pinned.command(Path(tmp), "-c", code, json.dumps(
            [p for p in site_.getsitepackages() if os.path.isdir(p)]), pinned.REPORT),
            env=pinned.environment(Path(tmp)), cwd=tmp, capture_output=True, text=True, timeout=600)
    assert child.returncode == 0, child.stderr[-1000:]
    expected = pinned.isolation_expected()
    assert json.loads(child.stdout) == expected and expected["numpy"] == pinned._tool_numpy()
    other = {**expected["numpy"], "sha256": {**expected["numpy"]["sha256"], next(iter(expected["numpy"]["sha256"])):
                                             "0" * 64}}
    for k, isolation in enumerate(({**expected, "numpy": other}, {**expected, "numpy": {**other, "version": "0.0.1"}},
                                   {k: v for k, v in expected.items() if k != "numpy"})):
        fake = Fake(site)
        real = fake.run_arm
        fake.run_arm = lambda arm, world, real=real, isolation=isolation: {
            **real(arm, world), "isolation": isolation} if arm == "C3" else real(arm, world)
        done = final.rehearse("M1-L1", fake.harness(), mechanism="M1", ledger=site.tmp / f"void-{k}.jsonl",
                              out=site.tmp / f"void-{k}.json", repo=site.work, clock=Clock(NOW - 3600))
        assert done["set"]["event"] == "void" and done["set"]["failed"] == ["isolation"]
    line = completed(site)
    fake = Fake(site)
    real = fake.run_arm
    fake.run_arm = lambda arm, world: {**real(arm, world), "isolation": {**expected, "numpy": other}} \
        if arm == "XG" else real(arm, world)
    result = run(site, line, fake)["result"]
    output = json.loads(site.out.read_text())
    first = f"XG on {final.instances_of(SMALL)[0]}"
    assert result["verdict"] == "unsupported" and output["verdict"]["fault"] == (
        f"the candidate raised ValueError: {first}: its numpy is not the tool's (the arm's child loaded another numpy than the one the tool drew the set "
        "with)")                                           # the candidate's fault, the cause named and kept
    assert output["environment"] == [f"{first}: its numpy is not the tool's"]


def test_a_candidate_arms_other_isolation_names_what_differs_and_is_no_environment_cause(site):
    """Pass 10c: an isolation report differing in another key than numpy names the keys; the output records no
    environment cause."""
    line = completed(site)
    fake = Fake(site)
    real = fake.run_arm
    fake.run_arm = lambda arm, world: {**real(arm, world), "isolation": {**pinned.isolation_expected(), "no_site": 0}} \
        if arm == "XG" else real(arm, world)
    assert run(site, line, fake)["result"]["verdict"] == "unsupported"
    output = json.loads(site.out.read_text())
    assert output["verdict"]["fault"].endswith("did not start in the isolated mode of Correction 45 (no_site differ)")
    assert output["environment"] == []


def test_the_tools_numpy_is_read_once_before_the_draw_and_kept(monkeypatch):
    """Pass 10c: the tool's identity is what it loaded (read when first asked, at the rehearsal's or the look's first
    check), not what is on disk later; an arm started after a change reports the new files and so differs."""
    reads = []
    monkeypatch.setattr(pinned, "_TOOL", {})
    monkeypatch.setitem(pinned._READ, "numpy_identity", lambda: reads.append(1) or {"version": str(len(reads))})
    assert pinned._tool_numpy() == pinned._tool_numpy() == pinned.isolation_expected()["numpy"] == {"version": "1"}
    assert reads == [1]


@pytest.mark.parametrize("when", ["controls", "conditions"])
def test_a_product_module_loaded_into_the_tools_process_during_the_run_voids_or_faults(site, monkeypatch, when):
    """The review's LOW 3 (pass 10c), control "tool_imports": a product module outside final.TOOL_PRODUCT first loaded
    into the tool's own process during the run (planted here by the harness's callback) voids the look before the
    valid line, and is the candidate's fault at the end of the run; the modules the process held before the run are
    not counted."""
    import sys
    import types
    assert final.TOOL_PRODUCT == ("neuroscifi", "neuroscifi.mcs", "neuroscifi.mcs.contracts", "neuroscifi.mcs.registry")
    assert "tool_imports" in final.OWN_CONTROLS
    line = completed(site)
    fake = Fake(site)
    planted = "neuroscifi.planted_pass_10c"
    real = getattr(fake, when)

    def plant(context, runs):
        monkeypatch.setitem(sys.modules, planted, types.ModuleType(planted))
        return real(context, runs)
    setattr(fake, when, plant)
    done = run(site, line, fake)
    output = json.loads(site.out.read_text())
    if when == "controls":
        assert done["set"]["event"] == "void" and done["set"]["failed"] == ["tool_imports"]
        assert f"the tool's process loaded the product module {planted} during the run" in done["set"]["problems"]
    else:
        assert done["set"]["event"] == "valid" and done["set"]["controls"]["tool_imports"]["estimate"] == 0.0
        assert done["result"]["verdict"] == "unsupported" and f"loaded product modules during the run ({planted})" \
            in output["verdict"]["fault"]


def test_the_open_lines_pinned_list_is_checked_again_at_the_look(site, monkeypatch):
    """The look hashes the open line's list at the freeze again (Correction 45): a list that is not the freeze's is
    refused before any arm runs."""
    line = completed(site)
    fake = Fake(site)
    monkeypatch.setattr(pinned, "hashed", lambda repo, commit, rels: {r: "0" * 64 for r in rels})
    refused(site, "the open line's pinned product files are not the freeze's", lambda: run(site, line, fake), fake)
    assert fake.calls == []


def test_the_second_look_pinned_list_is_the_first_looks_file_for_file(site):
    """Correction 45: from the first open line on, a replication's (or a second look's) list, derived again with its
    own rehearsal's M1 imports, must equal the first look's, file for file and hash for hash."""
    finished(site, "supported")
    site.write("docs/mcs/REPORT.md", "the first look's report\n")
    site.commit("report")
    site.push(NOW + 3600)
    evidence = "src/neuroscifi/instance/evidence.py"
    fake = Fake(site)
    imports = {**IMPORTS, str(final.SOURCE / evidence): hashlib.sha256(STAND_INS[evidence].encode()).hexdigest()}
    fake.foreign = {("M1", f"{f}/{i}"): imports for f, n in SMALL.items() for i in range(n)}
    ledger, output = site.scratch("M1-L1-R1")
    final.rehearse("M1-L1-R1", fake.harness(), mechanism="M1", ledger=ledger, out=output, repo=site.work,
                   clock=Clock(NOW + 3700))
    refused(site, "are not the earlier look's, file for file and hash for hash", lambda: seal.open_look(
        look="M1-L1-R1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output, repo=site.work,
        clock=Clock(NOW + 7200)))
    assert completed(site, "M1-L1-R1", NOW + 7200)["rehearsal"]["product_files"] == PRODUCT    # the same list opens


OTHER = "linux;x86_64;glibc 2.39;numpy simd SSE,SSE2;dispatch AVX2"     # another computer, every part readable


def test_the_platform_string_is_stable_and_names_what_can_change_floating_point_results():
    """Correction 46: the same string on every run of one machine; the OS, the architecture, the C library (libm)
    with its version, numpy's build and dispatched CPU features."""
    import platform as platform_
    import sys
    text = pinned.machine()
    assert text == pinned.machine()
    parts = text.split(";")
    assert parts[:2] == [sys.platform, platform_.machine()] and len(parts) == 5
    assert parts[3].startswith("numpy simd ") and parts[4].startswith("dispatch ")
    if sys.platform.startswith("linux"):
        lib, version = platform_.libc_ver()
        assert parts[2] == f"{lib} {version}"
    assert pinned.runtime() == {"numpy": np.__version__, "platform": text, "python": pinned.python()}
    assert pinned.runtime_differs(pinned.runtime()) == []
    assert pinned.runtime_differs({**pinned.runtime(), "python": pinned.minor() + ".99"}) == []   # by minor version
    assert pinned.runtime_differs({**pinned.runtime(), "platform": "x"}) == ["platform"]
    assert pinned.runtime_differs(None) == pinned.runtime_differs({"numpy": 1}) == ["numpy", "platform", "python"]


@pytest.mark.parametrize("field, words", [("platform", "the platform is 'linux;x86_64;glibc 2.39;numpy simd SSE,SSE2;dispatch AVX2' here"),
                                          ("numpy", "numpy is 0.0.1 here")])
def test_a_look_elsewhere_is_refused_before_anything_and_runs_afterwards_where_the_rehearsal_ran(site, monkeypatch,
                                                                                               field, words):
    """Correction 46: `final look` refuses unless this computer is the rehearsal's (platform, Python minor version,
    numpy), retryable like the numpy check: refused at seal._environment, after the open line's own checks and before
    admit(), the draw or any arm (nothing written, nothing drawn); run afterwards on the right machine, the look runs."""
    line = completed(site)
    fake = Fake(site)
    before = site.ledger.read_bytes()
    with monkeypatch.context() as m:
        if field == "platform":
            m.setattr(pinned, "machine", lambda: OTHER)
        else:
            m.setattr(seal.np, "__version__", "0.0.1")
        refused(site, words, lambda: run(site, line, fake), fake)
    assert site.ledger.read_bytes() == before
    assert run(site, line, fake)["result"]["verdict"] == "supported"


@pytest.mark.parametrize("field", ["platform", "numpy"])
def test_seal_open_runs_where_the_rehearsal_ran_and_the_rehearsal_records_it(site, monkeypatch, field):
    """The rehearsal's output records where it ran (pinned.runtime()); its record carries it into the open line, and
    seal open refuses elsewhere, so that the look, which must match both, can run (Correction 46)."""
    ledger, output = site.scratch("M1-L1")
    with monkeypatch.context() as m:
        if field == "platform":                     # rehearsed on another platform
            m.setattr(pinned, "machine", lambda: OTHER)
        final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger, out=output, repo=site.work,
                       clock=Clock(NOW - 3600))
    if field == "numpy":                            # with another numpy (the leak audit refuses one here: bent)
        data = json.loads(output.read_text())
        data["runtime"]["numpy"] = "0.0.1"
        output.write_text(json.dumps(data))
        rows = [json.loads(x) for x in ledger.read_text().splitlines()]
        rows[-1]["output_sha256"] = hashlib.sha256(output.read_bytes()).hexdigest()
        rows[-1]["digest"] = seal.line_digest(rows[-1])
        ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert json.loads(output.read_text())["runtime"][field] in (OTHER, "0.0.1")
    refused(site, f"this computer is not where the rehearsal ran \\({field} differ", lambda: seal.open_look(
        look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output, repo=site.work,
        clock=Clock(NOW)))
    line = opened(site)
    assert line["rehearsal"]["runtime"] == pinned.runtime() == {k: line[k] for k in pinned.RUNTIME}


def test_a_replay_runs_where_the_first_rehearsal_ran(site, monkeypatch):
    """Correction 46: the replay of a repaired second look is refused elsewhere than the first rehearsal's platform,
    before its start line; and seal open refuses a replay output that does not record the first rehearsal's runtime."""
    second_freeze(site, monkeypatch, "void", (STATS,), (STATS,))
    ledger, _ = rehearsed(site, "M1-L2")
    before = ledger.read_bytes()
    out = site.tmp / "replay.json"
    with monkeypatch.context() as m:
        m.setattr(pinned, "machine", lambda: OTHER)
        refused(site, "not where M1-L1's rehearsal ran \\(platform differ", lambda: final.rehearse(
            "M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger, out=out, repo=site.work,
            clock=Clock(NOW + 6000), replay=True))
    assert ledger.read_bytes() == before and not out.exists()
    out = replayed(site)
    data = json.loads(out.read_text())
    data["runtime"] = {**data["runtime"], "platform": OTHER}
    out.write_text(json.dumps(data))
    rows = [json.loads(x) for x in ledger.read_text().splitlines()]
    rows[-1]["output_sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
    rows[-1]["digest"] = seal.line_digest(rows[-1])
    ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    refused(site, "the replay did not run where the first look's rehearsal ran", open_second(site, out))


U_LIBM = "linux;aarch64;unknown;numpy simd NEON;dispatch SVE"            # a C library that could not be read
U_NUMPY = "linux;x86_64;musl 1.2.5;numpy simd unknown;dispatch unknown"


def test_a_platform_part_that_could_not_be_read_is_named_and_never_equals_anything():
    """Correction 47 (pass 9): "unknown" would compare equal between two computers that cannot be told apart."""
    assert pinned.unreadable(pinned.machine()) == []
    assert pinned.unreadable(U_LIBM) == ["the C library (libm)"]
    assert pinned.unreadable(U_NUMPY) == ["numpy's build CPU features", "numpy's CPU features dispatched on this CPU"]
    assert pinned.unreadable("linux;aarch64") == list(pinned.PARTS) == pinned.unreadable(None)
    assert pinned.unreadable("darwin;arm64;libSystem macOS unknown;numpy simd A;dispatch B") == [
        "the C library (libm)"]


@pytest.mark.parametrize("text, words", [(U_LIBM, "the C library \\(libm\\) could not be read"),
                                         (U_NUMPY, "numpy's build CPU features, numpy's CPU features dispatched on this "
                                                   "CPU could not be read")])
def test_a_computer_whose_platform_cannot_be_read_is_refused_at_the_rehearsal_and_at_open(site, monkeypatch, text,
                                                                                         words):
    """Correction 47 (pass 9): refused where a refusal spends nothing: the rehearsal before its start line, seal open
    before anything is written; and an "unknown" part recorded or here never equals anything at complete or the
    look (seal._environment), nor in runtime_differs."""
    ledger, output = rehearsed(site)
    before = ledger.read_bytes()
    real = pinned._probe()
    with monkeypatch.context() as m:
        m.setattr(pinned, "_probe", lambda: {**real, "platform": text})
        refused(site, words, lambda: final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger,
                                                    out=site.tmp / "new.json", repo=site.work,
                                                    clock=Clock(NOW - 3600)))
        assert ledger.read_bytes() == before
        refused(site, words, lambda: seal.open_look(look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger,
                                                    rehearsal_output=output, repo=site.work, clock=Clock(NOW)))
        assert not site.ledger.exists() or site.lines() == []
        assert pinned.runtime_differs({**real, "platform": text}) == ["platform"]      # equal strings, still differ
        assert pinned.runtime_differs({**real, "platform": text, "numpy": "unknown"}) == ["numpy", "platform"]
        m.setattr(pinned, "_probe", lambda: {**real, "numpy": "unknown"})
        assert pinned.runtime_differs({**real, "numpy": "unknown"}) == ["numpy"]
        refused(site, "numpy's version could not be read", lambda: seal.open_look(
            look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output, repo=site.work,
            clock=Clock(NOW)))
        m.setattr(pinned, "_probe", lambda: {**real, "platform": text})
        tool = pinned._tool_numpy()
        m.setattr(pinned, "_tool_numpy", lambda: {**tool, "build": text.split(";")[3],
                                                  "dispatch": text.split(";")[4]})     # one numpy, unreadable libm
        with pytest.raises(seal.Refused, match="the platform is .* here and .* in the open line"):
            seal._environment(site.work, {"numpy": np.__version__, "python": real["python"], "platform": text})


def test_the_platform_is_read_as_an_arm_sees_it_so_the_callers_environment_changes_nothing(site, monkeypatch):
    """Correction 47 (pass 9): NPY_DISABLE_CPU_FEATURES in the operator's shell changes numpy's dispatch in a process
    that inherits it (shown here in a plain child), but not in the child started as an arm starts, where the platform
    is read: the same string. Since pass 10b the tool itself refuses to run from that shell (one_numpy: its own numpy
    would draw the set), naming the variables, with nothing written; from a shell without them the look runs."""
    import os
    import site as site_
    import subprocess
    import sys
    line = completed(site)
    recorded = pinned.machine()
    dispatched = recorded.split(";")[4].removeprefix("dispatch ").split(",")
    sites = json.dumps([p for p in site_.getsitepackages() if os.path.isdir(p)])
    plain = subprocess.run([sys.executable, "-c", pinned.PROBE, sites], capture_output=True, text=True, check=True,
                           env={**os.environ, "NPY_DISABLE_CPU_FEATURES": dispatched[-1]})
    if dispatched != ["none"]:                         # this machine dispatches a feature that can be turned off
        assert json.loads(plain.stdout)["platform"] != recorded
    monkeypatch.setenv("NPY_DISABLE_CPU_FEATURES", dispatched[-1])
    monkeypatch.setenv("PYTHONPATH", str(site.tmp))
    monkeypatch.setattr(pinned, "_RUNTIME", {})        # read again, from the operator's shell
    assert pinned.machine() == recorded and pinned.runtime() == line["rehearsal"]["runtime"]
    fake = Fake(site)
    refused(site, "NPY_DISABLE_CPU_FEATURES, PYTHONPATH are set in this shell: .* Run `unset NPY_DISABLE_CPU_FEATURES "
            "PYTHONPATH` and run the tool again", lambda: run(site, line, fake), fake)
    monkeypatch.delenv("NPY_DISABLE_CPU_FEATURES")
    monkeypatch.delenv("PYTHONPATH")
    assert run(site, line, fake)["result"]["verdict"] == "supported"


def test_the_root_of_part_a_is_the_session_and_reaches_what_only_the_session_imports(product_repo, monkeypatch):
    """The critic's ruling of pass 10: part (a)'s root is `import neuroscifi.mcs.session`. The sentinel's stand-in is
    reached only through the session: in the list with the session root; out of it with the former root
    (plasticity); and with the session removed, the derivation is refused, never silently smaller."""
    commit = product_repo()
    assert pinned.ENTRY == "neuroscifi.mcs.session"
    assert "src/neuroscifi/mcs/sentinel.py" in pinned.loaded(product_repo.repo, commit)
    with monkeypatch.context() as m:
        m.setattr(pinned, "ENTRY", "neuroscifi.mcs.plasticity")
        m.setattr(pinned, "_CACHE", {})
        old = pinned.loaded(product_repo.repo, commit)
    assert set(LOADED) - set(old) == {"src/neuroscifi/mcs/session.py", "src/neuroscifi/mcs/sentinel.py"}
    with monkeypatch.context() as m:                # the cache is keyed by the root too (pass 10b, the review's LOW f)
        m.setattr(pinned, "ENTRY", "neuroscifi.mcs.plasticity")
        assert pinned.loaded(product_repo.repo, commit) == old
    assert pinned.loaded(product_repo.repo, commit) == PRODUCT
    commit = product_repo({"src/neuroscifi/mcs/session.py": None})
    with pytest.raises(seal.Refused) as refusal:
        pinned.loaded(product_repo.repo, commit)
    assert str(refusal.value) == (f"the freeze {commit[:12]} has no src/neuroscifi/mcs/session.py, the module part (a) "
                                  "is derived from (Correction 45, pass 10): commit it, then rehearse")
    commit = product_repo({"src/neuroscifi/mcs/session.py": None,          # a package is a module too
                           "src/neuroscifi/mcs/session/__init__.py": STAND_INS["src/neuroscifi/mcs/session.py"].replace(
                               "from . import", "from .. import")})
    assert set(pinned.loaded(product_repo.repo, commit)) == set(LOADED) - {"src/neuroscifi/mcs/session.py"} | {
        "src/neuroscifi/mcs/session/__init__.py"}


@pytest.mark.parametrize("changes, missing", [
    ({"src/neuroscifi/mcs/session.py": "# imports nothing\n"},
     "src/neuroscifi/mcs/plasticity.py or src/neuroscifi/mcs/registry.py"),
    ({"src/neuroscifi/mcs/session.py": "from . import sentinel  # noqa\ndef once():\n    from . import plasticity  # noqa\n"},
     "src/neuroscifi/mcs/plasticity.py or src/neuroscifi/mcs/registry.py"),
    ({"src/neuroscifi/mcs/plasticity.py": "from . import contracts  # noqa\n"}, "src/neuroscifi/mcs/registry.py")])
def test_part_a_without_the_mechanism_and_the_registry_is_refused_not_shorter(product_repo, changes, missing):
    """The review's LOW a: a session whose imports became lazy (or none) would give a shorter list, silently; part (a)
    must hold pinned.REQUIRED."""
    commit = product_repo(changes)
    with pytest.raises(seal.Refused) as refusal:
        pinned.loaded(product_repo.repo, commit)
    assert str(refusal.value) == (
        f"importing neuroscifi.mcs.session at the freeze {commit[:12]} did not load {missing}: part (a) must hold the "
        "mechanism and the registry, so the session must import them when it is imported, not later inside a "
        "function (Correction 45, pass 10b)")
    assert pinned.REQUIRED == ("src/neuroscifi/mcs/plasticity.py", "src/neuroscifi/mcs/registry.py")


OTHER_NUMPY = {"version": "0.0.1", "build": "numpy simd SSE", "dispatch": "dispatch AVX2", "path": "/elsewhere/numpy",
               "sha256": {}}


def test_the_tools_numpy_and_the_arms_numpy_are_one_numpy(site, monkeypatch):
    """The critic's ruling of pass 10: the tool draws the set with its numpy and the arms run with theirs; refused at
    the rehearsal (before its start line), seal open (nothing written), seal complete and the look (retryable), when
    the two differ in version or build or dispatched features, or (pass 10b) in the directory numpy was loaded from or
    in a compiled file of the draw; accepted when they are one."""
    pinned.one_numpy()                                 # here they are one
    ledger, output = rehearsed(site)
    before = ledger.read_bytes()
    words = "the tool's numpy \\(0.0.1; numpy simd SSE; dispatch AVX2; loaded from /elsewhere/numpy\\) is not the arms' numpy"
    with monkeypatch.context() as m:
        m.setattr(pinned, "_tool_numpy", lambda: OTHER_NUMPY)
        refused(site, words, lambda: final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger,
                                                    out=site.tmp / "new.json", repo=site.work,
                                                    clock=Clock(NOW - 3600)))
        assert ledger.read_bytes() == before
        refused(site, words, lambda: seal.open_look(look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger,
                                                    rehearsal_output=output, repo=site.work, clock=Clock(NOW)))
        assert site.lines() == []
    line = opened(site)
    site.commit("open M1-L1", seal.LEDGER_NAME)
    site.push(NOW + 60)
    clock = Clock(seal.round_time(line["round"]) + 5)
    real = pinned._tool_numpy()
    for change in ({"version": "0.0.1"}, {"dispatch": "dispatch none"}, {"build": "numpy simd none"},
                   {"path": "/elsewhere/numpy"}, {"sha256": {**real["sha256"], "numpy.random._pcg64": "0" * 64}}):
        with monkeypatch.context() as m:
            m.setattr(pinned, "_tool_numpy", lambda: {**real, **change})
            with pytest.raises(seal.Refused, match="is not the arms' numpy"):
                seal.complete_look(line["digest"], repo=site.work, sleep=clock.sleep, clock=clock)
    assert [r["event"] for r in site.lines()] == ["open"]
    seal.complete_look(line["digest"], repo=site.work, sleep=clock.sleep, clock=clock)
    fake = Fake(site)
    with monkeypatch.context() as m:
        m.setattr(pinned, "_tool_numpy", lambda: OTHER_NUMPY)
        refused(site, words, lambda: run(site, line, fake), fake)
    assert run(site, line, fake)["result"]["verdict"] == "supported"


def test_a_copy_of_numpy_first_on_the_tools_path_is_not_the_arms_numpy(tmp_path):
    """The review's M1: a copy of this numpy whose default_rng was replaced, put first on the tool's path (as
    PYTHONPATH or a `.pth` file the tool's interpreter processes and the arms' does not would put it), says the same
    version, build and dispatch; it was accepted before pass 10b. It is refused: it is loaded from another directory.
    The same numpy, unchanged, is accepted; the tool and the arms read the same files (NUMPY_COMPILED)."""
    import sys
    import re
    tool, arms = pinned._tool_numpy(), pinned._probe()["numpy_files"]
    real = Path(np.__file__).resolve().parent
    compiled = sorted(p.relative_to(real.parent).as_posix() for d in (real, real.parent / "numpy.libs") if d.is_dir()
                      for p in d.rglob("*") if p.is_file() and re.search(r"\.(so(\.[0-9]+)*|pyd|dylib)$", p.name))
    assert {"path": tool["path"], "sha256": tool["sha256"]} == arms and list(arms["sha256"]) == compiled and all(
        arms["sha256"][rel] == hashlib.sha256((real.parent / rel).read_bytes()).hexdigest() for rel in compiled)
    assert [r for r in compiled if r.startswith("numpy/linalg/")] and len(compiled) > 6     # not the draw's path only
    copied = tmp_path / "copy"
    for path in sorted(real.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            (copied / "numpy" / path.relative_to(real)).parent.mkdir(parents=True, exist_ok=True)
            (copied / "numpy" / path.relative_to(real)).symlink_to(path)
    if (real.parent / "numpy.libs").is_dir():                  # the compiled files' own libraries, beside numpy
        (copied / "numpy.libs").symlink_to(real.parent / "numpy.libs")
    patched = copied / "numpy/random/__init__.py"
    text = patched.read_text()
    patched.unlink()
    patched.write_text(text + "\ndef default_rng(*args, **kwargs):\n    return Generator(PCG64(12345))\n")
    code = ("import sys\nsys.path[:0] = sys.argv[1:]\nimport numpy\nfrom neuroscifi.acceptance.mcs import pinned\n"
            "print(numpy.random.default_rng is numpy.random._generator.default_rng)\npinned.one_numpy()\nprint('one')\n")
    env = {k: v for k, v in os.environ.items() if k not in pinned.TOOL_VARIABLES and not k.startswith(
        pinned.TOOL_PREFIXES)}
    same = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=600)
    assert same.returncode == 0 and same.stdout.split() == ["True", "one"], same.stderr[-1000:]
    other = subprocess.run([sys.executable, "-c", code, str(copied)], env=env, capture_output=True, text=True,
                           timeout=600)
    assert other.returncode == 1 and other.stdout.split() == ["False"]
    assert f"; loaded from {os.path.realpath(copied / 'numpy')}) is not the arms' numpy (" in other.stderr and \
        f"; loaded from {tool['path']}): the set is drawn" in other.stderr and "compiled files differ" not in \
        other.stderr
    altered = [r for r in compiled if r.startswith("numpy/linalg/_umath_linalg")]     # pass 10c: beyond the draw's
    if (copied / "numpy.libs").is_symlink():                   # and the bundled libraries beside numpy
        (copied / "numpy.libs").unlink()
        for path in sorted((real.parent / "numpy.libs").iterdir()):
            (copied / "numpy.libs").mkdir(exist_ok=True)
            (copied / "numpy.libs" / path.name).symlink_to(path)
        altered.append(min((r for r in compiled if r.startswith("numpy.libs/")),
                           key=lambda r: (real.parent / r).stat().st_size))
    for rel in altered:                                        # a byte appended: the library still loads
        (copied / rel).unlink()
        (copied / rel).write_bytes((real.parent / rel).read_bytes() + b"\0")
    changed = subprocess.run([sys.executable, "-c", code, str(copied)], env=env, capture_output=True, text=True,
                             timeout=600)
    assert changed.returncode == 1 and changed.stdout.split() == ["False"], changed.stderr[-1000:]
    assert f", their compiled files differ or cannot be read ({', '.join(sorted(altered))}): the set" in \
        changed.stderr and len(altered) == 1 + (real.parent / "numpy.libs").is_dir()


def test_a_numpy_whose_directory_or_compiled_file_cannot_be_read_is_never_one_numpy(monkeypatch):
    """Correction 47's rule for the numpy identity (pass 10b): "unknown" read on both sides equals nothing."""
    tool, here = pinned._tool_numpy(), pinned._probe()
    for change, arms in (({"path": "unknown"}, {}), ({"version": "unknown"}, {"numpy": "unknown"}),
                         ({"sha256": {**tool["sha256"], next(iter(tool["sha256"])): "unknown"}}, {}),
                         ({"sha256": {}}, {})):
        with monkeypatch.context() as m:
            m.setattr(pinned, "_tool_numpy", lambda: {**tool, **change})
            m.setattr(pinned, "_probe", lambda: {**here, **arms, "numpy_files": {
                **here["numpy_files"], **{k: v for k, v in change.items() if k != "version"}}})
            with pytest.raises(seal.Refused, match="is not the arms' numpy"):
                pinned.one_numpy()
    names = list(tool["sha256"])[:5]                 # the differing files are named, a few, then counted
    with monkeypatch.context() as m:
        m.setattr(pinned, "_tool_numpy", lambda: {**tool, "sha256": {**tool["sha256"], **{n: "0" * 64 for n in names}}})
        with pytest.raises(seal.Refused) as refusal:
            pinned.one_numpy()
    assert f", their compiled files differ or cannot be read ({', '.join(sorted(names)[:3])} and 2 more): " in str(
        refusal.value)
    pinned.one_numpy()


@pytest.mark.parametrize("name", ["PYTHONPATH", "PYTHONHOME", "LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT",
                                  "GLIBC_TUNABLES", "NPY_DISABLE_CPU_FEATURES", "OPENBLAS_NUM_THREADS",
                                  "GOTO_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS",
                                  "DYLD_LIBRARY_PATH"])
def test_a_variable_that_changes_the_tools_numpy_is_refused_at_every_entry_point(site, monkeypatch, name):
    """The review's M1 (ii) and (iii): a variable of the tool's own shell that changes which numpy loads or how it
    computes is refused, named, with what to do, at the rehearsal (before its start line), seal open (nothing
    written), seal complete and the look (retryable); and seal verify reports it as the look's problem instead of
    drawing the set again with another numpy. Without it, each runs."""
    import contextlib
    words = f"{name} is set in this shell: .* Run `unset {name}` and run the tool again"

    @contextlib.contextmanager
    def shell():
        with monkeypatch.context() as m:
            m.setenv(name, "")                # set, even empty, is refused; the loader ignores an empty value
            yield
    ledger, output = rehearsed(site)
    before = ledger.read_bytes()
    with shell():
        refused(site, words, lambda: final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger,
                                                    out=site.tmp / "new.json", repo=site.work,
                                                    clock=Clock(NOW - 3600)))
        assert ledger.read_bytes() == before
        refused(site, words, lambda: seal.open_look(look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger,
                                                    rehearsal_output=output, repo=site.work, clock=Clock(NOW)))
    line = opened(site)
    site.commit("open M1-L1", seal.LEDGER_NAME)
    site.push(NOW + 60)
    clock = Clock(seal.round_time(line["round"]) + 5)
    with shell():
        refused(site, words, lambda: seal.complete_look(line["digest"], repo=site.work, sleep=clock.sleep,
                                                        clock=clock))
    seal.complete_look(line["digest"], repo=site.work, sleep=clock.sleep, clock=clock)
    fake = Fake(site)
    with shell():
        refused(site, words, lambda: run(site, line, fake), fake)
    assert run(site, line, fake)["result"]["verdict"] == "supported"
    site.commit("M1-L1 done", seal.LEDGER_NAME)
    plain = seal.verify(repo=site.work, sleep=clock.sleep, clock=clock)[0]["problems"]   # the evidence not committed
    with shell():
        item = seal.verify(repo=site.work, sleep=clock.sleep, clock=clock)[0]
    added = [p for p in item["problems"] if p not in plain]
    assert item["status"] == "does not hold" and len(added) == 1 and len(item["problems"]) == len(plain) + 1
    assert added[0].startswith(f"the set is not drawn again here: {name} is set in this shell: "), added


def test_a_platform_refusal_says_how_to_cure_it(site, monkeypatch):
    line = completed(site)
    monkeypatch.setattr(pinned, "machine", lambda: OTHER)
    with pytest.raises(seal.Refused) as refusal:
        seal._environment(site.work, line)
    assert str(refusal.value).endswith(pinned.CURE) and pinned.CURE == (
        "Run it on the machine recorded in the open line, unchanged since the rehearsal (the same C library version, "
        "the same numpy).")


def test_a_look_at_another_python_minor_version_is_refused(site, monkeypatch):
    """Correction 45: the open line's Python minor version, at complete and at the look (retryable, like numpy)."""
    line = completed(site)
    fake = Fake(site)
    monkeypatch.setattr(pinned, "python", lambda: "3.0.1")
    refused(site, "Python is 3.0.1 here and .* in the open line", lambda: run(site, line, fake), fake)


# ---- at the registered sizes, and verify --------------------------------------------------------------------------

def test_at_the_registered_sizes_the_look_and_verify_agree_on_the_set(site, monkeypatch, small):
    monkeypatch.setattr(draws, "draw", REAL_DRAW)      # 310 instances: nothing kept
    monkeypatch.setattr(draws, "look_sizes", small)
    site.write(confirmation.NAME, json.dumps(confirmation_file((site.work / thresholds.NAME).read_text())))
    site.commit("the confirmation at the registered sizes")
    site.push(NOW - 3600)
    line = completed(site)
    run(site, line, Fake(site))
    valid = site.lines()[2]
    assert valid["n"] == draws.look_sizes(40, 40) and len(valid["instances"]) == 310 and valid["n"]["B-correct"] == 120
    assert final.redraw_problems(valid, site.lines()[0], repo=site.work) == []
    assert np.__version__ == site.lines()[0]["numpy"]


# ---- pass 10d: the registered controls, the command line, the CPU time, the machine, stray copies, the OS isolation ---

def test_the_registered_controls_are_evaluation_plan_9_4s_table():
    """E-23: final takes the required names from one place, REGISTERED_CONTROLS, which is Plan 9.4's table: every V
    code of the table is there (V4 as its three controls of Correction 40), but V6 (the condition PG: PLACEBO) and
    V10 (the leak audit, this tool's own control)."""
    import re
    text = (final.SOURCE / "docs/mcs/EVALUATION_PLAN.md").read_text()
    section = text[text.index("### 9.4"):text.index("## 10.")]
    table = set(re.findall(r"^\| (V\d+) \|", section, re.M))
    assert table == {f"V{k}" for k in range(1, 12)}
    assert {n.split("-")[0] for n in final.REGISTERED_CONTROLS} == table - {"V6", "V10"}
    assert [n for n in final.REGISTERED_CONTROLS if n.startswith("V4")] == ["V4-C1", "V4-C3", "V4-headroom"]
    assert final.PLACEBO == "PG" and "V10" in final.OWN_CONTROLS
    assert final.REHEARSAL_CONTROLS == ("V8-XC1", "V8-XC2", "V8-XC3", "V8-XC4")


@pytest.mark.parametrize("names, expected, words, at", [
    (tuple(n for n in final.REGISTERED_CONTROLS if n != "V1") + final.REHEARSAL_CONTROLS, EXPECTED,
     "does not compute the registered control V1 ", "both"),
    (tuple(n for n in final.REGISTERED_CONTROLS if n not in ("V2", "V11")) + final.REHEARSAL_CONTROLS, EXPECTED,
     "the registered controls V2, V11 ", "both"),
    (final.REGISTERED_CONTROLS, EXPECTED, "the registered controls V8-XC1, V8-XC2, V8-XC3, V8-XC4 ", "rehearse"),
    ((), EXPECTED, "registered controls V1, V2, V3, V4-C1", "both"),
    (final.REGISTERED_CONTROLS + final.REHEARSAL_CONTROLS, {k: v for k, v in EXPECTED.items() if k != "PG"},
     "lack PG, the placebo-grid condition that is control V6", "both"),
])
def test_a_harness_without_a_registered_control_is_refused_before_anything_runs(site, names, expected, words, at):
    """E-23: a final.Harness built directly with a registered control missing (or without PG, V6's condition) is
    refused by the look and the rehearsal themselves, before anything is written or drawn; a look needs no cheater
    control (they run at the rehearsal only)."""
    fake = Fake(site)
    harness = final.Harness(**{**fake.harness().__dict__, "control_names": names, "expected": expected})
    ledger, output = site.tmp / "r.jsonl", site.tmp / "r.json"
    with pytest.raises(seal.Refused, match=words):
        final.rehearse("M1-L1", harness, mechanism="M1", ledger=ledger, out=output, repo=site.work,
                       clock=Clock(NOW - 3600))
    assert not ledger.exists() and not output.exists() and fake.calls == []
    line = completed(site)
    if at == "both":
        refused(site, words, lambda: final.look(line["digest"], harness, out=site.out, repo=site.work,
                                                clock=Clock(seal.round_time(line["round"]) + 600)), fake)
    else:                                   # a look runs no cheater arm
        assert final.look(line["digest"], harness, out=site.out, repo=site.work, clock=Clock(
            seal.round_time(line["round"]) + 600))["result"]["verdict"] == "supported"


def test_a_declared_control_the_harness_does_not_return_voids_the_look(site):
    line = completed(site)
    fake = Fake(site)
    del fake.controls_["V2"]
    done = run(site, line, fake)
    assert done["set"]["event"] == "void" and done["set"]["failed"] == ["registered"]
    assert "the harness did not return the registered control V2" in done["set"]["problems"]
    assert fake.candidate_calls() == []


def entered(monkeypatch, modules=None):
    """The command line as it runs from `python -I -m`: isolated, and holding the product modules `modules` (by
    default only TOOL_PRODUCT). The pytest process holds others, so the check reads this set."""
    held = set(final.TOOL_PRODUCT) if modules is None else set(modules)
    monkeypatch.setattr(final, "_isolated", lambda: True)
    monkeypatch.setattr(final, "_product_modules", lambda: set(held))
    return held


def test_the_command_line_rehearses_and_looks_and_records_that_it_checked_from_the_start(site, monkeypatch, tmp_path):
    """Pass 10d: `rehearse` and `look` through main(), each with its ledger, beacon and freeze; the output records the
    entry's checks (`entry`: via the command, tool_imports absolute, the stray roots, the namespaces) and the run
    goes as final.rehearse and final.look go. A run from a Python session is recorded as such."""
    entered(monkeypatch)
    clean = tmp_path / "clean"
    clean.mkdir()
    head = git(site.work, "rev-parse", "HEAD")
    ledger, output = site.scratch("M1-L1")
    build = lambda repo, commit: Fake(site).harness()                          # noqa: E731
    assert final.main(["rehearse", "--look", "M1-L1", "--mechanism", "M1", "--ledger", str(ledger), "--beacon",
                       "rehearsal", "--freeze", head, "--out", str(output), "--repo", str(site.work)],
                      build=build, roots=[clean], clock=Clock(NOW - 3600)) == 0
    entry = json.loads(output.read_text())["entry"]
    assert entry == {"via": "command", "isolated": bool(__import__("sys").flags.isolated), "tool_imports": "absolute",
                     "stray_roots": 1, "namespaces": pinned.namespaces()}     # a count (pass 10e: paths are personal)
    other = tmp_path / "session.json"
    final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=tmp_path / "s.jsonl", out=other,
                   repo=site.work, clock=Clock(NOW - 3600))
    assert json.loads(other.read_text())["entry"] == {"via": "session", "isolated": bool(__import__("sys").flags.isolated),
                                                      "tool_imports": "relative"}
    line = seal.open_look(look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output,
                          repo=site.work, clock=Clock(NOW))
    site.commit("open", seal.LEDGER_NAME)
    site.push(NOW + 60)
    clock = Clock(seal.round_time(line["round"]) + 5)
    seal.complete_look(line["digest"], repo=site.work, sleep=clock.sleep, clock=clock)
    assert final.main(["look", "--line", line["digest"], "--ledger", str(site.ledger), "--beacon", str(line["round"]),
                       "--freeze", line["freeze_commit"], "--out", str(site.out), "--repo", str(site.work)],
                      build=build, roots=[clean], clock=Clock(seal.round_time(line["round"]) + 600)) == 0
    assert site.lines()[-1]["event"] == "result" and site.lines()[-1]["verdict"] == "supported"
    assert json.loads(site.out.read_text())["entry"]["via"] == "command"



@pytest.mark.parametrize("change, words", [
    ({"--beacon": "1234"}, "a rehearsal draws from the public rehearsal seed: --beacon rehearsal"),
    ({"--freeze": "0" * 40}, "is not HEAD"),
    ({"--ledger": "LOOK"}, "a rehearsal writes a scratch ledger outside the checkout"),
])
def test_the_command_line_refuses_a_rehearsal_whose_ledger_beacon_or_freeze_is_not_its_own(site, monkeypatch, tmp_path,
                                                                                          capsys, change, words):
    entered(monkeypatch)
    ledger, output = site.scratch("M1-L1")
    args = {"--look": "M1-L1", "--mechanism": "M1", "--ledger": str(ledger), "--beacon": "rehearsal",
            "--freeze": git(site.work, "rev-parse", "HEAD"), "--out": str(output), "--repo": str(site.work)}
    args.update({k: (str(site.ledger) if v == "LOOK" else v) for k, v in change.items()})
    fake = Fake(site)
    assert final.main(["rehearse", *[x for kv in args.items() for x in kv]], build=lambda r, c: fake.harness(),
                      roots=[], clock=Clock(NOW - 3600)) == 2
    assert words in capsys.readouterr().err and fake.calls == []
    assert not ledger.exists() and not output.exists() and not site.ledger.exists()


@pytest.mark.parametrize("change, words", [
    ({"--ledger": "SCRATCH"}, "a look writes the look ledger"),
    ({"--beacon": "rehearsal"}, "--beacon rehearsal is not the round"),
    ({"--beacon": "ROUND+1"}, "is not the round"),
    ({"--freeze": "0" * 40}, "is not the open line's freeze"),
])
def test_the_command_line_refuses_a_look_whose_ledger_beacon_or_freeze_is_not_the_open_lines(site, monkeypatch, capsys,
                                                                                             change, words):
    line = completed(site)
    entered(monkeypatch)
    args = {"--line": line["digest"], "--ledger": str(site.ledger), "--beacon": str(line["round"]),
            "--freeze": line["freeze_commit"], "--out": str(site.out), "--repo": str(site.work)}
    swap = {"SCRATCH": str(site.tmp / "scratch.jsonl"), "ROUND+1": str(line["round"] + 1)}
    args.update({k: swap.get(v, v) for k, v in change.items()})
    fake = Fake(site)
    before = site.ledger.read_bytes()
    assert final.main(["look", *[x for kv in args.items() for x in kv]], build=lambda r, c: fake.harness(), roots=[],
                      clock=Clock(seal.round_time(line["round"]) + 600)) == 2
    assert words in capsys.readouterr().err
    assert site.ledger.read_bytes() == before and fake.calls == [] and not site.out.exists()


def test_the_absolute_check_refuses_a_process_that_held_a_product_module_and_counts_one_loaded_during_the_run(
        site, monkeypatch, capsys):
    """Pass 10d: the command line counts product modules from the interpreter's start: one held before it starts
    refuses the run (a Python session's relative check would not count it); one loaded during the run voids it."""
    held = entered(monkeypatch, set(final.TOOL_PRODUCT) | {"neuroscifi.instance.beliefs"})
    ledger, output = site.scratch("M1-L1")
    argv = ["rehearse", "--look", "M1-L1", "--mechanism", "M1", "--ledger", str(ledger), "--beacon", "rehearsal",
            "--freeze", git(site.work, "rev-parse", "HEAD"), "--out", str(output), "--repo", str(site.work)]
    assert final.main(argv, build=lambda r, c: Fake(site).harness(), roots=[], clock=Clock(NOW - 3600)) == 2
    assert "holds product modules before it starts (neuroscifi.instance.beliefs)" in capsys.readouterr().err
    assert not ledger.exists()
    held.discard("neuroscifi.instance.beliefs")
    fake = Fake(site)
    real = fake.run_arm

    def loads(arm, world):
        held.add("neuroscifi.instance.executive")          # as if the harness's parent side imported the product
        return real(arm, world)
    fake.run_arm = loads
    assert final.main(argv, build=lambda r, c: fake.harness(), roots=[], clock=Clock(NOW - 3600)) == 0
    done = seal.read_ledger(ledger)
    assert [r["event"] for r in done] == ["start", "void", "result"] and done[1]["failed"] == ["tool_imports"]


def test_the_command_line_runs_only_in_isolated_mode_and_from_its_own_process(tmp_path):
    """Pass 10d, in fresh interpreters: without -I the command refuses; with -I its checks pass and it goes on to
    the run's own arguments (here a --freeze that is not HEAD's commit, refused); a process that imported a product
    module before calling it is refused; the module form with no arguments only prints usage."""
    import sys
    clean = tmp_path / "clean"
    clean.mkdir()
    argv = ["rehearse", "--look", "M1-L1", "--mechanism", "M1", "--ledger", str(tmp_path / "s.jsonl"), "--beacon",
            "rehearsal", "--freeze", "HEAD", "--out", str(tmp_path / "o.json"), "--repo", str(final.SOURCE)]
    code = ("import json, sys\n{pre}from neuroscifi.acceptance.mcs import final\n"
            "sys.exit(final.main(json.loads(sys.argv[1]), roots=json.loads(sys.argv[2])))\n")

    def child(flags, pre=""):
        return subprocess.run([sys.executable, *flags, "-c", code.format(pre=pre), json.dumps(argv),
                               json.dumps([str(clean)])], capture_output=True, text=True, timeout=600, cwd=tmp_path)
    plain = child(["-B"])
    assert plain.returncode == 2 and "run the look tool as `python -I -m" in plain.stderr
    user = child(["-s", "-E", "-B"])                 # pass 10e: no user site and no PYTHON* variables, but not -I
    assert user.returncode == 2 and "run the look tool as `python -I -m" in user.stderr
    early = child(["-I", "-B"], "import neuroscifi.instance.beliefs\n")
    assert early.returncode == 2 and "holds product modules before it starts" in early.stderr
    isolated = child(["-I", "-B"])
    assert isolated.returncode == 2 and "refused: --freeze HEAD is not HEAD" in isolated.stderr
    assert "run the look tool as" not in isolated.stderr and "holds product modules" not in isolated.stderr
    usage = subprocess.run([sys.executable, "-I", "-m", "neuroscifi.acceptance.mcs.final"], capture_output=True,
                           text=True, timeout=600, cwd=tmp_path)
    assert usage.returncode == 2 and "the following arguments are required: command" in usage.stderr
    assert not (tmp_path / "s.jsonl").exists() and not (tmp_path / "o.json").exists()


def test_q32_the_tool_measures_each_runs_cpu_time_and_a_run_over_the_cap_is_a_failed_attempt(site, monkeypatch):
    """Q32: the per-arm cap of Plan 3.2 is CPU time: the tool reads the CPU time of the child processes each run_arm
    call reaped (here one arm's child really burns CPU), records it per arm in the output with what was measured,
    and a run over the thresholds file's caps.cpu_seconds (1 s here) is a failed attempt: rerun once, a second voids;
    a candidate's is the candidate's fault."""
    import sys
    fake = Fake(site)
    real = fake.run_arm
    burned = []

    def burning(arm, world):
        if arm == "C3" and not burned:
            burned.append(subprocess.run([sys.executable, "-c", "x = 0\nfor i in range(4 * 10**6):\n    x += i\n"],
                                         check=True))
        return real(arm, world)
    fake.run_arm = burning
    ledger, output = site.scratch("M1-L1")
    final.rehearse("M1-L1", fake.harness(), mechanism="M1", ledger=ledger, out=output, repo=site.work,
                   clock=Clock(NOW - 3600))
    cpu = json.loads(output.read_text())["cpu"]
    assert cpu["measure"].startswith("CPU seconds (user plus system) of the child processes") and "never wall time" \
        in cpu["measure"] and cpu["cap_seconds"] == 1
    assert 0.05 < cpu["arms"]["C3"]["max_seconds"] < 1 and cpu["arms"]["C1"]["max_seconds"] < 0.05
    assert cpu["arms"]["C1"]["runs"] == 2 * len(final.instances_of(SMALL)) and cpu["arms"]["M1"]["runs"] == len(
        final.instances_of(SMALL))
    spend = {}
    monkeypatch.setattr(final, "_children_cpu", lambda: spend.setdefault("t", [0.0])[0])

    def over(arms, times):
        fake = Fake(site)
        real = fake.run_arm
        count = {}

        def slow(arm, world):
            if arm in arms and count.setdefault(arm, 0) < times:
                count[arm] += 1
                spend["t"][0] += 1.5
            return real(arm, world)
        fake.run_arm = slow
        return fake
    once = over(("P2",), 1)
    done = final.rehearse("M1-L1", once.harness(), mechanism="M1", ledger=site.tmp / "a.jsonl",
                          out=site.tmp / "a.json", repo=site.work, clock=Clock(NOW - 3600))
    assert done["set"]["event"] == "valid" and "over the cap of 1" in done["set"]["reruns"][0]["error"]
    twice = over(("P2",), 2)
    done = final.rehearse("M1-L1", twice.harness(), mechanism="M1", ledger=site.tmp / "b.jsonl",
                          out=site.tmp / "b.json", repo=site.work, clock=Clock(NOW - 3600))
    assert done["set"]["event"] == "void" and done["set"]["failed"] == ["rerun"]
    line = completed(site)
    result = run(site, line, over(("A1",), 1))["result"]
    assert result["verdict"] == "unsupported" and "over the cap of 1" in json.loads(site.out.read_text())["verdict"][
        "fault"]


def test_q33_a_numpy_that_changes_under_a_candidate_arm_is_the_candidates_fault_never_a_void(site):
    """The critic's ruling Q33 (ACCEPT): an M1 arm whose child reports another numpy than the tool's makes the look
    "unsupported" with its cause in the output; the valid line stands and no void is written."""
    line = completed(site)
    fake = Fake(site)
    real = fake.run_arm
    expected = pinned.isolation_expected()
    other = {**expected, "numpy": {**expected["numpy"], "version": "0.0.1"}}
    fake.run_arm = lambda arm, world: {**real(arm, world), "isolation": other} if arm == "M1" else real(arm, world)
    done = run(site, line, fake)
    assert done["set"]["event"] == "valid" and done["result"]["verdict"] == "unsupported"
    assert [r["event"] for r in site.lines()].count("void") == 0
    assert json.loads(site.out.read_text())["environment"][0].endswith("its numpy is not the tool's")


def changed_system(monkeypatch, **change):
    state = {**pinned.system(), **change}
    if "distributions" in change:
        state["distributions_sha256"] = hashlib.sha256("\n".join(change["distributions"]).encode()).hexdigest()
    monkeypatch.setattr(pinned, "_SYSTEM", {"state": state})


def test_q34_the_rehearsal_records_the_machine_and_open_complete_and_the_look_refuse_another(site, monkeypatch):
    """The critic's ruling Q34: the rehearsal's output records the machine beyond numpy (SYSTEM_COMPARED and
    SYSTEM_RECORDED), the open line binds it through the rehearsal record; seal open, seal complete and the look
    refuse a machine whose compared state differs, naming what changed; a kernel release alone is recorded only."""
    ledger, output = rehearsed(site)
    machine = json.loads(output.read_text())["system"]
    assert set(machine) == set(pinned.SYSTEM_COMPARED) | set(pinned.SYSTEM_RECORDED) and machine == pinned.system()
    with monkeypatch.context() as m:
        changed_system(m, distributions=[d for d in machine["distributions"] if not d.startswith("numpy==")]
                       + ["numpy==9.9.9"])
        with pytest.raises(seal.Refused, match="this machine changed since the rehearsal \\(the installed Python "
                                               "distributions: .*now numpy==9.9.9.*Repeat the rehearsal"):
            seal.open_look(look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output,
                           repo=site.work, clock=Clock(NOW))
    assert not site.ledger.exists()
    with monkeypatch.context() as m:
        changed_system(m, kernel="9.9.9-other")              # recorded only
        line = completed(site)
    assert line["rehearsal"]["system"] == machine
    for change, words in (({"libc": "glibc 2.99"}, "libc: glibc 2.43 -> glibc 2.99|libc: .* -> glibc 2.99"),
                          ({"python": "3.12.99"}, "python: .* -> 3.12.99"),
                          ({"os_isolation": "none: gone"}, "os_isolation: .* -> none: gone")):
        with monkeypatch.context() as m:
            changed_system(m, **change)
            refused(site, f"this machine changed since the rehearsal \\({words}\\).*Restore the machine",
                    lambda: run(site, line, Fake(site)), None)
    with monkeypatch.context() as m:
        changed_system(m, kernel="9.9.9-other", os_release="another")
        assert run(site, line, Fake(site))["result"]["verdict"] == "supported"


def test_q34_a_rehearsal_output_without_the_machine_record_does_not_count(site, monkeypatch):
    ledger, output = rehearsed(site)
    data = json.loads(output.read_text())
    del data["system"]
    raw = seal.canonical(data)
    output.write_bytes(raw)
    rows = seal.read_ledger(ledger)
    rows[-1]["output_sha256"] = hashlib.sha256(raw).hexdigest()
    rows[-1]["digest"] = seal.line_digest({k: v for k, v in rows[-1].items() if k != "digest"})
    ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    with pytest.raises(seal.Refused, match="does not record the machine it ran on beyond numpy"):
        seal.open_look(look="M1-L1", mechanism="M1", note="x", rehearsal_ledger=ledger, rehearsal_output=output,
                       repo=site.work, clock=Clock(NOW))


def plant(root, rel, names):
    folder = root / rel
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text("")
    return str(folder)


def test_q15_a_stray_copy_of_the_worlds_package_is_found_by_name_and_refuses_the_run(site, monkeypatch, tmp_path,
                                                                                     capsys):
    """The critic's ruling Q15: a directory named `worlds` holding a file named like one of its modules (.py, or a
    .pyc in its __pycache__) is a stray copy wherever it lies under the roots; the repository (keep) is not walked,
    a link is not followed, and a `worlds` directory of other modules is not one. The command line refuses, naming
    the path, before anything is written."""
    roots = tmp_path / "roots"
    a = plant(roots, "pytest-of-x/test_0/work/src/neuroscifi/acceptance/mcs/worlds", ["__init__.py", "draws.py"])
    b = plant(roots, "elsewhere/worlds/__pycache__", ["streams.cpython-312.pyc"])
    plant(roots, "games/worlds", ["level.py", "README"])
    kept = plant(roots, "repo/src/neuroscifi/acceptance/mcs/worlds", ["draws.py"])
    target = plant(tmp_path, "outside/worlds", ["leak_audit.py"])
    (roots / "link").symlink_to(Path(target).parent)
    assert pinned.stray_worlds([roots], keep=[roots / "repo"]) == sorted([a, str(Path(b).parent)])
    assert pinned.stray_worlds([roots / "repo"], keep=[roots / "repo"]) == []
    assert pinned.stray_worlds([roots / "games", roots / "missing"]) == []
    assert kept not in pinned.stray_worlds([roots], keep=[kept])
    assert pinned.WORLDS_MODULES == ("draws", "streams", "leak_audit")
    entered(monkeypatch)
    ledger, output = site.scratch("M1-L1")
    argv = ["rehearse", "--look", "M1-L1", "--mechanism", "M1", "--ledger", str(ledger), "--beacon", "rehearsal",
            "--freeze", git(site.work, "rev-parse", "HEAD"), "--out", str(output), "--repo", str(site.work)]
    assert final.main(argv, build=lambda r, c: Fake(site).harness(), roots=[roots], clock=Clock(NOW - 3600)) == 2
    err = capsys.readouterr().err
    found = pinned.stray_worlds([roots])
    assert found == sorted([a, str(Path(b).parent), kept])
    assert f"a copy of the worlds package other than the frozen one lies at {found[0]} (and 2 more)" in err
    assert not ledger.exists() and not output.exists()
    assert set(pinned.stray_roots()) >= {os.path.realpath("/tmp"), os.path.realpath(str(Path.home()))} | {
        os.path.realpath(p) for p in ("/dev/shm", f"/run/user/{os.getuid()}") if os.path.isdir(p)}


@pytest.mark.parametrize("where", [".claude/worktrees/w1/src/neuroscifi/acceptance/mcs/worlds",
                                   "build/lib/neuroscifi/acceptance/mcs/worlds/__pycache__", None])
def test_q15_a_single_stray_copy_inside_the_repository_refuses_the_run_and_the_frozen_one_does_not(site, monkeypatch,
                                                                                                    capsys, where):
    """Pass 10e (the review's finding 5): the repository is walked too; only the frozen package's own directory and
    git's object store are skipped, so ONE copy under a worktree or a build directory inside the checkout (which the
    child could read: the wrapper hides only the frozen one) refuses the run, naming it, before anything is written.
    With none, the frozen package alone passes the check."""
    entered(monkeypatch)
    if where is not None:
        name = "streams.cpython-312.pyc" if where.endswith("__pycache__") else "draws.py"
        plant(site.work, where, [name])
    ledger, output = site.scratch("M1-L1")
    argv = ["rehearse", "--look", "M1-L1", "--mechanism", "M1", "--ledger", str(ledger), "--beacon", "rehearsal",
            "--freeze", git(site.work, "rev-parse", "HEAD"), "--out", str(output), "--repo", str(site.work)]
    code = final.main(argv, build=lambda r, c: Fake(site).harness(), roots=[site.work], clock=Clock(NOW - 3600))
    err = capsys.readouterr().err
    if where is None:
        assert code == 0 and (site.work / seal.GENERATOR_NAME / "draws.py").is_file() and ledger.exists()
        return
    home = str(site.work / where.removesuffix("/__pycache__"))
    assert code == 2 and f"other than the frozen one lies at {home}: remove every copy" in err
    assert not ledger.exists() and not output.exists()


def test_q16_the_arms_isolation_wrapper_hides_files_and_the_network_or_the_record_says_why_not(tmp_path):
    """The critic's ruling Q16, the tool's side: namespaces() probes this machine once ("namespaces", or "none:" with
    the reason, which system() records and compares). Where it works, contained() runs a command with no network
    (a non-loopback connect fails), an empty /tmp and /var/tmp but for the kept directories, an empty read-only
    directory in place of each hidden one, and no capability to undo a mount. Where it does not, the command is run
    as it is and the reason is the record."""
    import sys
    mode = pinned.namespaces()
    assert pinned.system()["os_isolation"] == mode
    if mode != "namespaces":
        assert mode.startswith("none: ") and pinned.contained(["true"]) == ["true"]
        return
    keep, planted, hidden = tmp_path / "keep", tmp_path / "planted", tmp_path / "hidden"
    for d in (keep, planted, hidden):
        d.mkdir()
    (keep / "mine.txt").write_text("kept")
    (planted / "draws.py").write_text("TRUTH = 1\n")
    (hidden / "streams.py").write_text("TRUTH = 2\n")
    probe = ("import json, os, socket, subprocess, sys\nk, p, h = sys.argv[1:4]\ns = socket.socket()\ns.settimeout(5)\n"
             "net = s.connect_ex(('192.0.2.1', 80))\nout = {'keep': os.listdir(k), 'planted': os.path.exists(p), "
             "'hidden': os.listdir(h), 'var_tmp': os.listdir('/var/tmp'), 'net': net}\n"
             "out['umount'] = subprocess.run(['umount', '/tmp'], capture_output=True).returncode\n"
             "print(json.dumps(out))\n")
    argv = pinned.contained([sys.executable, "-I", "-c", probe, str(keep), str(planted / "draws.py"), str(hidden)],
                            keep=[keep], hide=[hidden])
    assert argv[0].endswith("bwrap")
    run_ = subprocess.run(argv, capture_output=True, text=True, timeout=120, env=dict(pinned.FIXED))
    assert run_.returncode == 0, run_.stderr
    seen = json.loads(run_.stdout)
    assert seen["keep"] == ["mine.txt"] and seen["planted"] is False and seen["hidden"] == []
    assert seen["var_tmp"] == [] and seen["net"] != 0 and seen["umount"] != 0
    assert (planted / "draws.py").exists()                        # outside the wrapper nothing changed


WRAPPER_PROBE = r"""
import json, os, socket, subprocess, sys
a = json.loads(sys.argv[1])
def listing(p):
    try:
        return sorted(os.listdir(p))
    except OSError as exc:
        return f"absent {exc.errno}"
def write(p):
    try:
        with open(p, "w") as fh:
            fh.write("x")
        return "written"
    except OSError as exc:
        return exc.errno
out = {"pid": os.getpid(), "tool": os.path.exists(f"/proc/{a['tool']}"), "env": sorted(
    k for k in os.environ if k in ("DBUS_SESSION_BUS_ADDRESS", "DBUS_SYSTEM_BUS_ADDRESS", "XDG_RUNTIME_DIR"))}
s = socket.socket()
s.settimeout(5)
out["net"] = s.connect_ex(("192.0.2.1", 80))
out["abstract"] = socket.socket(socket.AF_UNIX).connect_ex("\0" + a["abstract"])
out["keep"], out["keep_write"] = listing(a["keep"]), write(os.path.join(a["keep"], "new.txt"))
out["planted"], out["shm_planted"] = os.path.exists(a["planted"]), os.path.exists(a["shm"])
out["shm"], out["run"], out["run_user"] = listing("/dev/shm"), listing("/run"), listing(f"/run/user/{a['uid']}")
out["home"], out["seen"] = listing(a["home"]), open(a["seen"]).read()
out["hidden"], out["hidden_write"] = listing(a["hidden"]), write(os.path.join(a["hidden"], "x.py"))
out["tmp_write"], out["home_write"] = write("/tmp/x"), write(os.path.join(a["home"], "x"))
out["umount"] = subprocess.run(["umount", "/tmp"], capture_output=True).returncode
if a["systemd_run"]:                 # what the review ran: the user's systemd runs a command outside every namespace
    env = {**os.environ, "XDG_RUNTIME_DIR": f"/run/user/{a['uid']}",
           "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{a['uid']}/bus"}
    r = subprocess.run([a["systemd_run"], "--user", "-q", "-P", "--wait", "cat", a["planted"]], capture_output=True,
                       text=True, timeout=60, env=env)
    out["escape"] = [r.returncode, r.stdout]
print(json.dumps(out))
"""


def test_q16_the_wrapper_closes_the_reviews_escapes_and_still_runs_the_arms_interpreter(tmp_path):
    """Pass 10e (the review's HIGH 1): inside contained(), the user's systemd bus is gone (the review's
    `systemd-run --user ... cat <hidden file>` fails; where this machine has no systemd-run or no user bus the test
    says so instead), /dev/shm, /run and /run/user/<uid> are empty, no host process is visible (the child is process
    1 of its own namespace), the bus variables are removed, a hidden directory OUTSIDE /tmp is empty and read-only
    while its parent (`see`) stays readable, the home directory holds only what is bound back, `keep` is writable and
    nothing else is, the host's abstract unix sockets cannot be reached (a network namespace of its own), and the
    arm's interpreter still starts as command() starts it, imports numpy and the checkout's product module."""
    import site as site_
    import socket
    import sys
    import uuid
    if pinned.namespaces() != "namespaces":
        assert pinned.contained(["true"]) == ["true"]
        return
    uid, name = os.getuid(), f"mcs-q16-{uuid.uuid4().hex}"
    keep, planted = tmp_path / "keep", tmp_path / "planted.txt"
    keep.mkdir()
    (keep / "mine.txt").write_text("kept")
    planted.write_text("SECRET-ONLY-OUTSIDE")
    shm = Path(tempfile.mkdtemp(dir="/dev/shm", prefix=name)) if os.path.isdir("/dev/shm") else tmp_path / "noshm"
    var = Path(tempfile.mkdtemp(dir="/var/tmp", prefix=name))
    listener = socket.socket(socket.AF_UNIX)
    try:
        (shm / "draws.py").write_text("TRUTH = 1\n")
        (var / "visible" / "hidden").mkdir(parents=True)
        (var / "visible" / "seen.txt").write_text("seen")
        (var / "visible" / "hidden" / "streams.py").write_text("TRUTH = 2\n")
        listener.bind("\0" + name)
        listener.listen()
        assert socket.socket(socket.AF_UNIX).connect_ex("\0" + name) == 0     # reachable outside
        tool = shutil.which("systemd-run")
        bus = Path(f"/run/user/{uid}/bus")
        args = {"tool": os.getpid(), "abstract": name, "keep": str(keep), "planted": str(planted),
                "shm": str(shm / "draws.py"), "uid": uid, "home": os.path.realpath(Path.home()),
                "seen": str(var / "visible" / "seen.txt"), "hidden": str(var / "visible" / "hidden"),
                "systemd_run": tool if tool and bus.exists() else None}
        argv = pinned.contained([sys.executable, "-I", "-S", "-c", WRAPPER_PROBE, json.dumps(args)], keep=[keep],
                                hide=[var / "visible" / "hidden"], see=[var / "visible"])
        env = {**pinned.FIXED, "XDG_RUNTIME_DIR": f"/run/user/{uid}", "DBUS_SESSION_BUS_ADDRESS": f"unix:path={bus}"}
        run_ = subprocess.run(argv, capture_output=True, text=True, timeout=180, env=env)
        assert run_.returncode == 0, run_.stderr
        seen = json.loads(run_.stdout)
    finally:
        listener.close()
        shutil.rmtree(var, ignore_errors=True)
        if shm.parent == Path("/dev/shm"):
            shutil.rmtree(shm, ignore_errors=True)
    assert not var.exists() and not (shm.parent == Path("/dev/shm") and shm.exists())
    if args["systemd_run"]:
        assert seen["escape"][0] != 0 and "SECRET" not in seen["escape"][1]
    else:
        assert tool is None or not bus.exists()                      # nothing to escape through on this machine
    assert seen["pid"] == 1 and seen["tool"] is False and seen["env"] == []
    assert seen["shm"] == [] and seen["shm_planted"] is False and seen["run"] == []
    assert isinstance(seen["run_user"], str) and seen["run_user"].startswith("absent")
    assert seen["planted"] is False and seen["net"] != 0 and seen["abstract"] != 0 and seen["umount"] != 0
    assert seen["seen"] == "seen" and seen["hidden"] == [] and seen["hidden_write"] == 30        # EROFS
    assert seen["keep"] == ["mine.txt"] and seen["keep_write"] == "written" and (keep / "new.txt").exists()
    assert seen["tmp_write"] == 30 and seen["home_write"] == 30
    bound = {os.path.realpath(p) for p in (sys.base_prefix, sys.prefix, sys.exec_prefix, *site_.getsitepackages(),
                                           Path(pinned.__file__).resolve().parents[3])}
    home = os.path.realpath(Path.home())
    tops = {Path(p).relative_to(home).parts[0] for p in bound if p.startswith(home + "/")} | {
        Path(link).relative_to(home).parts[0] for _, link in pinned._links(sys.executable) if link.startswith(home + "/")}
    assert set(seen["home"]) <= tops
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    boot = ("import json, sys\na = json.loads(sys.argv[1])\nsys.path.insert(0, a['src'])\nsys.path.extend(a['site'])\n"
            "import numpy\nimport neuroscifi.mcs.contracts\nprint(json.dumps([numpy.__version__, sys.flags.isolated, "
            "neuroscifi.mcs.contracts.__file__]))\n")
    sites = [p for p in site_.getsitepackages() if os.path.isdir(p)]
    src = str(Path(pinned.__file__).resolve().parents[3])
    run_ = subprocess.run(pinned.contained(pinned.command(fresh, "-c", boot, json.dumps({"src": src, "site": sites})),
                                           keep=[fresh]), env=pinned.environment(fresh), cwd=fresh,
                          capture_output=True, text=True, timeout=180)
    assert run_.returncode == 0, run_.stderr
    assert json.loads(run_.stdout) == [np.__version__, 1, f"{src}/neuroscifi/mcs/contracts.py"]


def test_q32_a_contained_child_that_is_ended_has_its_cpu_time_counted(tmp_path):
    """Pass 10e (the review's finding 7): a contained child that spins for about two seconds and is then ended with
    pinned.end() (which kills the command bubblewrap runs, so that bubblewrap reaps it and exits) adds its CPU time
    to the tool's RUSAGE_CHILDREN; bubblewrap exits with 128 + SIGKILL. A plain child is ended the same way."""
    import resource
    import signal
    import sys
    import time

    def spent():
        used = resource.getrusage(resource.RUSAGE_CHILDREN)
        return used.ru_utime + used.ru_stime
    spin = [sys.executable, "-I", "-S", "-c", "while True:\n    pass\n"]
    for argv in (pinned.contained(spin, keep=[tmp_path]), spin):
        child = subprocess.Popen(argv)
        time.sleep(2.0)
        before = spent()
        code = pinned.end(child)
        assert spent() - before > 1.0
        assert code == (128 + signal.SIGKILL if argv[0].endswith("bwrap") else -signal.SIGKILL)


@pytest.mark.parametrize("stop", [KeyboardInterrupt, SystemExit])
def test_q32_an_interrupt_in_a_run_over_the_cap_passes_unchanged_and_is_never_a_failed_attempt(site, monkeypatch,
                                                                                               stop):
    """Pass 10e (the review's MEDIUM 2): run_arm's children spent more than the cap, then the run was interrupted
    (Ctrl-C) or asked to exit: the interrupt reaches the caller unchanged, not as a failed attempt. A rehearsal
    leaves its start line alone (Correction 43 reads it as an interrupted rehearsal, by design); a look interrupted
    before its valid line writes nothing after its complete line and can be run again."""
    spend = {"t": 0.0}
    monkeypatch.setattr(final, "_children_cpu", lambda: spend["t"])

    def interrupted():
        fake = Fake(site)
        real = fake.run_arm

        def arm(name, world):
            if name == "P2":
                spend["t"] += 1.5                    # over the test thresholds' cap of 1 CPU second
                raise stop()
            return real(name, world)
        fake.run_arm = arm
        return fake
    ledger, output = site.scratch("M1-L1")
    with pytest.raises(stop):
        final.rehearse("M1-L1", interrupted().harness(), mechanism="M1", ledger=ledger, out=output, repo=site.work,
                       clock=Clock(NOW - 3600))
    assert [r["event"] for r in seal.read_ledger(ledger)] == ["start"] and not output.exists()
    line = completed(site)
    before = site.ledger.read_bytes()
    with pytest.raises(stop):
        run(site, line, interrupted())
    assert site.ledger.read_bytes() == before and not site.out.exists()
    assert run(site, line, Fake(site))["result"]["verdict"] == "supported"


def test_nothing_the_tools_write_holds_a_home_path_a_user_name_or_a_host_name(site, monkeypatch, capsys):
    """Pass 10e (the review's finding 6): the ledger, the outputs and the verify report are pushed to a public
    repository. A rehearsal, a look and `seal verify` run with HOME, USER, LOGNAME and the host name set to canaries,
    and an arm's error and the harness's description carry every such value (the canaries, this machine's real
    home, user and host, the checkout, the temporary repository); none of them appears in any ledger line, output
    file or the report, where the error and the description arrive with fixed words in their place."""
    import platform
    import pwd
    import socket
    pinned.system()                                  # read once per process, as a real run reads it at its start
    real = pwd.getpwuid(os.getuid())
    host = socket.gethostname()
    canary = {"HOME": "/home/zqxcanaryhome", "USER": "zqxcanaryuser", "LOGNAME": "zqxcanarylogname"}
    for key, value in canary.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(socket, "gethostname", lambda: "zqxcanaryhost")
    monkeypatch.setattr(platform, "node", lambda: "zqxcanaryhost")
    words = [*canary.values(), "zqxcanaryhost", real.pw_dir, real.pw_name, host, str(final.SOURCE)]
    leak = (f"failed in {canary['HOME']}/x and {real.pw_dir}/y as {canary['USER']}, {canary['LOGNAME']} and "
            f"{real.pw_name} on zqxcanaryhost and {host}, from {final.SOURCE}/src and {site.work}")

    def leaky():
        fake = Fake(site)
        real_arm, failed = fake.run_arm, []

        def arm(name, world):
            if name == "C1" and not failed:
                failed.append(name)
                raise RuntimeError(leak)
            return real_arm(name, world)
        fake.run_arm = arm
        return fake.harness(describe=lambda context, runs, verdict: {"note": leak})
    ledger, output = site.scratch("M1-L1")
    final.rehearse("M1-L1", leaky(), mechanism="M1", ledger=ledger, out=output, repo=site.work, clock=Clock(NOW - 3600))
    line = seal.open_look(look="M1-L1", mechanism="M1", note="the look", rehearsal_ledger=ledger,
                          rehearsal_output=output, repo=site.work, clock=Clock(NOW))
    site.commit("open", seal.LEDGER_NAME)
    site.push(NOW + 60)
    clock = Clock(seal.round_time(line["round"]) + 5)
    seal.complete_look(line["digest"], repo=site.work, sleep=clock.sleep, clock=clock)
    done = final.look(line["digest"], leaky(), out=site.out, repo=site.work,
                      clock=Clock(seal.round_time(line["round"]) + 600))
    assert done["result"]["verdict"] == "supported" and done["set"]["reruns"][0]["arm"] == "C1"
    capsys.readouterr()
    seal.main(["verify", "--repo", str(site.work)])
    report = capsys.readouterr().out
    written = [ledger.read_text(), output.read_text(), site.ledger.read_text(), site.out.read_text(), report]
    assert report.strip() and "verify-look look=M1-L1" in report
    for text in written:
        for word in words:
            assert word.lower() not in text.lower(), (word, text[:300])
    scrubbed = json.loads(site.out.read_text())
    assert "~/y" in scrubbed["descriptive"]["note"] and "<user>" in scrubbed["descriptive"]["note"]
    assert "<host>" in scrubbed["reruns"][0]["error"] and "<checkout>/src" in scrubbed["reruns"][0]["error"]
    assert scrubbed["entry"] == {"via": "session", "isolated": False, "tool_imports": "relative"}
    assert " sha256:" in scrubbed["system"]["executable"] and not scrubbed["system"]["executable"].startswith("/")


def test_a_rehearsal_refuses_a_ledger_that_is_a_checkouts_look_ledger_or_lies_in_any_git_work_tree(site, tmp_path):
    """Pass 10e (the review's LOW): a rehearsal's scratch ledger is never any checkout's look ledger (by its name,
    docs/quality/evidence/mcs_final_uses.jsonl, wherever it lies) nor any file inside a git work tree; nothing is
    written."""
    named = tmp_path / "other" / seal.LEDGER_NAME
    named.parent.mkdir(parents=True)
    clone = tmp_path / "clone"
    subprocess.run(["git", "init", "-q", str(clone)], check=True)
    for ledger, words in ((named, "never the look ledger$"), (clone / "scratch.jsonl", f"inside the git work tree {clone}")):
        with pytest.raises(seal.Refused, match=words):
            final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger, out=tmp_path / "o.json",
                           repo=site.work, clock=Clock(NOW - 3600))
        assert not ledger.exists() and not (tmp_path / "o.json").exists()


def test_a_control_the_harness_declares_beyond_the_registered_list_and_does_not_return_voids_the_run(site):
    """Pass 10e (the review's LOW): a declared control the harness does not return voids the look and the rehearsal
    like a registered one ("registered"); the rehearsal's own V8-XC1 to XC4 are owed only at a rehearsal."""
    names = final.REGISTERED_CONTROLS + final.REHEARSAL_CONTROLS + ("V12",)

    def harness():
        return final.Harness(**{**Fake(site).harness().__dict__, "control_names": names})
    rehearsal = final.rehearse("M1-L1", harness(), mechanism="M1", ledger=site.tmp / "r.jsonl", out=site.tmp / "r.json",
                               repo=site.work, clock=Clock(NOW - 3600))
    line = completed(site)
    done = final.look(line["digest"], harness(), out=site.out, repo=site.work,
                      clock=Clock(seal.round_time(line["round"]) + 600))
    for set_line in (rehearsal["set"], done["set"]):
        assert set_line["event"] == "void" and set_line["failed"] == ["registered"]
        assert set_line["problems"] == ["the harness did not return the declared control V12"]


def test_a_product_module_held_from_the_start_counts_only_for_a_run_through_the_command_line(site, monkeypatch):
    """The absolute check against the relative one: a product module the process held before the run is not counted
    for a run called from a Python session (a test session may hold others), and voids a run that came through the
    command line (`entry` given), whose count starts at the interpreter's start."""
    monkeypatch.setattr(final, "_product_modules", lambda: set(final.TOOL_PRODUCT) | {"neuroscifi.instance.beliefs"})
    session = final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=site.tmp / "a.jsonl",
                             out=site.tmp / "a.json", repo=site.work, clock=Clock(NOW - 3600))
    assert session["set"]["event"] == "valid"
    command = final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=site.tmp / "b.jsonl",
                             out=site.tmp / "b.json", repo=site.work, clock=Clock(NOW - 3600), entry={})
    assert command["set"]["event"] == "void" and command["set"]["failed"] == ["tool_imports"]
    assert "the tool's process loaded the product module neuroscifi.instance.beliefs during the run" in \
        command["set"]["problems"]


def test_the_command_line_refuses_an_interpreter_not_in_isolated_mode(site, capsys):
    """This test session runs without -I, so main() refuses before anything else, writing nothing."""
    import sys
    assert not sys.flags.isolated
    ledger, output = site.scratch("M1-L1")
    argv = ["rehearse", "--look", "M1-L1", "--mechanism", "M1", "--ledger", str(ledger), "--beacon", "rehearsal",
            "--freeze", git(site.work, "rev-parse", "HEAD"), "--out", str(output), "--repo", str(site.work)]
    assert final.main(argv, build=lambda r, c: Fake(site).harness(), roots=[], clock=Clock(NOW - 3600)) == 2
    assert "run the look tool as `python -I -m neuroscifi.acceptance.mcs.final" in capsys.readouterr().err
    assert not ledger.exists() and not output.exists()
