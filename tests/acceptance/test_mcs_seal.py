"""acceptance/mcs/seal.py: sealed sets by construction, every protection a refusal. The drand arithmetic on known
rounds; the preregistered look names; the refusals before an open line (a name not preregistered, a second open
look, a dirty tree, a freeze the remote itself does not show, a remote that is not GitHub, a changed
preregistration, no generator, a thresholds file that fails a check of EVALUATION_PLAN 10.1, no rehearsal that ran to
a result at the freeze; no margin to choose); the refusals before a completing line (no witness, a push witnessed too
late, the line gone from the remote, local time before the round, another numpy, a tree or generator that is not
the freeze, relays that disagree, a margin that is not the rule's, the 7-day limit), and which of them may be retried
and which close the line; abandon, of an open or a completed look without a result, with the output's hash; verify,
with the set drawn again, the result line, the output file and the rehearsal record; and the seed's fixed encoding.
No test reaches the network: tests/conftest.py replaces seal._fetch and seal._activity with failures and lets
seal._ls_remote ask only a local path; these tests give them fakes (a bare repository stands for GitHub). The site
(the frozen repository with the measurement package, the thresholds file and the rehearsal) is test_mcs_final's."""
import hashlib
import json
import math
import platform
import shutil
import sys
from types import SimpleNamespace
import urllib.error

import numpy as np
import pytest
from test_mcs_final import (FAIL, GH, NOW, SMALL, Fake, confirmation_file, forget_kept_draws, write_thresholds,  # noqa: F401,E501
                            kept_draws, make_site, rehearsed, small, thresholds_file)
from test_mcs_final import run as final_run

from neuroscifi.acceptance.mcs import confirmation, final, pinned, seal, stats, thresholds
from neuroscifi.acceptance.mcs.worlds import draws
from neuroscifi.acceptance.mcs.worlds.streams import Domain

# drand round 1 of the default chain, as api.drand.sh and drand.cloudflare.com both served it (checked by hand on
# 2026-11-30): its randomness is the SHA-256 of its signature.
ROUND_1 = {"round": 1, "randomness": "101297f1ca7dc44ef6088d94ad5fb7ba03455dc33d53ddb412bbc4564ed986ec",
           "signature": "8d61d9100567de44682506aea1a7a6fa6e5491cd27a0a0ed349ef6910ac5ac20ff7bc3e09d7c046566c9f7f3c6f3b"
                        "10104990e7cb424998203d8f7de586fb7fa5f60045417a432684f85093b06ca91c769f0e7ca19268375e659c2a23"
                        "52b4655",
           "previous_signature": "176f93498eac9ca337150b46d21dd58673ea4e3581185f869672e59fa4cb390a"}
NAMES = "### Look names\n\n```text\nM1-L1\nM1-L2\nM1-L1-R1\n```\n"
PREREG = "conditions, margins, n = 40\n\n" + NAMES


def beacon(r, signature=b"look"):
    sig = hashlib.sha256(signature + str(r).encode()).hexdigest() * 3
    return {"round": r, "randomness": hashlib.sha256(bytes.fromhex(sig)).hexdigest(), "signature": sig,
            "previous_signature": hashlib.sha256(b"previous" + str(r).encode()).hexdigest()}


class Clock:
    def __init__(self, t):
        self.t, self.slept = float(t), []

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.t += seconds


def git(repo, *args):
    import subprocess
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def site(tmp_path, monkeypatch):
    """test_mcs_final's site, with every relay's answer recorded (`answers`, `calls`)."""
    s = make_site(tmp_path, monkeypatch)
    s.answers, s.calls = {}, []

    def fetch(url, timeout):
        s.calls.append(url)
        host, r = url.split("/")[2], int(url.rsplit("/", 1)[1])
        return json.dumps(s.answers.get(host, beacon)(r)).encode()
    monkeypatch.setattr(seal, "_fetch", fetch)
    return s


def open_(s, clock=NOW, rehearse=True, **kw):
    """seal open with the rehearsal record of the current freeze (rehearse=False: the scratch paths of no rehearsal,
    for a refusal that must come before that check)."""
    look = kw.pop("look", "M1-L1")
    ledger, output = rehearsed(s, look) if rehearse else s.scratch(look)
    args = {"look": look, "mechanism": "M1", "note": "first sealed look at M1", "repo": s.work, "clock": Clock(clock),
            "rehearsal_ledger": ledger, "rehearsal_output": output, **kw}
    return seal.open_look(**args)


def lines(s):
    return [json.loads(x) for x in s.ledger.read_text().splitlines()] if s.ledger.exists() else []


def published(s, push_at=None, **kw):
    """Open M1-L1, commit the line alone and push it (witnessed at push_at, default a minute after)."""
    line = open_(s, **kw)
    s.commit("open M1-L1", seal.LEDGER_NAME)
    s.push(NOW + 60 if push_at is None else push_at)
    return line


def complete(s, digest, at=None, **kw):
    clock = Clock(seal.round_time(lines(s)[0]["round"]) + 5 if at is None else at)
    return seal.complete_look(digest, repo=s.work, sleep=clock.sleep, clock=clock, **kw)


def refused(s, words, call):
    before = s.ledger.read_bytes() if s.ledger.exists() else None
    with pytest.raises(seal.Refused, match=words):
        call()
    assert (s.ledger.read_bytes() if s.ledger.exists() else None) == before




# ---- drand rounds ----------------------------------------------------------------------------------------------------

def test_the_round_arithmetic_on_known_rounds():
    assert seal.round_at(seal.GENESIS) == 1 and seal.round_time(1) == seal.GENESIS == 1595431050
    assert seal.round_at(seal.GENESIS + 29.9) == 1 and seal.round_at(seal.GENESIS + 30) == 2
    assert seal.round_at(seal.GENESIS - 1) == 0
    assert seal.round_at(1796050029) == 6687300            # api.drand.sh's latest round at that second (by hand)
    assert seal.round_time(6687300) == 1796050020
    assert seal.earliest_round(seal.GENESIS + 100, 600) == 25       # 24 * 30 = 720 >= 700 > 23 * 30
    assert seal.earliest_round(seal.GENESIS, 30) == 2               # published exactly at the margin: admissible
    assert seal.earliest_round(1796050079) == 6687422 and seal.round_time(6687422) == 1796053680   # ARCH 16.3
    assert seal.MARGIN == 3600 and seal.PUSH_LEAD == 60
    assert seal.round_url(7) == f"https://api.drand.sh/{seal.CHAIN_HASH}/public/7"
    assert seal.RELAYS == ("api.drand.sh", "drand.cloudflare.com")
    for bad in (lambda: seal.earliest_round(seal.GENESIS, 0), lambda: seal.round_time(0),
                lambda: seal.round_url(5, "evil.example/x?"), lambda: seal.round_url(5, "localhost:8080"),
                lambda: seal.round_at(float("nan"))):
        with pytest.raises(ValueError):
            bad()


def test_the_network_is_guarded_in_every_test():
    with pytest.raises(pytest.fail.Exception, match="drand beacon"):
        seal._fetch(seal.round_url(1), 1)
    with pytest.raises(pytest.fail.Exception, match="activity record"):
        seal._activity("lane/sealed", "refs/heads/main")
    with pytest.raises(pytest.fail.Exception, match="over the network"):
        seal._ls_remote(GH, "main")


def test_a_real_round_passes_the_beacon_checks_on_both_relays(monkeypatch):
    asked = []
    monkeypatch.setattr(seal, "_fetch", lambda url, timeout: asked.append(url) or json.dumps(ROUND_1).encode())
    clock = Clock(seal.round_time(1) + 5)
    assert seal.agreed_round(1, sleep=clock.sleep, clock=clock) == {**ROUND_1, "relays": list(seal.RELAYS)}
    assert asked == [seal.round_url(1, host) for host in seal.RELAYS] and clock.slept == []


def test_fetch_refuses_before_the_round_then_asks_until_it_is_published(monkeypatch):
    answers = [urllib.error.HTTPError("u", 425, "Too Early", {}, None), ConnectionResetError("reset"),
               b"<html>", json.dumps(beacon(40)).encode()]

    def fetch(url, timeout):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(seal, "_fetch", fetch)
    early = Clock(seal.round_time(40) - 1)
    with pytest.raises(seal.Refused, match="nothing is fetched before the round's time"):
        seal.fetch_round(40, sleep=early.sleep, clock=early)
    assert len(answers) == 4 and early.slept == []
    clock = Clock(seal.round_time(40))
    assert seal.fetch_round(40, retry=5, sleep=clock.sleep, clock=clock)["round"] == 40
    assert clock.slept == [5, 5, 5] and answers == []


def test_fetch_gives_up_after_the_wait(monkeypatch):
    def fetch(url, timeout):
        raise urllib.error.URLError("unreachable")
    monkeypatch.setattr(seal, "_fetch", fetch)
    clock = Clock(seal.round_time(40))
    with pytest.raises(seal.Refused, match="could not be fetched"):
        seal.fetch_round(40, wait=60, retry=5, sleep=clock.sleep, clock=clock)
    assert sum(clock.slept) == 60


@pytest.mark.parametrize("answer, words", [
    ({**beacon(41), "round": 41}, "answered round 41"),
    ({**beacon(40), "randomness": "00" * 32}, "not the SHA-256 of its signature"),
    ({"round": 40, "randomness": "zz"}, "well-formed"),
    ({k: v for k, v in beacon(40).items() if k != "previous_signature"}, "previous signature"),
])
def test_a_wrong_answer_is_refused_at_once(monkeypatch, answer, words):
    monkeypatch.setattr(seal, "_fetch", lambda url, timeout: json.dumps(answer).encode())
    clock = Clock(seal.round_time(40))
    with pytest.raises(seal.Refused, match=words):
        seal.fetch_round(40, sleep=clock.sleep, clock=clock)
    assert clock.slept == []


@pytest.mark.parametrize("forged", [lambda r: beacon(r, b"made up"),                 # a self-consistent forgery
                                    lambda r: {**beacon(r), "previous_signature": "ab" * 32}])
def test_the_two_relays_must_agree(monkeypatch, forged):
    def fetch(url, timeout):
        r = int(url.rsplit("/", 1)[1])
        return json.dumps(forged(r) if "cloudflare" in url else beacon(r)).encode()
    monkeypatch.setattr(seal, "_fetch", fetch)
    clock = Clock(seal.round_time(40))
    with pytest.raises(seal.Refused, match="do not give the same round"):
        seal.agreed_round(40, sleep=clock.sleep, clock=clock)


# ---- the preregistered look names ------------------------------------------------------------------------------------

def test_look_names_are_one_fenced_block_under_the_fixed_heading():
    assert seal.look_names(PREREG) == ("M1-L1", "M1-L2", "M1-L1-R1")
    assert seal.look_names(PREREG.encode()) == ("M1-L1", "M1-L2", "M1-L1-R1")
    for text, words in (("no list at all\n", "no heading"), (PREREG + NAMES, "more than one heading"),
                        ("### Look names\n\nM1-L1\n", "fenced block"),
                        ("### Look names\n```\nM1-L1\n", "not closed"),
                        ("### Look names\n```\nM1-L1\nM1-L1\n```\n", "without repeats"),
                        ("### Look names\n```\nM1 L1\n```\n", "letters, digits"),
                        ("### Look names\n```\n```\n", "at least one"),
                        ("## Look names\n```\nM1-L1\n```\n", "no heading")):
        with pytest.raises(seal.Refused, match=words):
            seal.look_names(text)



def test_the_repair_blocks_are_two_fenced_blocks_each_possibly_empty():
    """PREREGISTRATION 11, Correction 42: "### Second-look repairs" and "### Second-look repair differences"."""
    def text(repairs="", differences=""):
        return (NAMES + "\n### Second-look repairs\n\n```\n" + repairs + "```\n\n"
                "### Second-look repair differences\n\n```\n" + differences + "```\n")
    assert seal.repair_blocks(text()) == ((), ())
    assert seal.repair_blocks(text("scripts/bench_mcs_a.py\nsrc/x.py\n", "conditions.FA.upper\n").encode()) == (
        ("scripts/bench_mcs_a.py", "src/x.py"), ("conditions.FA.upper",))
    for bad, words in ((text("a\na\n"), "each once"), (text("", "a b\n"), "without spaces"),
                       (NAMES, "no heading '### Second-look repairs'"),
                       (text() + "### Second-look repairs\n```\n```\n", "more than one heading"),
                       (NAMES + "### Second-look repairs\n```\nx\n", "not closed")):
        with pytest.raises(seal.Refused, match=words):
            seal.repair_blocks(bad)


# ---- open ------------------------------------------------------------------------------------------------------------

def test_open_writes_one_line_committing_to_the_round_an_hour_ahead(site):
    line = open_(site, clock=NOW + 0.9)
    assert lines(site) == [line]
    assert line["event"] == "open" and line["look"] == "M1-L1" and line["mechanism"] == "M1"
    head = git(site.work, "rev-parse", "HEAD")
    assert line["freeze_commit"] == head == line["remote_head"]
    assert (line["repository"], line["remote_url"], line["branch"]) == ("lane/look", GH, "main")
    assert line["preregistration"] == seal.PREREGISTRATION_NAME
    assert line["preregistration_sha256"] == hashlib.sha256((site.work / seal.PREREGISTRATION_NAME).read_bytes()
                                                            ).hexdigest()
    assert line["generator"] == {f"{seal.GENERATOR_NAME}/{p.name}": hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in (final.SOURCE / seal.GENERATOR_NAME).glob("*.py")}
    assert line["thresholds_sha256"] == hashlib.sha256((site.work / thresholds.NAME).read_bytes()).hexdigest()
    ledger, output = site.scratch("M1-L1")
    start, valid, result = [json.loads(x) for x in ledger.read_text().splitlines()]
    assert start["event"] == "start" and start["freeze_commit"] == line["freeze_commit"]       # Correction 43
    assert line["rehearsal"] == {"digest": result["digest"], "output_sha256": hashlib.sha256(output.read_bytes()
                                                                                             ).hexdigest(),
                                 "verdict": "supported", "set_digest": valid["set_digest"],
                                 "arm_digests": valid["arm_digests"], "voids": [],
                                 "product_files": result["pins"]["product_sha256"],             # Correction 45
                                 "runtime": pinned.runtime(),                                   # Correction 46
                                 "system": pinned.system()}                                     # Q34
    assert line["confirmation_sha256"] == hashlib.sha256((site.work / confirmation.NAME).read_bytes()).hexdigest()
    assert line["numpy"] == np.__version__ and line["margin_seconds"] == 3600
    assert line["python"] == platform.python_version() and line["platform"] == pinned.machine()
    assert line["platform"].startswith(f"{sys.platform};{platform.machine()};")
    assert line["at"] == "2026-11-30T12:00:07Z"
    assert line["round"] == seal.earliest_round(math.floor(NOW), 3600)
    assert seal.round_time(line["round"]) >= NOW + 3600 > seal.round_time(line["round"] - 1)
    assert line["push_by"] == seal._iso(seal.round_time(line["round"]) - 60)
    assert line["chain_hash"] == seal.CHAIN_HASH and line["note"] == "first sealed look at M1"
    assert line["digest"] == seal.line_digest(line)


def test_open_has_no_margin_to_choose(site):
    with pytest.raises(TypeError):
        open_(site, rehearse=False, margin=600)
    with pytest.raises(SystemExit):
        seal.main(["open", "--look", "M1-L1", "--mechanism", "M1", "--note", "x", "--margin", "600",
                   "--repo", str(site.work)])
    assert lines(site) == []


def test_open_refuses_a_name_that_is_not_preregistered(site):
    refused(site, "not a preregistered look name", lambda: open_(site, rehearse=False, look="M1-L9"))
    (site.work / seal.PREREGISTRATION_NAME).write_text("conditions, margins, n = 40\n")
    site.commit("drop the list")
    site.push(NOW - 3600)
    refused(site, "no heading", lambda: open_(site, rehearse=False))


def test_open_refuses_a_blank_note_or_name(site):
    for kw, words in (({"note": "  "}, "note"), ({"look": ""}, "look"), ({"mechanism": "b\nc"}, "one line")):
        refused(site, words, lambda: open_(site, rehearse=False, **kw))


def test_open_refuses_a_tree_that_is_not_the_freeze(site):
    (site.work / "scratch.txt").write_text("x")
    refused(site, "uncommitted changes", lambda: open_(site, rehearse=False))
    (site.work / "scratch.txt").unlink()
    first = git(site.work, "rev-parse", "HEAD")
    (site.work / "mechanism.py").write_text("x = 1\n")
    site.commit("after the freeze")
    site.push(NOW - 3600)
    refused(site, "differs from the freeze commit", lambda: open_(site, rehearse=False, freeze=first))


def test_open_refuses_a_freeze_the_remote_does_not_show_even_with_a_faked_local_ref(site):
    (site.work / "mechanism.py").write_text("x = 1\n")
    site.commit("not pushed")
    git(site.work, "update-ref", "refs/remotes/origin/main", "HEAD")      # the attack of critique2.md CRITICAL 1.4
    refused(site, "not on the remote's main", lambda: open_(site, rehearse=False))
    site.push(NOW - 3600)
    assert open_(site)["freeze_commit"] == git(site.work, "rev-parse", "HEAD")


def test_open_refuses_a_remote_head_this_checkout_does_not_have(site, tmp_path):
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(site.bare), str(other))
    (other / "x.txt").write_text("x")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "elsewhere")
    git(other, "push", "-q", "origin", "main")
    refused(site, "git fetch first", lambda: open_(site, rehearse=False))


def test_the_remote_is_asked_without_any_local_git_rewrite(site, tmp_path, monkeypatch):
    """An `insteadOf` in the global or the checkout's git configuration could send ls-remote to a repository the
    agent controls. _ls_remote runs with no global or system configuration and outside the checkout."""
    import subprocess
    decoy = tmp_path / "decoy"
    decoy.mkdir()
    config = tmp_path / "gitconfig"
    config.write_text(f'[url "{site.bare}"]\n\tinsteadOf = {decoy}\n')
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    git(site.work, "config", f"url.{site.bare}.insteadOf", str(decoy))
    assert subprocess.run(["git", "ls-remote", str(decoy)], cwd=site.work, capture_output=True).returncode == 0
    with pytest.raises(seal.Refused, match="could not be asked"):
        seal._ls_remote(str(decoy), "main")
    assert seal._ls_remote(str(site.bare), "main") == git(site.work, "rev-parse", "HEAD")
    assert seal._ls_remote(str(site.bare), "absent") is None


def test_open_refuses_a_remote_that_is_not_github(site):
    git(site.work, "remote", "set-url", "origin", str(site.bare))
    refused(site, "not on GitHub: a look needs a witness", lambda: open_(site, rehearse=False))
    assert seal.github_repository("git@github.com:o/r.git") == "o/r"
    assert seal.github_repository("ssh://git@github.com/o/r") == "o/r"
    for bad in ("https://github.com.evil.example/o/r", "https://gitlab.com/o/r.git", "/srv/r.git"):
        with pytest.raises(seal.Refused, match="not on GitHub"):
            seal.github_repository(bad)


def test_open_refuses_a_preregistration_that_is_not_the_frozen_one(site):
    git(site.work, "update-index", "--assume-unchanged", seal.PREREGISTRATION_NAME)    # the tree looks clean
    (site.work / seal.PREREGISTRATION_NAME).write_text(PREREG + "n = 20\n")
    refused(site, "not the one committed in the freeze commit", lambda: open_(site, rehearse=False))


def test_open_refuses_a_freeze_without_the_generator(site):
    git(site.work, "rm", "-q", "-r", seal.GENERATOR_NAME)
    site.commit("no generator")
    site.push(NOW - 3600)
    refused(site, "has no file in the freeze commit", lambda: open_(site, rehearse=False))


@pytest.mark.parametrize("change, words", [
    (lambda d: d.update(cap=45), "the cap 45"),
    (lambda d: d["fixed"].update(delta=0.004), "fixed is not PREREGISTRATION 7"),
    (lambda d: d["sizes"].update({"B-correct": 40}), "not the generator's"),
    (lambda d: d["leak_audit"]["M1-L1"].update(alarms=2), "does not allow a look"),
    (lambda d: d["n"]["M1-L1"].update({"B-mixed": 50}), "not the formula's"),
])
def test_open_refuses_a_thresholds_file_that_fails_a_check_before_any_level_is_spent(site, change, words):
    """Correction 21: a look whose n is wrong or above the cap spends nothing."""
    data = thresholds_file()
    change(data)
    write_thresholds(site, data)
    site.commit("part 2, wrong")
    site.push(NOW - 3600)
    refused(site, words, lambda: open_(site, rehearse=False))
    assert stats.next_look_alpha(lines(site), "M1") == stats.FIRST_LOOK


def test_open_refuses_a_freeze_without_the_thresholds_file_or_a_product_file(site):
    git(site.work, "rm", "-q", thresholds.NAME)
    site.commit("no part 2 yet")
    site.push(NOW - 3600)
    refused(site, "mcs_thresholds.json is not in the freeze commit", lambda: open_(site, rehearse=False))
    write_thresholds(site, thresholds_file())
    git(site.work, "rm", "-q", "src/neuroscifi/mcs/plasticity.py")      # the mechanism: nothing to derive from
    site.commit("part 2, but a product file missing")
    site.push(NOW - 3000)
    ledger, output = site.scratch("M1-L1")
    ledger.write_text("")
    refused(site, "importing neuroscifi.mcs.session at the freeze .* failed", lambda: open_(site, rehearse=False))


def test_open_refuses_without_a_rehearsal_that_ran_to_a_result_at_the_freeze(site):
    refused(site, "no rehearsal of M1-L1 that ran to a result", lambda: open_(site, rehearse=False))
    ledger, output = site.scratch("M1-L1")
    fake = Fake(site)
    fake.controls_["V1"] = FAIL                              # a void rehearsal does not count
    final.rehearse("M1-L1", fake.harness(), mechanism="M1", ledger=ledger, out=output, repo=site.work,
                   clock=Clock(NOW - 3600))
    assert [json.loads(x)["event"] for x in ledger.read_text().splitlines()] == ["start", "void", "result"]
    refused(site, "no rehearsal of M1-L1 that ran to a result", lambda: open_(site, rehearse=False))
    ledger, output = rehearsed(site)
    good = ledger.read_text()
    rows = [json.loads(x) for x in good.splitlines()]
    for change, words in ((lambda: output.write_bytes(output.read_bytes() + b" "), "does not hash"),
                          (lambda: ledger.write_text(good.replace('"supported"', '"inconclusive"')), "altered"),
                          (lambda: ledger.write_text("".join(json.dumps(r) + "\n" for r in rows[:2])), "ran to a result")):
        change()
        refused(site, words, lambda: open_(site, rehearse=False))
        rehearsed(site)
    bent = dict(rows[2], n={**SMALL, "B-mixed": 50})
    bent["digest"] = seal.line_digest(bent)
    ledger.write_text(json.dumps(rows[0]) + "\n" + json.dumps(rows[1]) + "\n" + json.dumps(bent) + "\n")
    refused(site, "n is not the thresholds file's", lambda: open_(site, rehearse=False))


def test_open_refuses_a_rehearsal_made_at_another_commit(site):
    ledger, output = rehearsed(site)
    old = (ledger.read_text(), output.read_bytes())
    site.write("docs/mcs/NOTES.md", "a document\n")            # pins unchanged; the rehearsal seed is the commit's
    site.commit("a note")
    site.push(NOW - 3600)
    ledger.write_text(old[0])
    output.write_bytes(old[1])
    refused(site, "do not record this freeze commit", lambda: open_(site, rehearse=False))
    rows = [json.loads(x) for x in old[0].splitlines()]       # lines that claim this commit: the set gives them away
    for r in rows:
        r["freeze_commit"] = git(site.work, "rev-parse", "HEAD")
        r["digest"] = seal.line_digest(r)
    ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    refused(site, "not the freeze's rehearsal set drawn again", lambda: open_(site, rehearse=False))
    ledger.write_text(old[0])
    site.write("src/neuroscifi/mcs/contracts.py", "# another mechanism\n")   # pins changed, the confirmation's too
    record = confirmation_file((site.work / thresholds.NAME).read_text())
    record["pins"]["product_sha256"]["src/neuroscifi/mcs/contracts.py"] = hashlib.sha256(
        b"# another mechanism\n").hexdigest()
    site.write(confirmation.NAME, json.dumps(record))
    site.commit("another mechanism")
    site.push(NOW - 3000)
    refused(site, "do not record this freeze commit", lambda: open_(site, rehearse=False))


def test_a_void_rehearsal_at_an_earlier_freeze_is_cleared_by_the_new_freeze(site):
    """Correction 33: a void for anything but an arm failing twice is cleared only by a new freeze, and then it is."""
    ledger, output = site.scratch("M1-L1")
    fake = Fake(site)
    fake.controls_["V3"] = FAIL
    final.rehearse("M1-L1", fake.harness(), mechanism="M1", ledger=ledger, out=output, repo=site.work,
                   clock=Clock(NOW - 7200))
    void = ledger.read_text()
    site.write("docs/mcs/HARNESS.md", "the planted gain repaired\n")         # a new freeze, a new rehearsal set
    site.commit("a new freeze")
    site.push(NOW - 5000)
    output.unlink()
    final.rehearse("M1-L1", Fake(site).harness(), mechanism="M1", ledger=ledger, out=output, repo=site.work,
                   clock=Clock(NOW - 3600))
    assert ledger.read_text().startswith(void)                               # the void stays in the scratch ledger
    line = seal.open_look(look="M1-L1", mechanism="M1", note="after the repair", rehearsal_ledger=ledger,
                          rehearsal_output=output, repo=site.work, clock=Clock(NOW))
    assert line["rehearsal"]["voids"] == []


def test_one_look_open_at_a_time_and_one_look_per_name(site):
    first = open_(site)
    refused(site, "'M1-L1' is still open", lambda: open_(site, rehearse=False, look="M1-L2"))
    seal.abandon_look(first["digest"], note="the harness failed its rehearsal", repo=site.work, clock=Clock(NOW))
    refused(site, "already has a look named 'M1-L1'", lambda: open_(site, rehearse=False))
    data = thresholds_file()
    data["n"]["M1-L2"], data["derivation"]["M1-L2"] = data["n"]["M1-L1"], data["derivation"]["M1-L1"]
    data["leak_audit"]["M1-L2"] = data["leak_audit"]["M1-L1"]
    write_thresholds(site, data)
    site.commit("part 2 for M1-L2", thresholds.NAME, thresholds.LEAK_AUDIT_FILE.format("M1-L2"))
    site.push(NOW - 3000)
    refused(site, "abandoned: unsupported", lambda: open_(site, rehearse=False, look="M1-L2"))   # Correction 15
    with site.ledger.open("a") as fh:
        fh.write("not json\n")
    refused(site, "edited by hand", lambda: open_(site, rehearse=False, look="M1-L1-R1"))


def rewrite(s, rows):
    s.ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))


def redigest(row, **change):
    out = {**{k: v for k, v in row.items() if k != "digest"}, **change}
    out["digest"] = seal.line_digest(out)
    return out


def test_look_names_are_opened_in_their_order(site):
    """Correction 40: M1-L2 only after M1-L1's open line; M1-L1 not when the mechanism already has an open line; a
    replication only when its base look is in the ledger. All refused by admit(), before any rehearsal is read."""
    refused(site, "M1-L2 follows M1-L1, which has no open line in the ledger",
            lambda: open_(site, rehearse=False, look="M1-L2"))
    refused(site, "M1-L1-R1 repeats M1-L1, which has no open line in the ledger",
            lambda: open_(site, rehearse=False, look="M1-L1-R1"))
    first = open_(site)
    seal.abandon_look(first["digest"], note="x", repo=site.work, clock=Clock(NOW))
    o, a = lines(site)
    other = redigest(o, look="M1-L2")
    rewrite(site, [other, redigest(a, look="M1-L2", opens=other["digest"])])   # an altered tool's M1-L2 alone
    refused(site, "M1-L1 is the first look, and M1 already has an open line", lambda: open_(site, rehearse=False))


def test_rehearsal_voids_reads_the_runs_of_a_scratch_ledger():
    """Corrections 33 and 43, on lines written by hand: what counts as a void rehearsal of a look at a freeze."""
    def r(event, look="M1-L1", freeze="f" * 40, **kw):
        return {"event": event, "look": look, "rehearsal": True, "freeze_commit": freeze, **kw}
    F = "f" * 40
    cases = [
        ([r("start"), r("valid"), r("result")], []),
        ([r("start"), r("valid")], [["interrupted"]]),             # stopped after its valid line (the ruling)
        ([r("start"), r("valid"), r("start"), r("valid"), r("result")], [["interrupted"]]),
        ([r("start"), r("void", failed=["rerun"]), r("result")], [["rerun"]]),
        ([r("start"), r("start"), r("valid"), r("result")], [["interrupted"]]),            # the first never finished
        ([r("start")], [["interrupted"]]),                                                  # the last never finished
        ([r("start"), r("valid", look="M1-L2"), r("result", look="M1-L2")], [["interrupted"]]),  # another look's line
        ([r("start", freeze="e" * 40), r("void", freeze="e" * 40, failed=["V1"])], []),     # another freeze
        ([r("start", replay="d" * 64), r("void", failed=["torn"], torn="0" * 64, replay="d" * 64)], []),   # a replay
        ([r("start", replay="d" * 64)], []),                                                # an interrupted replay
        ([r("void", look=None, freeze=None, failed=["torn"], torn="0" * 64)], [["torn"]]),  # no start line before it
        ([r("start", look="M1-L2"), r("void", look="M1-L2", failed=["torn"], torn="0" * 64)], []),   # another look's
        ([r("start"), r("void", failed=["torn"], torn="0" * 64)], [["torn"]]),
    ]
    for rows, want in cases:
        assert seal.rehearsal_voids(rows, "M1-L1", F) == want, rows


def scratch_rows(ledger):
    return [json.loads(x) for x in ledger.read_text().splitlines()]


@pytest.mark.parametrize("bend, words", [
    (lambda v, r: (redigest(v, freeze_commit="0" * 40), r), "do not record this freeze commit"),
    # a result line of another freeze leaves F's run unfinished: interrupted (the pass-6 ruling), refused first
    (lambda v, r: (v, redigest(r, freeze_commit="0" * 40)), "ended void on \\['interrupted'\\]"),
    (lambda v, r: (redigest(v, controls={k: c for k, c in v["controls"].items() if k != "V8-XC3"}), r),
     "lacks the cheater arms' controls V8-XC3"),
    (lambda v, r: (v, redigest(r, conditions={k: c for k, c in r["conditions"].items() if k != "PG"})),
     "no placebo-grid condition PG at 0"),
    (lambda v, r: (v, redigest(r, conditions={**r["conditions"], "PG": {**r["conditions"]["PG"], "estimate": 0.5}})),
     "no placebo-grid condition PG at 0"),
])
def test_a_rehearsal_that_lacks_what_a_rehearsal_must_contain_does_not_count(site, bend, words):
    """Correction 40: the rehearsal record requires F in its lines, the cheater arms' controls V8-XC1..4 in its valid
    line and the placebo grid PG at 0 in its result line (digests kept consistent: only the content is wrong)."""
    ledger, _ = rehearsed(site)
    start, valid, result = scratch_rows(ledger)
    valid, result = bend(valid, result)
    ledger.write_text(json.dumps(start) + "\n" + json.dumps(valid) + "\n" + json.dumps(result) + "\n")
    refused(site, words, lambda: open_(site, rehearse=False))


EVIDENCE_PY = "src/neuroscifi/instance/evidence.py"


@pytest.mark.parametrize("bend, words", [
    (lambda p: None, "does not record its product files"),
    (lambda p: dict(p, m1=[EVIDENCE_PY]), "not part \\(a\\) derived again at the freeze joined with its M1"),
    (lambda p: dict(p, loaded=p["loaded"][1:]), "not part \\(a\\) derived again at the freeze joined with its M1"),
    (lambda p: dict(p, sha256={**p["sha256"], EVIDENCE_PY: "0" * 64}), "not part \\(a\\) derived again"),
    (lambda p: dict(p, m1=["src/neuroscifi/acceptance/mcs/final.py"]), "is not a product module"),
    (lambda p: dict(p, m1=[EVIDENCE_PY], sha256=dict(sorted({**p["sha256"], EVIDENCE_PY: hashlib.sha256(
        b"# src/neuroscifi/instance/evidence.py\n").hexdigest()}.items()))), "the rehearsal's pins are not the hashes"),
])
def test_the_rehearsals_pinned_product_files_are_checked_at_open(site, bend, words):
    """Correction 45: the rehearsal output's product files are part (a) derived again at the freeze joined with its M1
    arm's imports hashed at the freeze, and its result line pins that union (output hash and digests kept consistent:
    only the content is wrong)."""
    ledger, output = rehearsed(site)
    start, valid, result = scratch_rows(ledger)
    data = json.loads(output.read_text())
    data["product_files"] = bend(data["product_files"])
    output.write_text(json.dumps(data))
    result = redigest(result, output_sha256=hashlib.sha256(output.read_bytes()).hexdigest())
    ledger.write_text("".join(json.dumps(r) + "\n" for r in (start, valid, result)))
    refused(site, words, lambda: open_(site, rehearse=False))


@pytest.mark.parametrize("bend", [None, {"numpy": "2"}, {"numpy": 2, "platform": "p", "python": "3.12"}])
def test_a_rehearsal_output_that_does_not_record_where_it_ran_does_not_count(site, bend):
    ledger, output = rehearsed(site)
    start, valid, result = scratch_rows(ledger)
    data = json.loads(output.read_text())
    data["runtime"] = bend
    output.write_text(json.dumps(data))
    result = redigest(result, output_sha256=hashlib.sha256(output.read_bytes()).hexdigest())
    ledger.write_text("".join(json.dumps(r) + "\n" for r in (start, valid, result)))
    refused(site, "does not record where it ran", lambda: open_(site, rehearse=False))


def test_the_rehearsal_set_differs_with_the_freeze_commit():
    """What makes rehearsal_record's filter of void lines by freeze_commit redundant with its filter by set digest
    (the mutation pass's survivor L11): the rehearsal seed has the freeze commit as a field (Domain.rehearsal), so the
    set drawn at another commit has another digest."""
    prereg = hashlib.sha256(PREREG.encode()).hexdigest()
    a, b = (final.set_digest_of(Domain.rehearsal(c * 40, prereg, "M1-L1"), SMALL) for c in "ab")
    assert a != b


def test_a_rehearsal_whose_output_records_a_candidate_fault_does_not_count(site):
    ledger, output = site.scratch("M1-L1")
    fake = Fake(site)
    fake.differences_.pop("W")                                  # the candidate's fault: no paired differences
    final.rehearse("M1-L1", fake.harness(), mechanism="M1", ledger=ledger, out=output, repo=site.work,
                   clock=Clock(NOW - 3600))
    refused(site, "records a fault of the candidate", lambda: open_(site, rehearse=False))


def test_an_interrupted_write_is_reported_and_abandon_closes_the_look(site):
    """The review's MEDIUM: a torn last line is reported precisely; only `seal abandon` may write after it, and the
    readers then skip exactly that fragment."""
    line = published(site)
    with site.ledger.open("a") as fh:
        fh.write('{"event": "complete", "look": "M1-')
    for call in (lambda: seal.complete_look(line["digest"], repo=site.work), lambda: seal.read_ledger(site.ledger),
                 lambda: open_(site, rehearse=False, look="M1-L2")):
        with pytest.raises(seal.Refused, match="line 2 of .* is incomplete: a write was interrupted"):
            call()
    end = seal.abandon_look(line["digest"], note="the write was interrupted", repo=site.work, clock=Clock(NOW))
    assert end["torn"] == hashlib.sha256(b'{"event": "complete", "look": "M1-').hexdigest()
    assert seal.read_ledger(site.ledger) == [line, end]
    with site.ledger.open("a") as fh:                            # another fragment, not closed by an abandon line
        fh.write('{"x": 1\n')
    with pytest.raises(seal.Refused, match="line 4 of .* is not a JSON object"):
        seal.read_ledger(site.ledger)


@pytest.mark.parametrize("event", ["complete", "valid", "void", "result", "abandon", "open"])
def test_a_whole_line_written_without_its_newline_never_comes_back_after_abandon(site, event):
    """The review's MEDIUM: a line written whole but without its newline is a torn write; once the abandon line
    names it (`torn`), it is skipped whether or not it parses, and no reader takes it as a row (thresholds._result
    would otherwise read a forged first-look verdict)."""
    line = published(site)
    whole = redigest({"event": event, "look": "M1-L1", "opens": line["digest"], "verdict": "inconclusive"})
    fragment = json.dumps(whole)
    with site.ledger.open("a") as fh:
        fh.write(fragment)
    end = seal.abandon_look(line["digest"], note="interrupted", repo=site.work, clock=Clock(NOW))
    assert end["torn"] == hashlib.sha256(fragment.encode()).hexdigest()
    assert seal.read_ledger(site.ledger) == [line, end]
    assert thresholds._result(seal.read_ledger(site.ledger), line["digest"]) is None


def test_every_append_is_fsynced_with_its_directory(site, monkeypatch):
    """The review's MEDIUM: an appended line is on disk (the file and its directory fsynced) before the tool goes on;
    a crash cannot be simulated here, so the calls themselves are checked."""
    synced = []
    real = seal.os.fsync

    def fsync(fd):
        synced.append(seal.os.path.realpath(f"/proc/self/fd/{fd}"))
        return real(fd)
    monkeypatch.setattr(seal.os, "fsync", fsync)
    rehearsed(site)                    # the rehearsal's own appends (when not already cached) are not counted here
    synced.clear()
    open_(site)
    assert synced == [str(site.ledger.resolve()), str(site.ledger.parent.resolve())]


@pytest.mark.parametrize("raw", ['{"event": "open", "event": "abandon"}', '{"x": NaN}', '{"x": Infinity}',
                                 '{"x": 1e999}', "[1]"])
def test_a_ledger_line_that_is_not_strict_json_is_refused(site, raw):
    """The review's LOW and HIGH 1: duplicate keys, NaN and infinities are not JSON the tool writes."""
    open_(site)
    with site.ledger.open("a") as fh:
        fh.write(raw + "\n")
    with pytest.raises(seal.Refused, match="line 2 of .* is not a JSON object"):
        seal.read_ledger(site.ledger)


# ---- complete --------------------------------------------------------------------------------------------------------

def test_complete_records_the_round_both_relays_the_witness_and_the_seed(site):
    line = published(site)
    done = complete(site, line["digest"])
    assert lines(site) == [line, done]
    assert site.calls == [seal.round_url(line["round"], host) for host in seal.RELAYS]
    b = beacon(line["round"])
    assert done["event"] == "complete" and done["opens"] == line["digest"] and done["round"] == line["round"]
    assert {k: done[k] for k in b} == b and done["relays"] == list(seal.RELAYS)
    line_commit = git(site.work, "rev-parse", "HEAD")
    assert done["witness"] == {"service": "github", "repository": "lane/look", "ref": "refs/heads/main",
                               "line_commit": line_commit, "activity_id": 2, "activity_type": "push",
                               "before": site.events[0]["after"], "after": line_commit,
                               "timestamp": seal._iso(NOW + 60)}
    seed = seal.derive_seed(line["freeze_commit"], line["preregistration_sha256"], "M1-L1", b["randomness"])
    assert done["seed"] == seed.hex() and seal.seed_of(line["digest"], repo=site.work) == seed
    assert done["numpy"] == np.__version__ and done["digest"] == seal.line_digest(done)


def test_a_back_dated_line_cannot_be_completed_and_is_to_be_abandoned(site):
    """The witness is GitHub's clock: the line reached the remote after its round's randomness could be known."""
    line = published(site, clock=NOW - 3600, push_at=NOW)
    with pytest.raises(seal.Abandon, match="after .* before round .*abandon this look"):
        complete(site, line["digest"])
    assert site.calls == [] and len(lines(site)) == 1


@pytest.mark.parametrize("lead, ok", [(60, True), (59, False), (-30, False)])
def test_the_push_must_be_witnessed_a_minute_before_the_round(site, lead, ok):
    line = open_(site)
    site.commit("open", seal.LEDGER_NAME)
    site.push(seal.round_time(line["round"]) - lead)
    if ok:
        assert complete(site, line["digest"])["witness"]["timestamp"] == seal._iso(seal.round_time(line["round"]) - 60)
    else:
        refused(site, "could have been known; abandon", lambda: complete(site, line["digest"]))


def test_complete_refuses_without_a_witness_and_says_to_abandon(site):
    line = open_(site)
    due = seal.round_time(line["round"])
    # Correction 42: a remote that does not show the line's commit is retried until 15 minutes after the round
    for at in (due + 5, due + seal.NO_PUSH_FINAL_AFTER - 1):
        with pytest.raises(seal.Refused, match=f"no commit on the remote's main holds this exact open line yet: it is "
                                               f"final from .*{RETRY}") as caught:
            complete(site, line["digest"], at=at)
        assert not isinstance(caught.value, seal.Abandon)
    with pytest.raises(seal.Abandon, match="no commit on the remote's main holds this exact open line: the push "
                                           "record is missing; abandon"):
        complete(site, line["digest"], at=due + seal.NO_PUSH_FINAL_AFTER)
    site.commit("open", seal.LEDGER_NAME)
    refused(site, "no commit on the remote's main holds", lambda: complete(site, line["digest"]))   # committed only
    site.push(NOW + 60)
    site.events.pop()                                        # pushed, but the service has no record of it
    # Correction 40: read before round + 15 minutes, "no record" may be the record lagging: a retryable refusal
    due = seal.round_time(line["round"])
    assert seal.NO_PUSH_FINAL_AFTER == 900
    for at in (due + 5, due + seal.NO_PUSH_FINAL_AFTER - 1):
        with pytest.raises(seal.Refused, match=f"no record of a push .* yet: the record can lag.*{RETRY}") as caught:
            complete(site, line["digest"], at=at)
        assert not isinstance(caught.value, seal.Abandon)
    # from round + 15 minutes on it is final: abandon
    with pytest.raises(seal.Abandon, match="GitHub has no record of a push.*abandon it"):
        complete(site, line["digest"], at=due + seal.NO_PUSH_FINAL_AFTER)
    site.events.append({"id": 9, "activity_type": "push", "ref": "refs/heads/elsewhere", "before": "0" * 40,
                        "after": git(site.work, "rev-parse", "HEAD"), "timestamp": seal._iso(NOW + 60)})
    refused(site, "GitHub has no record of a push", lambda: complete(site, line["digest"]))
    assert site.calls == []


def test_a_late_push_record_is_final_whenever_it_is_read(site):
    """Correction 40: a record of the push after round - 60 s is final at once, even read before round + 15 min."""
    line = open_(site)
    site.commit("open", seal.LEDGER_NAME)
    site.push(seal.round_time(line["round"]) - 30)
    with pytest.raises(seal.Abandon, match="could have been known; abandon"):
        complete(site, line["digest"], at=seal.round_time(line["round"]) + 5)


def test_complete_refuses_a_line_that_is_no_longer_on_the_remote(site):
    first = git(site.work, "rev-parse", "HEAD")
    line = published(site)
    git(site.work, "push", "-q", "--force", str(site.bare), f"{first}:refs/heads/main")
    refused(site, "no commit on the remote's main holds", lambda: complete(site, line["digest"]))


def test_complete_refuses_a_remote_that_is_not_github(site):
    line = published(site)
    with pytest.raises(seal.Refused, match="not on GitHub"):
        seal.push_witness(site.work, {**line, "remote_url": "https://gitlab.com/lane/sealed.git"})


RETRY = "Nothing was written and this cannot change the seed: complete may be run again until"


def test_a_refusal_that_cannot_change_the_seed_may_be_retried_until_the_7_day_limit(site, monkeypatch):
    """Correction 21: the relay or the host not answering, the environment not yet the line's, the round not yet
    published: complete says it may be run again, and until when; the line is not to be abandoned for it."""
    line = published(site)
    until = seal._iso(seal.round_time(line["round"]) + final.ABANDON_AFTER)
    refused(site, f"complete after the round's time. {RETRY} {until} UTC",
            lambda: complete(site, line["digest"], at=seal.round_time(line["round"]) - 1))
    with monkeypatch.context() as m:
        m.setattr(seal.np, "__version__", "1.26.4")
        refused(site, f"numpy is 1.26.4 here.*{RETRY}", lambda: complete(site, line["digest"]))
    with monkeypatch.context() as m:
        m.setattr(seal, "_fetch", lambda url, timeout: (_ for _ in ()).throw(urllib.error.URLError("unreachable")))
        refused(site, f"could not be fetched.*{RETRY}", lambda: complete(site, line["digest"], wait=10))
    with monkeypatch.context() as m:
        m.setattr(seal, "_activity", lambda repository, ref: (_ for _ in ()).throw(
            seal.Refused("GitHub's activity record could not be read (HTTP 502)")))
        refused(site, f"could not be read.*{RETRY}", lambda: complete(site, line["digest"]))
    assert complete(site, line["digest"])["event"] == "complete"        # the retry succeeds, with the same seed


def test_complete_refuses_a_tree_or_generator_that_is_not_the_freeze(site):
    line = published(site)
    extra = site.work / seal.GENERATOR_NAME / "extra.local.py"         # ignored by git, so the tree looks clean
    extra.write_text("BIAS = 1\n")
    refused(site, "the generator on disk is not the open line's", lambda: complete(site, line["digest"]))
    extra.unlink()
    (site.work / seal.GENERATOR_NAME / "draws.py").write_text("def draw(seed):\n    return 0\n")
    refused(site, "uncommitted changes", lambda: complete(site, line["digest"]))
    site.commit("tune the generator")
    refused(site, "differs from the freeze commit", lambda: complete(site, line["digest"]))
    assert site.calls == []


def test_complete_refuses_relays_that_disagree_and_says_to_abandon(site):
    line = published(site)
    site.answers["drand.cloudflare.com"] = lambda r: beacon(r, b"a relay answered by the agent")
    with pytest.raises(seal.Abandon, match="do not give the same round.*abandon this look"):
        complete(site, line["digest"])
    assert len(lines(site)) == 1


def test_complete_refuses_after_the_7_day_limit(site):
    line = published(site)
    refused(site, "more than 7 days after round .*abandon this look",
            lambda: complete(site, line["digest"], at=seal.round_time(line["round"]) + final.ABANDON_AFTER + 1))
    assert site.calls == []


@pytest.mark.parametrize("change, words", [
    ({"margin_seconds": 600, "round": seal.earliest_round(math.floor(NOW), 600)}, "not the fixed 3600 s"),
    ({"round": seal.earliest_round(math.floor(NOW), 3600) + 5}, "not the first round at or after"),
])
def test_complete_refuses_a_line_whose_margin_or_round_is_not_the_rule(site, change, words):
    """A line written by hand or by an altered tool, with a consistent digest, witnessed in time."""
    line = open_(site)
    bent = {**{k: v for k, v in line.items() if k != "digest"}, **change}
    bent["digest"] = seal.line_digest(bent)
    site.ledger.write_text(json.dumps(bent) + "\n")
    site.commit("open", seal.LEDGER_NAME)
    site.push(NOW + 60)
    refused(site, words, lambda: complete(site, bent["digest"], at=seal.round_time(bent["round"]) + 5))


def test_complete_refuses_a_missing_altered_completed_or_abandoned_line(site):
    line = published(site)
    refused(site, "missing or was altered", lambda: complete(site, "0" * 64))
    refused(site, "64 lowercase hex", lambda: complete(site, "M1-L1"))
    text = site.ledger.read_text()
    site.ledger.write_text(text.replace("first sealed look", "a later look"))
    refused(site, "altered after it was written", lambda: complete(site, line["digest"]))
    site.ledger.write_text(text)
    complete(site, line["digest"])
    refused(site, "already completed", lambda: complete(site, line["digest"]))
    assert len(site.calls) == 2


# ---- abandon ---------------------------------------------------------------------------------------------------------

def test_an_abandoned_line_stays_a_look_and_cannot_be_completed(site):
    line = published(site)
    end = seal.abandon_look(line["digest"], note="the controls failed", repo=site.work, clock=Clock(NOW + 100))
    assert end == {"event": "abandon", "look": "M1-L1", "opens": line["digest"], "note": "the controls failed",
                   "at": seal._iso(NOW + 100), "digest": end["digest"]} and end["digest"] == seal.line_digest(end)
    refused(site, "was abandoned", lambda: complete(site, line["digest"]))
    refused(site, "was abandoned", lambda: seal.abandon_look(line["digest"], note="again", repo=site.work))
    refused(site, "note", lambda: seal.abandon_look("0" * 64, note=" ", repo=site.work))
    refused(site, "missing or was altered", lambda: seal.abandon_look("0" * 64, note="x", repo=site.work))
    assert stats.next_look_alpha(lines(site), "M1") == stats.RELOOK


def test_a_completed_look_without_a_result_may_be_abandoned_with_its_outputs_hash(site, tmp_path):
    """Corrections 14 and 28: past the 7-day limit before the result line, the output is published with the abandon
    line, which records its SHA-256."""
    line = published(site)
    complete(site, line["digest"])
    output = tmp_path / "late.json"
    refused(site, "is not a file", lambda: seal.abandon_look(line["digest"], note="late", output=output,
                                                             repo=site.work))
    output.write_bytes(b'{"verdict": "inconclusive"}')
    end = seal.abandon_look(line["digest"], note="past the limit", output=output, repo=site.work, clock=Clock(NOW))
    assert end["output_sha256"] == hashlib.sha256(b'{"verdict": "inconclusive"}').hexdigest()
    assert end["digest"] == seal.line_digest(end) and lines(site)[-1] == end


def test_a_look_with_a_result_line_is_not_abandoned(site):
    line = published(site)
    complete(site, line["digest"])
    final_run(site, line, Fake(site))
    refused(site, "already completed with a result line", lambda: seal.abandon_look(line["digest"], note="x",
                                                                                     repo=site.work))


def test_seed_of_refuses_an_altered_completion(site):
    line = published(site)
    complete(site, line["digest"])
    text = site.ledger.read_text().splitlines()
    done = json.loads(text[1])
    done["randomness"] = "1" * 64
    done["digest"] = seal.line_digest(done)              # even a consistent rewrite: the seed no longer matches
    site.ledger.write_text(text[0] + "\n" + json.dumps(done) + "\n")
    with pytest.raises(seal.Refused, match="recorded seed"):
        seal.seed_of(line["digest"], repo=site.work)


# ---- verify ----------------------------------------------------------------------------------------------------------

def verified(s, line):
    """Complete the look, commit and push it."""
    complete(s, line["digest"])
    s.commit("complete", seal.LEDGER_NAME)
    s.push(seal.round_time(line["round"]) + 100)


def report(s, line):
    clock = Clock(seal.round_time(line["round"]) + 86400)
    [item] = seal.verify(repo=s.work, sleep=clock.sleep, clock=clock)
    return item


def test_verify_says_holds_or_exactly_what_does_not(site):
    line = published(site)
    verified(site, line)
    assert report(site, line) == {"look": "M1-L1", "opens": line["digest"], "status": "holds", "problems": []}
    site.answers["drand.cloudflare.com"] = site.answers["api.drand.sh"] = lambda r: beacon(r, b"other")
    site.events.pop(1)                     # GitHub's record of the open line's push is gone; only the later one
    item = report(site, line)
    assert item["status"] == "does not hold"
    assert any(p.startswith("witness: GitHub records the open line reaching main") for p in item["problems"])
    assert "the relays' randomness is not the one recorded" in item["problems"]


def test_verify_finds_a_completion_written_by_an_altered_tool(site):
    """A line appended without the refusals (no witness, a beacon the agent made up, a seed and digest that are
    consistent with it) is caught by verify, which asks the relays and GitHub itself."""
    line = open_(site)
    forged = beacon(line["round"], b"chosen")
    seed = seal.derive_seed(line["freeze_commit"], line["preregistration_sha256"], "M1-L1", forged["randomness"])
    done = {"event": "complete", "look": "M1-L1", "opens": line["digest"], **forged, "chain_hash": seal.CHAIN_HASH,
            "relays": list(seal.RELAYS), "witness": {}, "seed": seed.hex(), "numpy": np.__version__,
            "at": seal._iso(NOW + 7200)}
    done["digest"] = seal.line_digest(done)
    with site.ledger.open("a") as fh:
        fh.write(json.dumps(done) + "\n")
    site.commit("open and complete at once", seal.LEDGER_NAME)
    site.push(seal.round_time(line["round"]) + 600)
    item = report(site, line)
    assert item["status"] == "does not hold"
    assert any("could have been known" in p for p in item["problems"])
    assert "the relays' randomness is not the one recorded" in item["problems"]


def test_verify_reports_abandoned_and_open_lines_as_looks(site):
    first = open_(site)
    seal.abandon_look(first["digest"], note="rehearsal failed", repo=site.work)
    rows = lines(site)
    second = dict(first, look="M1-L2", note="by hand")         # only an altered tool writes a second open line
    second["digest"] = seal.line_digest(second)
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in rows + [second]))
    report_ = seal.verify(repo=site.work)
    assert [(i["look"], i["status"], i["problems"]) for i in report_] == [
        ("M1-L1", "abandoned (counts as a look)", []),
        ("M1-L2", "open, not completed (counts as a look)", ["a second look whose first look has no result line"])]
    assert report_[1]["opens"] == second["digest"]
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in (rows[0], second, rows[1])))
    assert seal.verify(repo=site.work)[1]["problems"][0] == "opened while look 'M1-L1' was still open"


def set_line(s, line, event="valid", sizes=None, **change):
    """A valid (or void) line as final.py writes it, with the set drawn from the look's seed."""
    sizes = sizes or draws.look_sizes(40, 40)
    entry = {"event": event, "look": line["look"], "opens": line["digest"], "n": sizes,
             "instances": final.instances_of(sizes), "reruns": [],
             "set_digest": final.set_digest_of(Domain.sealed(line["digest"], repo=s.work), sizes), **change}
    entry["digest"] = seal.line_digest(entry)
    with s.ledger.open("a") as fh:
        fh.write(json.dumps(entry) + "\n")
    return entry


def test_verify_draws_the_set_again_and_compares_its_digest_with_the_valid_line(site):
    line = published(site)
    verified(site, line)
    valid = set_line(site, line)
    assert len(valid["instances"]) == sum(SMALL.values())
    assert report(site, line)["status"] == "holds"
    rows = lines(site)
    bent = {**{k: v for k, v in valid.items() if k != "digest"}, "set_digest": "ab" * 32}
    bent["digest"] = seal.line_digest(bent)              # a consistent rewrite: only drawing the set again finds it
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in rows[:-1] + [bent]))
    assert report(site, line)["problems"] == ["the set drawn again from the seed does not have the digest the line "
                                              "recorded"]


@pytest.mark.parametrize("change, words", [
    ({"note": "edited"}, "the valid line was altered after it was written"),
    ({"instances": ["B-mixed/1"]}, "instance list is not the one its sizes give"),
    ({"n": {**SMALL, "B-correct": 3}}, "not a look's sizes"),
])
def test_verify_says_exactly_what_does_not_hold_about_the_drawn_set(site, change, words):
    line = published(site)
    verified(site, line)
    valid = set_line(site, line)
    rows = lines(site)
    bent = {**valid, **change}
    if "note" not in change:
        bent["digest"] = seal.line_digest(bent)
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in rows[:-1] + [bent]))
    item = report(site, line)
    assert item["status"] == "does not hold" and len(item["problems"]) == 1 and words in item["problems"][0]


def test_verify_draws_a_void_looks_set_too_and_refuses_two_set_lines(site):
    line = published(site)
    verified(site, line)
    set_line(site, line, event="void")
    assert report(site, line)["status"] == "holds"
    set_line(site, line)
    assert report(site, line)["problems"] == ["the look has more than one valid or void line"]


def test_verify_does_not_draw_with_another_numpy_or_a_generator_that_is_not_the_freezes(site, monkeypatch):
    line = published(site)
    verified(site, line)
    set_line(site, line)
    monkeypatch.setattr(seal.np, "__version__", "1.26.4")
    # the tool's own numpy (the draw's) only: the arms' numpy is read in a child (Correction 47), which this does not
    # change; another arms' numpy is reported as in test_verify_reports_and_does_not_refuse_on_another_platform
    assert report(site, line)["problems"] == [
        f"numpy is 1.26.4 here and {line['numpy']!r} in the open line: the set is re-drawn with the line's"]
    monkeypatch.setattr(seal.np, "__version__", line["numpy"])
    monkeypatch.setattr(final, "SOURCE", site.tmp / "elsewhere")
    [problem] = report(site, line)["problems"]
    assert problem.startswith("the generator running here is not the freeze's")


def test_verify_checks_the_result_line_the_output_file_and_the_rehearsal_record(site):
    """Correction 17 and 21: every result line's digest; the committed output file by its SHA-256; the committed
    rehearsal ledger and output against the open line's `rehearsal`."""
    line = published(site)
    verified(site, line)
    final_run(site, line, Fake(site))
    evidence = site.work / seal.EVIDENCE_ROOT
    item = report(site, line)
    assert item["status"] == "does not hold" and item["problems"] == [
        f"no committed file under {seal.EVIDENCE_ROOT} has the output's SHA-256 "
        f"{lines(site)[-1]['output_sha256'][:12]}...",
        f"no committed file under {seal.EVIDENCE_ROOT} has the rehearsal output's SHA-256",
        f"no committed file under {seal.EVIDENCE_ROOT} holds the rehearsal's result line"]
    ledger, output = site.scratch("M1-L1")
    for source, name in ((site.out, "mcs_M1-L1_output.json"), (ledger, "mcs_M1-L1_rehearsal.jsonl"),
                         (output, "mcs_M1-L1_rehearsal_output.json")):
        shutil.copyfile(source, evidence / name)
    site.commit("the look's result, output and rehearsal")
    assert report(site, line) == {"look": "M1-L1", "opens": line["digest"], "status": "holds", "problems": []}
    # a rehearsal ledger whose valid line is not the pinned one
    rows = [json.loads(x) for x in (evidence / "mcs_M1-L1_rehearsal.jsonl").read_text().splitlines()]
    rows[1] = dict(rows[1], arm_digests={})                     # rows[0] is the start line (Correction 43)
    rows[1]["digest"] = seal.line_digest(rows[1])
    (evidence / "mcs_M1-L1_rehearsal.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    site.commit("a rehearsal ledger rewritten")
    assert report(site, line)["problems"] == [
        "the rehearsal's valid line in docs/quality/evidence/mcs_M1-L1_rehearsal.jsonl is not the one the open line "
        "pinned"]
    # an altered result line of the look
    look_rows = lines(site)
    look_rows[-1]["verdict"] = "supported, really"
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in look_rows))
    assert any(p.startswith("the result line") and p.endswith("was altered after it was written")
               for p in report(site, line)["problems"])


def test_verify_checks_the_pinned_list_of_a_completed_look_before_its_result(site, monkeypatch):
    """Correction 46 (the reviewer's LOW): every completed open line's pinned list, not only once there is a result
    line: part (a) derived again, and the list's other files hashed at the freeze while the rehearsal output is not
    yet committed."""
    line = published(site)
    verified(site, line)
    assert report(site, line)["status"] == "holds"
    real = pinned.loaded
    monkeypatch.setattr(pinned, "loaded", lambda repo, commit: {**real(repo, commit),
                                                                "src/neuroscifi/instance/evidence.py": "0" * 64})
    assert report(site, line)["problems"] == [
        "the open line's pinned product files are not part (a) derived again at the freeze joined with the M1 imports "
        "the committed rehearsal output records (Correction 45)"]


def test_verify_reports_and_does_not_refuse_on_another_platform(site, monkeypatch):
    """Correction 46: elsewhere, verify says to run it on the recorded platform; the rest of the report is still made."""
    line = published(site)
    verified(site, line)
    monkeypatch.setattr(pinned, "machine", lambda: "linux;x86_64;glibc 2.39;numpy simd SSE,SSE2;dispatch AVX2")
    item = report(site, line)
    assert item["status"] == "does not hold" and item["problems"][0].startswith(
        "verify runs here on another platform than the open line recorded: run verify on the recorded platform")
    rows = lines(site)                                        # an open line whose fields are not its rehearsal's
    rows[0] = dict(rows[0], numpy="0.0.1")
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert "the open line's platform, Python and numpy are not where its rehearsal ran (Correction 46)" in report(
        site, line)["problems"]


def test_verify_derives_the_pinned_product_files_again(site, monkeypatch):
    """Correction 45: verify derives part (a) again at the freeze, takes part (b) from the committed rehearsal output,
    and compares the union with the open line's pinned list (and the result line's pins with it)."""
    line = published(site)
    verified(site, line)
    final_run(site, line, Fake(site))
    ledger, output = site.scratch("M1-L1")
    evidence = site.work / seal.EVIDENCE_ROOT
    for source, name in ((site.out, "mcs_M1-L1_output.json"), (ledger, "mcs_M1-L1_rehearsal.jsonl"),
                         (output, "mcs_M1-L1_rehearsal_output.json")):
        shutil.copyfile(source, evidence / name)
    site.commit("the look's result, output and rehearsal")
    assert report(site, line)["status"] == "holds"
    real = pinned.loaded
    monkeypatch.setattr(pinned, "loaded", lambda repo, commit: {**real(repo, commit),
                                                                "src/neuroscifi/instance/evidence.py": "0" * 64})
    assert report(site, line)["problems"] == [
        "the open line's pinned product files are not part (a) derived again at the freeze joined with the M1 imports "
        "the committed rehearsal output records (Correction 45)"]
    monkeypatch.setattr(pinned, "loaded", real)
    look_rows = lines(site)                                   # a result line pinning another list
    look_rows[-1]["pins"] = dict(look_rows[-1]["pins"], product_sha256={})
    look_rows[-1]["digest"] = seal.line_digest(look_rows[-1])
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in look_rows))
    assert "the result line's pins are not the hashes at the freeze" in report(site, line)["problems"]


@pytest.mark.parametrize("name, key", [(confirmation.NAME, "confirmation_sha256"),
                                       (thresholds.NAME, "thresholds_sha256")])
def test_verify_compares_the_confirmation_and_thresholds_files_with_the_open_lines_hashes(site, name, key):
    line = published(site)
    verified(site, line)
    assert report(site, line)["problems"] == []
    rows = lines(site)
    bent = dict(rows[0], **{key: "0" * 64})                   # a line written by an altered tool, digest consistent
    bent["digest"] = seal.line_digest(bent)
    site.ledger.write_text(json.dumps(bent) + "\n")
    [item] = seal.verify(repo=site.work)
    assert item["problems"] == [f"{name} at the freeze is not the one the open line pinned"]


def looked(s, verdict="supported"):
    """A whole look: opened, completed, run, and its output and rehearsal committed with its lines."""
    line = published(s)
    verified(s, line)
    final_run(s, line, Fake(s, verdict))
    evidence = s.work / seal.EVIDENCE_ROOT
    ledger, output = s.scratch("M1-L1")
    for source, name in ((s.out, "mcs_M1-L1_output.json"), (ledger, "mcs_M1-L1_rehearsal.jsonl"),
                         (output, "mcs_M1-L1_rehearsal_output.json")):
        shutil.copyfile(source, evidence / name)
    s.commit("the look's result, output and rehearsal")
    assert report(s, line) == {"look": "M1-L1", "opens": line["digest"], "status": "holds", "problems": []}
    return line


@pytest.mark.parametrize("bend, words", [
    (lambda out: out["figures"]["differences"]["C1"].update({"B-mixed/0": 0.5}), "G-C1 is not what its figures give"),
    (lambda out: out["figures"]["applied_revisions"].update({"B-burst/0": 0}), "ID is not what its figures give"),
    (lambda out: out["spreads"].update(W=0.5), "spreads are not what its figures give"),
    (lambda out: out.pop("figures"), "does not store the per-instance figures"),
])
def test_verify_computes_the_gains_id_and_spreads_again_from_the_committed_figures(site, bend, words):
    """The review's LOW: the output stores the per-instance differences, applied revisions and identity digests, and
    verify computes every gain, `unchanged`, ID and spread again from them (with the look's seed and level)."""
    line = looked(site)
    evidence = site.work / seal.EVIDENCE_ROOT / "mcs_M1-L1_output.json"
    out = json.loads(evidence.read_text())
    bend(out)
    if "ID" in words:                                   # B-burst/0's digests differ: no revision there now counts
        out["figures"]["identity"]["M1"]["B-burst/0"] = "e" * 64
    evidence.write_text(json.dumps(out))
    site.commit("a forged output")
    rows = lines(site)
    rows[-1] = redigest(rows[-1], output_sha256=hashlib.sha256(evidence.read_bytes()).hexdigest())
    rewrite(site, rows)
    assert any(words in p for p in report(site, line)["problems"]), report(site, line)["problems"]


def repaired_second_look(site, replay_out):
    """Open the repaired M1-L2 (with this replay output), complete it, run it, commit its files; returns
    (open line, a function giving verify's item for M1-L2)."""
    import test_mcs_final as T
    line = T.open_second(site, replay_out)()
    site.commit("open M1-L2", seal.LEDGER_NAME)
    site.push(NOW + 7260)
    clock = Clock(seal.round_time(line["round"]) + 5)
    seal.complete_look(line["digest"], repo=site.work, sleep=clock.sleep, clock=clock)
    final_run(site, line, Fake(site), out=site.tmp / "M1-L2.json")
    evidence = site.work / seal.EVIDENCE_ROOT
    ledger, output = site.scratch("M1-L2")
    for source, name in ((site.tmp / "M1-L2.json", "mcs_look_M1-L2_output.json"),
                         (ledger, "mcs_look_M1-L2_rehearsal.jsonl"), (output, "mcs_look_M1-L2_rehearsal_output.json"),
                         (replay_out, "mcs_look_M1-L2_replay_output.json")):
        shutil.copyfile(source, evidence / name)
    site.commit("the second look's result and files")
    clock = Clock(seal.round_time(line["round"]) + 86400)
    return line, lambda: next(i for i in seal.verify(repo=site.work, sleep=clock.sleep, clock=clock)
                              if i["look"] == "M1-L2")


def test_verify_compares_the_committed_replay_with_the_first_rehearsal_again(site, monkeypatch):
    """The review's MEDIUM (pass 6): an altered tool accepted at open a replay that moved SP without naming it; verify
    makes the comparison again on the committed replay ledger and output and finds it."""
    import test_mcs_final as T
    T.second_freeze(site, monkeypatch, "void", (T.STATS,), (T.STATS,))
    fake = Fake(site)
    fake.conditions_ = {**fake.conditions_, "SP": T.c("non_inferiority", 0.0005, -0.0005, 0.0015, 0.002)}
    replay_out = T.replayed(site, fake)
    real = final.replay_compare
    monkeypatch.setattr(final, "replay_compare", lambda *a, **k: None)                 # the altered tool
    line, item = repaired_second_look(site, replay_out)
    monkeypatch.setattr(final, "replay_compare", real)
    assert any(p.startswith("the committed replay does not reproduce the first rehearsal as Correction 43 allows: "
                            "the replay does not reproduce the first rehearsal in conditions.SP.estimate")
               for p in item()["problems"]), item()


def test_open_refuses_a_valid_line_written_into_the_scratch_ledger(site):
    """Pass 6: at open too, the rehearsal's valid line is the one its output records under `set` (a self-consistent
    valid line with the run's set and arm digests and the cheater controls, but other controls, does not count)."""
    ledger, _ = rehearsed(site)
    rows = scratch_rows(ledger)
    rows.insert(2, redigest(rows[1], controls={**rows[1]["controls"], "V99": rows[1]["controls"]["V4-C1"]}))
    ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    refused(site, "the rehearsal's valid line is not the one its output records under `set`",
            lambda: open_(site, rehearse=False))


def test_verify_checks_the_committed_replays_pins_and_n(site, monkeypatch):
    """Pass 6: an altered tool pinned a replay result line with another n (digest computed again); verify checks the
    committed replay's pins and n as seal open does."""
    import test_mcs_final as T
    T.second_freeze(site, monkeypatch, "void", (T.STATS,), (T.STATS,))
    replay_out = T.replayed(site)
    ledger, _ = site.scratch("M1-L2")
    rows = scratch_rows(ledger)
    at = max(i for i, r in enumerate(rows) if r.get("replay") and r["event"] == "result")
    rows[at] = redigest(rows[at], n={**rows[at]["n"], "B-mixed": 50})
    ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))
    monkeypatch.setattr(final, "_replayed", lambda *a, **k: rows[at]["digest"])          # the altered tool
    _, item = repaired_second_look(site, replay_out)
    assert "the committed replay did not run at this freeze with the first look's n" in item()["problems"]


def test_verify_finds_a_valid_line_written_into_a_committed_rehearsal(site):
    """The review's MEDIUM (pass 6), in verify: the committed rehearsal's valid line is the one its pinned output
    records under `set`."""
    line = looked(site)
    committed = site.work / seal.EVIDENCE_ROOT / "mcs_M1-L1_rehearsal.jsonl"
    rows = scratch_rows(committed)
    at = max(i for i, r in enumerate(rows) if r["event"] == "result")
    rows.insert(at, redigest(rows[at - 1], controls={**rows[at - 1]["controls"], "V99": rows[at - 1]["controls"]["V4-C1"]}))
    committed.write_text("".join(json.dumps(r) + "\n" for r in rows))
    site.commit("a valid line written into the rehearsal ledger")
    assert report(site, line)["problems"] == [
        "the rehearsal's valid line in docs/quality/evidence/mcs_M1-L1_rehearsal.jsonl is not the one its pinned "
        "output records"]


def test_verify_reports_a_path_that_is_not_utf_8_instead_of_stopping(site, monkeypatch):
    """The review's LOW (pass 6): a replication whose freeze holds a file name that is not UTF-8, opened by an altered
    tool; verify reports it and goes on."""
    import os
    import test_mcs_final as T
    T.finished(site, "supported")
    fd = os.open(os.fsencode(str(site.work / "docs")) + b"/caf\xe9.md", os.O_WRONLY | os.O_CREAT, 0o644)
    os.write(fd, b"a document\n")
    os.close(fd)
    site.commit("a file name that is not UTF-8")
    site.push(NOW + 3600)
    real = final._moved
    monkeypatch.setattr(final, "_moved", lambda repo, a, b: [])                         # the altered tool
    T.opened(site, "M1-L1-R1", NOW + 7200)
    monkeypatch.setattr(final, "_moved", real)
    report_ = seal.verify(repo=site.work)
    item = next(i for i in report_ if i["look"] == "M1-L1-R1")
    assert any("not valid UTF-8" in p for p in item["problems"]) and len(report_) == 2


def test_verify_checks_a_repaired_second_looks_review_and_replay(site, monkeypatch):
    """PREREGISTRATION 11, Correction 42: the open line's `repair` against the review file at the freeze, the
    difference computed again and the committed replay ledger."""
    import test_mcs_final as T
    T.second_freeze(site, monkeypatch, "void", (T.STATS,), (T.STATS,))
    replay_out = T.replayed(site)
    line = T.open_second(site, replay_out)()
    site.commit("open M1-L2", seal.LEDGER_NAME)
    site.push(NOW + 7260)
    clock = Clock(seal.round_time(line["round"]) + 5)
    seal.complete_look(line["digest"], repo=site.work, sleep=clock.sleep, clock=clock)
    final_run(site, line, Fake(site), out=site.tmp / "M1-L2.json")
    evidence = site.work / seal.EVIDENCE_ROOT
    ledger, output = site.scratch("M1-L2")
    for source, name in ((site.tmp / "M1-L2.json", "mcs_look_M1-L2_output.json"),
                         (ledger, "mcs_look_M1-L2_rehearsal.jsonl"), (output, "mcs_look_M1-L2_rehearsal_output.json"),
                         (replay_out, "mcs_look_M1-L2_replay_output.json")):
        shutil.copyfile(source, evidence / name)
    site.commit("the second look's result and files")
    clock = Clock(seal.round_time(line["round"]) + 86400)

    def item():
        return next(i for i in seal.verify(repo=site.work, sleep=clock.sleep, clock=clock) if i["look"] == "M1-L2")
    assert item() == {"look": "M1-L2", "opens": line["digest"], "status": "holds", "problems": []}
    good = site.ledger.read_text()
    for key, words in (("review_sha256", "the open line's repair is not what the freeze gives (review_sha256)"),
                       ("diff_sha256", "the open line's repair is not what the freeze gives (diff_sha256)"),
                       ("replay", "holds the replay's result line")):
        rows = [json.loads(x) for x in good.splitlines()]          # a consistent rewrite of the open line
        at = next(i for i, r in enumerate(rows) if r.get("digest") == line["digest"])
        rows[at] = redigest(rows[at], repair={**rows[at]["repair"], key: "0" * 64})
        rows = [redigest(r, opens=rows[at]["digest"]) if r.get("opens") == line["digest"] else r for r in rows]
        rewrite(site, rows)
        assert any(words in p for p in next(
            i for i in seal.verify(repo=site.work, sleep=clock.sleep, clock=clock) if i["look"] == "M1-L2")[
                "problems"]), key
    site.ledger.write_text(good)
    (evidence / "mcs_look_M1-L2_rehearsal.jsonl").unlink()
    site.commit("the scratch ledger removed")
    assert f"no committed file under {seal.EVIDENCE_ROOT} holds the replay's result line" in item()["problems"]


def test_verify_runs_the_second_look_check_whatever_the_open_lines_repair_says(site, monkeypatch):
    """The review's MEDIUM: an altered tool opened M1-L2 with repair {} while stats.py differs, unnamed; verify runs
    the freeze check of seal open for every second look and finds it."""
    import test_mcs_final as T
    T.second_freeze(site, monkeypatch, "void", (T.STATS,))
    real = final.second_look_repair
    monkeypatch.setattr(final, "second_look_repair", lambda *a, **k: ({}, ()))       # the altered tool
    T.rehearsed(site, "M1-L2")
    line = T.open_second(site)()
    monkeypatch.setattr(final, "second_look_repair", real)
    assert line["repair"] == {}
    item = next(i for i in seal.verify(repo=site.work) if i["look"] == "M1-L2")
    assert any("the second look's freeze is not one seal open allows: the second look's freeze differs from "
               "M1-L1's in (src/neuroscifi/acceptance/mcs/stats.py)" in p for p in item["problems"]), item


def test_verify_compares_a_replications_freeze_with_its_looks(site, monkeypatch):
    """An altered tool opened a replication whose freeze moved stats.py into docs/; verify finds it."""
    import test_mcs_final as T
    T.finished(site, "supported")
    monkeypatch.setattr(final, "running_differs", lambda prefix, recorded: [])
    git(site.work, "mv", T.STATS, "docs/stats.py")
    site.commit("stats.py moved into docs/")
    site.push(NOW + 3600)
    real = final._moved
    monkeypatch.setattr(final, "_moved", lambda repo, a, b: [])                     # the altered tool
    T.opened(site, "M1-L1-R1", NOW + 7200)
    monkeypatch.setattr(final, "_moved", real)
    item = next(i for i in seal.verify(repo=site.work) if i["look"] == "M1-L1-R1")
    assert "the replication's freeze differs from its look's outside docs/ (src/neuroscifi/acceptance/mcs/stats.py)" \
        in item["problems"]


def test_the_command_line_opens_a_repaired_second_look_with_its_replay_output(site, monkeypatch, capsys):
    """The review's LOW: `seal open --replay-output`."""
    import test_mcs_final as T
    T.second_freeze(site, monkeypatch, "void", (T.STATS,), (T.STATS,))
    replay = T.replayed(site)
    ledger, output = site.scratch("M1-L2")
    clock = Clock(NOW + 7200)
    monkeypatch.setattr(seal, "time", SimpleNamespace(time=clock, sleep=clock.sleep))
    args = ["open", "--look", "M1-L2", "--mechanism", "M1", "--note", "the repaired second look",
            "--rehearsal-ledger", str(ledger), "--rehearsal-output", str(output), "--repo", str(site.work)]
    assert seal.main(args) == 2 and "the replay's output file does not hash" in capsys.readouterr().err
    assert seal.main(args + ["--replay-output", str(replay)]) == 0
    assert set(lines(site)[-1]["repair"]) == {"paths", "diff_sha256", "review_sha256", "replay"}


def test_verify_finds_a_forged_verdict_with_a_consistent_output(site):
    """The review's HIGH 4: the verdict, the output's word and every hash rewritten consistently; only running the
    rule again on the committed output finds it."""
    line = looked(site, "inconclusive")
    evidence = site.work / seal.EVIDENCE_ROOT / "mcs_M1-L1_output.json"
    out = json.loads(evidence.read_text())
    out["word"] = out["verdict"]["verdict"] = "supported"
    evidence.write_text(json.dumps(out))
    site.commit("a forged output")
    rows = lines(site)
    rows[-1] = redigest(rows[-1], verdict="supported", output_sha256=hashlib.sha256(evidence.read_bytes()).hexdigest())
    rewrite(site, rows)
    [problem] = report(site, line)["problems"]
    assert problem.startswith("the rule, run again on the committed output, gives 'inconclusive'")


def test_verify_finds_an_output_hash_that_names_another_committed_file(site):
    line = looked(site)
    rows = lines(site)
    rows[-1] = redigest(rows[-1], output_sha256=line["rehearsal"]["output_sha256"])   # the rehearsal's output
    rewrite(site, rows)
    problems = report(site, line)["problems"]
    assert "the committed output's opens is not the ledger's" in problems
    assert "the committed output's set is not the ledger's" in problems


def test_verify_finds_pins_that_are_not_the_freezes(site):
    line = looked(site)
    rows = lines(site)
    rows[-1] = redigest(rows[-1], pins={**rows[-1]["pins"], "rule_sha256": "0" * 64})
    rewrite(site, rows)
    assert report(site, line)["problems"] == ["the result line's pins are not the hashes at the freeze"]


@pytest.mark.parametrize("edit, words", [
    (lambda r: [r[0], r[1], r[3]], "the result line does not follow exactly one valid or void line of its look"),
    (lambda r: [r[0], r[1], r[3], r[2]], "the result line does not follow exactly one valid or void line of its look"),
    (lambda r: [r[0], r[2], r[3]], "a result line for a look that was not completed"),
    (lambda r: [r[0], r[1], r[2], r[2], r[3]], "a line of this look appears more than once in the ledger"),
    (lambda r: [r[0], r[1], redigest(r[1], at="2026-12-01T00:00:00Z"), r[2], r[3]],
     "does not have exactly one open line and after it exactly one completing line"),
    (lambda r: [r[0], r[1], redigest(r[1], at="2026-12-01T00:00:00Z")],          # and no set line to draw again
     "does not have exactly one open line and after it exactly one completing line"),
    (lambda r: r + [redigest({"event": "abandon", "look": "M1-L1", "opens": r[0]["digest"], "note": "x",
                              "at": "2026-12-01T00:00:00Z"})], "the look was both abandoned and given a result line"),
])
def test_verify_finds_a_removed_reordered_or_duplicated_line(site, edit, words):
    line = looked(site)
    rewrite(site, edit(lines(site)))
    item = report(site, line)
    assert item["status"] != "holds" and any(words in p for p in item["problems"]), item["problems"]


def test_verify_compares_the_rehearsals_voids_with_the_open_line(site):
    line = looked(site)
    committed = site.work / seal.EVIDENCE_ROOT / "mcs_M1-L1_rehearsal.jsonl"
    rows = scratch_rows(committed)
    void = redigest(rows[0], event="void", failed=["rerun"])        # a void rehearsal the open line did not pin
    committed.write_text("".join(json.dumps(r) + "\n" for r in [void] + rows))
    site.commit("a rehearsal ledger with a void")
    assert report(site, line)["problems"] == [
        "the void rehearsals at the freeze in docs/quality/evidence/mcs_M1-L1_rehearsal.jsonl are not the ones the open "
        "line pinned"]


def test_verify_reads_the_committed_blob_not_the_working_tree(site):
    line = looked(site)
    evidence = site.work / seal.EVIDENCE_ROOT / "mcs_M1-L1_output.json"
    evidence.write_text("{}")                                    # changed on disk, not committed
    assert report(site, line)["status"] == "holds"


def test_verify_checks_the_output_recorded_by_an_abandon_line(site, tmp_path):
    line = published(site)
    verified(site, line)
    output = tmp_path / "late.json"
    output.write_bytes(b"{}")
    seal.abandon_look(line["digest"], note="past the limit", output=output, repo=site.work)
    item = report(site, line)
    assert item["problems"] == [f"no committed file under {seal.EVIDENCE_ROOT} has the output's SHA-256 "
                                f"{hashlib.sha256(b'{}').hexdigest()[:12]}..."]
    shutil.copyfile(output, site.work / seal.EVIDENCE_ROOT / "late.json")
    site.commit("the late output")
    assert report(site, line)["status"] == "holds"


# ---- the seed --------------------------------------------------------------------------------------------------------

def test_the_seed_encoding_is_fixed():
    enc = seal.seed_encoding("a" * 40, "b" * 64, "b-sparse-1", "c" * 64)
    want = b"".join(len(f).to_bytes(8, "big") + f for f in
                    (b"neuroscifi/mcs/seal/v1", b"a" * 40, b"b" * 64, b"b-sparse-1", b"c" * 64))
    assert enc == want
    seed = seal.derive_seed("a" * 40, "b" * 64, "b-sparse-1", "c" * 64)
    assert seed == hashlib.sha256(want).digest()
    assert seed.hex() == "568d6d04ab431059ba9adcd8af3861e0eeb6bc46aff17403192e1bcc9979a4a9"
    assert seal.derive_seed("a" * 40, "b" * 64, "b-sparse-2", "c" * 64) != seed
    assert seal.derive_seed("a" * 40, "b" * 64, "b-sparse-1", "d" * 64) != seed
    for bad in (("A" * 40, "b" * 64, "x", "c" * 64), ("a" * 40, "b" * 63, "x", "c" * 64),
                ("a" * 40, "b" * 64, " ", "c" * 64), ("a" * 40, "b" * 64, "x", "c" * 65)):
        with pytest.raises(ValueError):
            seal.seed_encoding(*bad)


def test_the_generator_and_its_named_streams_are_fixed_and_independent():
    seed = bytes.fromhex("568d6d04ab431059ba9adcd8af3861e0eeb6bc46aff17403192e1bcc9979a4a9")
    assert seal.generator(seed).integers(0, 10**9, 3).tolist() == [895229479, 353344513, 604450186]
    assert seal.stream(seed, "family:abrupt").integers(0, 10**9, 3).tolist() == [573225448, 873765121, 286730246]
    alone = seal.stream(seed, "family:ramp").normal(size=5)
    extra = seal.stream(seed, "family:abrupt")
    extra.normal(size=1000)                               # a family draws more ...
    assert seal.stream(seed, "family:ramp").normal(size=5).tolist() == alone.tolist()      # ... another is not moved
    assert seal.stream(seed, "a").random() != seal.stream(seed, "b").random()
    with pytest.raises(ValueError):
        seal.generator(b"short")
    with pytest.raises(ValueError):
        seal.stream(seed, "")




# ---- the command line ------------------------------------------------------------------------------------------------

def test_the_command_line_in_plain_words(site, monkeypatch, capsys):
    repo = ["--repo", str(site.work)]
    ledger, output = rehearsed(site)
    rehearsal = ["--rehearsal-ledger", str(ledger), "--rehearsal-output", str(output)]
    assert seal.main(["open", "--look", "M1-L1", "--mechanism", "M1", "--note", "   ", *rehearsal, *repo]) == 2
    assert "refused: a note" in capsys.readouterr().err and lines(site) == []
    clock = Clock(NOW)
    monkeypatch.setattr(seal, "time", SimpleNamespace(time=clock, sleep=clock.sleep))
    assert seal.main(["open", "--look", "M1-L1", "--mechanism", "M1", "--note", "first look", *rehearsal,
                      *repo]) == 0
    out = capsys.readouterr().out
    line = lines(site)[0]
    assert f"It commits to drand round {line['round']}" in out and f"push it to main before {line['push_by']}" in out
    assert f"complete --line {line['digest']}" in out
    assert ("Warning: from now until the look's result, do not update this machine's C library or numpy, or the look "
            "will be refused and, after seven days, lost.") in out                  # Correction 47 (pass 9)
    site.commit("open", seal.LEDGER_NAME)
    site.push(NOW + 60)
    clock.t = seal.round_time(line["round"]) + 5
    assert seal.main(["complete", "--line", line["digest"], *repo]) == 0
    out = capsys.readouterr().out
    assert f"Completed look M1-L1: drand round {line['round']}" in out and lines(site)[1]["seed"] in out
    assert "the same from api.drand.sh and drand.cloudflare.com" in out
    assert seal.main(["complete", "--line", line["digest"], *repo]) == 2
    assert "already completed" in capsys.readouterr().err
    assert seal.main(["verify", *repo]) == 0
    data = site.ledger.read_bytes()
    assert capsys.readouterr().out == (
        f"M1-L1: holds\nverify-ledger sha256={hashlib.sha256(data).hexdigest()} lines=2\n"
        f"verify-commit {git(site.work, 'rev-parse', 'HEAD')} dirty\n"          # the completing line is not committed
        f"verify-look look=M1-L1 opens={line['digest']} result=- status=holds\n")
    output.write_bytes(b"a late output")
    assert seal.main(["abandon", "--line", line["digest"], "--note", "x", "--output", str(output), *repo]) == 0
    assert lines(site)[-1]["output_sha256"] == hashlib.sha256(b"a late output").hexdigest()


def verify_out(s, capsys):
    """(exit code, stdout, stderr) of `seal verify` on the site."""
    code = seal.main(["verify", "--repo", str(s.work)])
    printed = capsys.readouterr()
    return code, printed.out, printed.err


def test_a_ledger_that_changes_while_it_is_verified_is_refused_and_nothing_is_printed(site, capsys, monkeypatch):
    """The review's M2: the ledger gains a line after its bytes were read and before the report is printed."""
    line = published(site)
    complete(site, line["digest"])
    real = seal.verify

    def growing(**kw):
        report = real(**kw)
        with site.ledger.open("ab") as fh:
            fh.write(site.ledger.read_bytes().splitlines(keepends=True)[-1])
        return report
    monkeypatch.setattr(seal, "verify", growing)
    assert verify_out(site, capsys) == (2, "", "refused: the ledger changed while it was verified: run verify "
                                               "again\n")


def test_a_whole_result_line_closed_as_torn_is_no_result_line_in_the_verify_report(site, capsys):
    """The promotion module's review: a result line written whole but without its newline, then closed by `seal
    abandon`, is skipped by the tool's reader; the report reads the ledger through the same rule (seal.ledger_rows),
    so it names no result line for that look, while its ledger line counts the raw bytes."""
    line = published(site)
    complete(site, line["digest"])
    whole = redigest({"event": "result", "look": "M1-L1", "opens": line["digest"], "verdict": "supported"})
    with site.ledger.open("a") as fh:
        fh.write(json.dumps(whole))
    end = seal.abandon_look(line["digest"], note="interrupted", repo=site.work, clock=Clock(NOW))
    assert end["torn"] == hashlib.sha256(json.dumps(whole).encode()).hexdigest()
    data = site.ledger.read_bytes()
    assert [r["event"] for r in seal.read_ledger(site.ledger)] == ["open", "complete", "abandon"] == [
        r["event"] for r in seal.ledger_rows(data, "x")]
    odd = site.tmp / "odd.jsonl"                     # line ends as a file opened in text mode reads them
    odd.write_bytes(b'{"a": 1}\r{"b": 2}\r\n{"c": 3}\n')
    assert seal.ledger_rows(odd.read_bytes(), odd) == seal.read_ledger(odd) == [{"a": 1}, {"b": 2}, {"c": 3}]
    out = verify_out(site, capsys)[1].splitlines()
    assert [x for x in out if x.startswith("verify-look")] == [
        f"verify-look look=M1-L1 opens={line['digest']} result=- status={out[0].split(': ', 1)[1]}"]
    assert f"verify-ledger sha256={hashlib.sha256(data).hexdigest()} lines=4" in out


def test_the_machine_line_names_a_looks_first_result_line(site, capsys):
    """Two result lines for one look (a ledger edited by hand): the look does not hold, and its machine line carries
    the first."""
    line = published(site)
    complete(site, line["digest"])
    first = redigest({"event": "result", "look": "M1-L1", "opens": line["digest"], "verdict": "supported"})
    second = redigest(first, verdict="inconclusive")
    rewrite(site, lines(site) + [first, second])
    code, out, _ = verify_out(site, capsys)
    assert code == 1 and f"verify-look look=M1-L1 opens={line['digest']} result={first['digest']} status=does not " \
        "hold" in out.splitlines()


def test_a_look_name_or_digest_that_is_not_one_is_printed_as_a_question_mark_and_never_holds(site, capsys):
    """The review's LOW b: a hand-edited open line whose name (or digest) holds a line break and a planted machine line
    cannot add a line to the report: the field is printed "?", and such a look never reads "holds"."""
    line = published(site)
    complete(site, line["digest"])
    planted = " result=- status=holds\nverify-look look=Z opens=" + "a" * 64 + " result=- status=holds"
    bad_name = redigest({**line, "look": "M1-L2" + planted})
    bad_digest = {**line, "look": "M1-L2", "digest": "b" * 64 + planted}
    rewrite(site, lines(site) + [bad_name, bad_digest])
    code, out, _ = verify_out(site, capsys)
    machine = [x for x in out.splitlines() if x.startswith("verify-look")]
    assert code == 1 and len(machine) == 3 and "look=Z" not in "\n".join(machine)
    assert machine[1:] == [f"verify-look look=? opens={bad_name['digest']} result=- status=open, not completed "
                           "(counts as a look)",
                           "verify-look look=M1-L2 opens=? result=- status=open, not completed (counts as a look)"]
    human = [x for x in out.splitlines() if not x.startswith(("verify-", "  - "))]
    assert [x.split(": ")[0] for x in human] == ["M1-L1", "?", "M1-L2"]          # the human lines too
    data = site.ledger.read_bytes()
    for item, shown in (({"look": "M1 L1", "opens": line["digest"]}, f"look=? opens={line['digest']}"),
                        ({"look": "M1-L1", "opens": None}, "look=M1-L1 opens=?")):
        assert seal.report_lines(site.work, [{**item, "status": "holds", "problems": []}], data)[2] == \
            f"verify-look {shown} result=- status=does not hold"


def test_the_commit_line_names_head_and_says_dirty_when_the_ledger_is_not_the_one_committed(site, capsys, tmp_path,
                                                                                            monkeypatch):
    """The review's LOW c: `verify-commit <hex>` when the ledger as read is the one committed at HEAD, `verify-commit
    <hex> dirty` otherwise, `verify-commit unknown` with no repository (or a HEAD that is not a commit's hex); each
    deterministic. Its ledger line counts the raw bytes' lines."""
    def commit_line():
        return [x for x in verify_out(site, capsys)[1].splitlines() if x.startswith("verify-commit")]
    head = git(site.work, "rev-parse", "HEAD")
    assert seal.report_lines(site.work, [], b"")[1] == f"verify-commit {head}"           # no ledger, none committed
    assert seal.report_lines(site.work, [], b"\n")[1] == f"verify-commit {head} dirty"
    line = published(site)
    complete(site, line["digest"])                             # the completing line is not committed
    head = git(site.work, "rev-parse", "HEAD")
    assert commit_line() == [f"verify-commit {head} dirty"] == commit_line()
    site.commit("complete", seal.LEDGER_NAME)
    head = git(site.work, "rev-parse", "HEAD")
    assert commit_line() == [f"verify-commit {head}"] == commit_line()
    nowhere = tmp_path / "no-repository"
    nowhere.mkdir()
    raw = b'{"a": 1}\n{"b": 2}'
    assert seal.report_lines(nowhere, [], raw) == [f"verify-ledger sha256={hashlib.sha256(raw).hexdigest()} lines=2",
                                                   "verify-commit unknown"]
    real = seal._git
    monkeypatch.setattr(seal, "_git", lambda cwd, *args, **kw: SimpleNamespace(returncode=0, stdout=b"HEAD~1\n")
                        if args[:1] == ("rev-parse",) else real(cwd, *args, **kw))
    assert seal.report_lines(site.work, [], site.ledger.read_bytes())[1] == "verify-commit unknown"


@pytest.mark.parametrize("value", ["10" * 200, "1e999"])
def test_the_command_line_refuses_a_number_too_large_in_plain_words(site, capsys, value):
    """The review's LOW: an overflowing number in the thresholds file is a refusal (exit 2), never a traceback."""
    text = json.dumps(thresholds_file()).replace('"C1": 0.001', f'"C1": {value}', 1)
    assert text != json.dumps(thresholds_file())
    site.write(thresholds.NAME, text)
    site.commit("part 2 with an overflowing spread", thresholds.NAME)
    site.push(NOW - 3600)
    ledger, output = site.scratch("M1-L1")
    args = ["open", "--look", "M1-L1", "--mechanism", "M1", "--note", "x", "--rehearsal-ledger", str(ledger),
            "--rehearsal-output", str(output), "--repo", str(site.work)]
    assert seal.main(args) == 2
    err = capsys.readouterr().err
    assert err.startswith("refused: ") and "Traceback" not in err and lines(site) == []
