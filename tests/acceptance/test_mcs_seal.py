"""acceptance/mcs/seal.py: sealed sets by construction, every protection a refusal. The drand arithmetic on known
rounds; the preregistered look names; the refusals before an open line (a name not preregistered, a second open
look, a dirty tree, a freeze the remote itself does not show, a remote that is not GitHub, a changed
preregistration, no generator; no margin to choose); the refusals before a completing line (no witness, a push
witnessed too late, the line gone from the remote, local time before the round, another numpy, a tree or generator
that is not the freeze, relays that disagree, a margin that is not the rule's); abandon; verify; and the seed's fixed
encoding. No test reaches the network: tests/conftest.py replaces seal._fetch and seal._activity with failures and
lets seal._ls_remote ask only a local path; these tests give them fakes (a bare repository stands for GitHub)."""
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import subprocess
from types import SimpleNamespace
import urllib.error

import numpy as np
import pytest

from neuroscifi.acceptance.mcs import seal, stats

# drand round 1 of the default chain, as api.drand.sh and drand.cloudflare.com both served it (checked by hand on
# 2026-11-30): its randomness is the SHA-256 of its signature.
ROUND_1 = {"round": 1, "randomness": "101297f1ca7dc44ef6088d94ad5fb7ba03455dc33d53ddb412bbc4564ed986ec",
           "signature": "8d61d9100567de44682506aea1a7a6fa6e5491cd27a0a0ed349ef6910ac5ac20ff7bc3e09d7c046566c9f7f3c6f3b"
                        "10104990e7cb424998203d8f7de586fb7fa5f60045417a432684f85093b06ca91c769f0e7ca19268375e659c2a23"
                        "52b4655",
           "previous_signature": "176f93498eac9ca337150b46d21dd58673ea4e3581185f869672e59fa4cb390a"}
GH = "https://github.com/lane/sealed.git"
NAMES = "### Look names\n\n```text\nM1-L1\nM1-L2\nM1-L1-R1\n```\n"
PREREG = "conditions, margins, n = 40\n\n" + NAMES
NOW = datetime(2026, 11, 30, 12, 0, 7, tzinfo=timezone.utc).timestamp()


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
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


class Site:
    """A checkout whose origin is a GitHub URL; a bare repository stands for GitHub, `events` for its activity
    record, `answers` for what each relay says."""

    def __init__(self, work, bare):
        self.work, self.bare, self.events, self.answers, self.calls = work, bare, [], {}, []

    @property
    def ledger(self):
        return self.work / seal.LEDGER_NAME

    def push(self, at, ref="main"):
        heads = git(self.bare, "for-each-ref", "--format=%(objectname)", f"refs/heads/{ref}")
        git(self.work, "push", "-q", "--force", str(self.bare), f"HEAD:refs/heads/{ref}")
        self.events.append({"id": len(self.events) + 1, "activity_type": "push", "ref": f"refs/heads/{ref}",
                            "before": heads or "0" * 40, "after": git(self.work, "rev-parse", "HEAD"),
                            "timestamp": seal._iso(at)})

    def commit(self, message="ledger", *paths):
        git(self.work, "add", *(paths or ("-A",)))
        git(self.work, "commit", "-q", "-m", message)


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k, v in (("NAME", "Lane"), ("EMAIL", "lane@example.invalid")):
        monkeypatch.setenv(f"GIT_AUTHOR_{k}", v)
        monkeypatch.setenv(f"GIT_COMMITTER_{k}", v)
    bare, work = tmp_path / "github.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    for rel, text in ((seal.PREREGISTRATION_NAME, PREREG), (f"{seal.GENERATOR_NAME}/__init__.py", ""),
                      (f"{seal.GENERATOR_NAME}/draw.py", "def draw(seed):\n    return seed\n"),
                      (".gitignore", "*.local.py\n")):
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text)
    s = Site(work, bare)
    s.commit("freeze")
    git(work, "remote", "add", "origin", GH)
    s.push(NOW - 86400)
    guarded = seal._ls_remote
    monkeypatch.setattr(seal, "_ls_remote", lambda url, branch: guarded(str(bare) if url == GH else url, branch))

    def activity(repository, ref):          # every event, whatever ref was asked: the witness filters itself
        assert repository == "lane/sealed" and ref == "refs/heads/main"
        return [dict(e) for e in s.events]
    monkeypatch.setattr(seal, "_activity", activity)

    def fetch(url, timeout):
        s.calls.append(url)
        host, r = url.split("/")[2], int(url.rsplit("/", 1)[1])
        return json.dumps(s.answers.get(host, beacon)(r)).encode()
    monkeypatch.setattr(seal, "_fetch", fetch)
    return s


def open_(s, clock=NOW, **kw):
    args = {"look": "M1-L1", "mechanism": "M1", "note": "first sealed look at M1", "repo": s.work,
            "clock": Clock(clock), **kw}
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


# ---- open ------------------------------------------------------------------------------------------------------------

def test_open_writes_one_line_committing_to_the_round_an_hour_ahead(site):
    line = open_(site, clock=NOW + 0.9)
    assert lines(site) == [line]
    assert line["event"] == "open" and line["look"] == "M1-L1" and line["mechanism"] == "M1"
    head = git(site.work, "rev-parse", "HEAD")
    assert line["freeze_commit"] == head == line["remote_head"]
    assert (line["repository"], line["remote_url"], line["branch"]) == ("lane/sealed", GH, "main")
    assert line["preregistration"] == seal.PREREGISTRATION_NAME
    assert line["preregistration_sha256"] == hashlib.sha256(PREREG.encode()).hexdigest()
    assert line["generator"] == {f"{seal.GENERATOR_NAME}/__init__.py": hashlib.sha256(b"").hexdigest(),
                                 f"{seal.GENERATOR_NAME}/draw.py":
                                     hashlib.sha256(b"def draw(seed):\n    return seed\n").hexdigest()}
    assert line["numpy"] == np.__version__ and line["margin_seconds"] == 3600
    assert line["at"] == "2026-11-30T12:00:07Z"
    assert line["round"] == seal.earliest_round(math.floor(NOW), 3600)
    assert seal.round_time(line["round"]) >= NOW + 3600 > seal.round_time(line["round"] - 1)
    assert line["push_by"] == seal._iso(seal.round_time(line["round"]) - 60)
    assert line["chain_hash"] == seal.CHAIN_HASH and line["note"] == "first sealed look at M1"
    assert line["digest"] == seal.line_digest(line)


def test_open_has_no_margin_to_choose(site):
    with pytest.raises(TypeError):
        open_(site, margin=600)
    with pytest.raises(SystemExit):
        seal.main(["open", "--look", "M1-L1", "--mechanism", "M1", "--note", "x", "--margin", "600",
                   "--repo", str(site.work)])
    assert lines(site) == []


def test_open_refuses_a_name_that_is_not_preregistered(site):
    refused(site, "not a preregistered look name", lambda: open_(site, look="M1-L9"))
    (site.work / seal.PREREGISTRATION_NAME).write_text("conditions, margins, n = 40\n")
    site.commit("drop the list")
    site.push(NOW - 3600)
    refused(site, "no heading", lambda: open_(site))


def test_open_refuses_a_blank_note_or_name(site):
    for kw, words in (({"note": "  "}, "note"), ({"look": ""}, "look"), ({"mechanism": "b\nc"}, "one line")):
        refused(site, words, lambda: open_(site, **kw))


def test_open_refuses_a_tree_that_is_not_the_freeze(site):
    (site.work / "scratch.txt").write_text("x")
    refused(site, "uncommitted changes", lambda: open_(site))
    (site.work / "scratch.txt").unlink()
    first = git(site.work, "rev-parse", "HEAD")
    (site.work / "mechanism.py").write_text("x = 1\n")
    site.commit("after the freeze")
    site.push(NOW - 3600)
    refused(site, "differs from the freeze commit", lambda: open_(site, freeze=first))


def test_open_refuses_a_freeze_the_remote_does_not_show_even_with_a_faked_local_ref(site):
    (site.work / "mechanism.py").write_text("x = 1\n")
    site.commit("not pushed")
    git(site.work, "update-ref", "refs/remotes/origin/main", "HEAD")      # the attack of critique2.md CRITICAL 1.4
    refused(site, "not on the remote's main", lambda: open_(site))
    site.push(NOW - 3600)
    assert open_(site)["freeze_commit"] == git(site.work, "rev-parse", "HEAD")


def test_open_refuses_a_remote_head_this_checkout_does_not_have(site, tmp_path):
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(site.bare), str(other))
    (other / "x.txt").write_text("x")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "elsewhere")
    git(other, "push", "-q", "origin", "main")
    refused(site, "git fetch first", lambda: open_(site))


def test_the_remote_is_asked_without_any_local_git_rewrite(site, tmp_path, monkeypatch):
    """An `insteadOf` in the global or the checkout's git configuration could send ls-remote to a repository the
    agent controls. _ls_remote runs with no global or system configuration and outside the checkout."""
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
    refused(site, "not on GitHub: a look needs a witness", lambda: open_(site))
    assert seal.github_repository("git@github.com:o/r.git") == "o/r"
    assert seal.github_repository("ssh://git@github.com/o/r") == "o/r"
    for bad in ("https://github.com.evil.example/o/r", "https://gitlab.com/o/r.git", "/srv/r.git"):
        with pytest.raises(seal.Refused, match="not on GitHub"):
            seal.github_repository(bad)


def test_open_refuses_a_preregistration_that_is_not_the_frozen_one(site):
    git(site.work, "update-index", "--assume-unchanged", seal.PREREGISTRATION_NAME)    # the tree looks clean
    (site.work / seal.PREREGISTRATION_NAME).write_text(PREREG + "n = 20\n")
    refused(site, "not the one committed in the freeze commit", lambda: open_(site))


def test_open_refuses_a_freeze_without_the_generator(site):
    git(site.work, "rm", "-q", "-r", seal.GENERATOR_NAME)
    site.commit("no generator")
    site.push(NOW - 3600)
    refused(site, "has no file in the freeze commit", lambda: open_(site))


def test_one_look_open_at_a_time_and_one_look_per_name(site):
    first = open_(site)
    refused(site, "'M1-L1' is still open", lambda: open_(site, look="M1-L2"))
    seal.abandon_look(first["digest"], note="the harness failed its rehearsal", repo=site.work, clock=Clock(NOW))
    refused(site, "already has a look named 'M1-L1'", lambda: open_(site))
    assert open_(site, look="M1-L2")["look"] == "M1-L2"
    with site.ledger.open("a") as fh:
        fh.write("not json\n")
    refused(site, "edited by hand", lambda: open_(site, look="M1-L1-R1"))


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
    assert done["witness"] == {"service": "github", "repository": "lane/sealed", "ref": "refs/heads/main",
                               "line_commit": line_commit, "activity_id": 2, "activity_type": "push",
                               "before": site.events[0]["after"], "after": line_commit,
                               "timestamp": seal._iso(NOW + 60)}
    seed = seal.derive_seed(line["freeze_commit"], line["preregistration_sha256"], "M1-L1", b["randomness"])
    assert done["seed"] == seed.hex() and seal.seed_of(line["digest"], repo=site.work) == seed
    assert done["numpy"] == np.__version__ and done["digest"] == seal.line_digest(done)


def test_a_back_dated_line_cannot_be_completed(site):
    """The old test opened a line an hour in the past and completed it. The witness is GitHub's clock: the line
    reached the remote after its round's randomness could be known."""
    line = published(site, clock=NOW - 3600, push_at=NOW)
    refused(site, "after .* before round", lambda: complete(site, line["digest"]))
    assert site.calls == []


@pytest.mark.parametrize("lead, ok", [(60, True), (59, False), (-30, False)])
def test_the_push_must_be_witnessed_a_minute_before_the_round(site, lead, ok):
    line = open_(site)
    site.commit("open", seal.LEDGER_NAME)
    site.push(seal.round_time(line["round"]) - lead)
    if ok:
        assert complete(site, line["digest"])["witness"]["timestamp"] == seal._iso(seal.round_time(line["round"]) - 60)
    else:
        refused(site, "could have been known; abandon", lambda: complete(site, line["digest"]))


def test_complete_refuses_without_a_witness(site):
    line = open_(site)
    refused(site, "no commit on the remote's main holds this exact open line", lambda: complete(site, line["digest"]))
    site.commit("open", seal.LEDGER_NAME)
    refused(site, "no commit on the remote's main holds", lambda: complete(site, line["digest"]))   # committed only
    site.push(NOW + 60)
    site.events.pop()                                        # pushed, but the service has no record of it
    refused(site, "GitHub has no record of a push", lambda: complete(site, line["digest"]))
    site.events.append({"id": 9, "activity_type": "push", "ref": "refs/heads/elsewhere", "before": "0" * 40,
                        "after": git(site.work, "rev-parse", "HEAD"), "timestamp": seal._iso(NOW + 60)})
    refused(site, "GitHub has no record of a push", lambda: complete(site, line["digest"]))
    assert site.calls == []


def test_complete_refuses_a_line_that_is_no_longer_on_the_remote(site):
    first = git(site.work, "rev-parse", "HEAD")
    line = published(site)
    git(site.work, "push", "-q", "--force", str(site.bare), f"{first}:refs/heads/main")
    refused(site, "no commit on the remote's main holds", lambda: complete(site, line["digest"]))


def test_complete_refuses_a_remote_that_is_not_github(site):
    line = published(site)
    with pytest.raises(seal.Refused, match="not on GitHub"):
        seal.push_witness(site.work, {**line, "remote_url": "https://gitlab.com/lane/sealed.git"})


def test_complete_refuses_before_the_round(site):
    line = published(site)
    refused(site, "complete after the round's time",
            lambda: complete(site, line["digest"], at=seal.round_time(line["round"]) - 1))
    assert site.calls == []


def test_complete_refuses_another_numpy(site, monkeypatch):
    line = published(site)
    monkeypatch.setattr(seal.np, "__version__", "1.26.4")
    refused(site, "numpy is 1.26.4 here", lambda: complete(site, line["digest"]))


def test_complete_refuses_a_tree_or_generator_that_is_not_the_freeze(site):
    line = published(site)
    extra = site.work / seal.GENERATOR_NAME / "extra.local.py"         # ignored by git, so the tree looks clean
    extra.write_text("BIAS = 1\n")
    refused(site, "the generator on disk is not the open line's", lambda: complete(site, line["digest"]))
    extra.unlink()
    (site.work / seal.GENERATOR_NAME / "draw.py").write_text("def draw(seed):\n    return 0\n")
    refused(site, "uncommitted changes", lambda: complete(site, line["digest"]))
    site.commit("tune the generator")
    refused(site, "differs from the freeze commit", lambda: complete(site, line["digest"]))
    assert site.calls == []


def test_complete_refuses_relays_that_disagree_and_writes_nothing(site):
    line = published(site)
    site.answers["drand.cloudflare.com"] = lambda r: beacon(r, b"a relay answered by the agent")
    refused(site, "do not give the same round", lambda: complete(site, line["digest"]))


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
    refused(site, "already completed", lambda: seal.abandon_look(line["digest"], note="x", repo=site.work))
    assert len(site.calls) == 2


def test_an_abandoned_line_stays_a_look_and_cannot_be_completed(site):
    line = published(site)
    end = seal.abandon_look(line["digest"], note="the controls failed", repo=site.work, clock=Clock(NOW + 100))
    assert end == {"event": "abandon", "look": "M1-L1", "opens": line["digest"], "note": "the controls failed",
                   "at": seal._iso(NOW + 100), "digest": end["digest"]} and end["digest"] == seal.line_digest(end)
    refused(site, "was abandoned", lambda: complete(site, line["digest"]))
    refused(site, "was abandoned", lambda: seal.abandon_look(line["digest"], note="again", repo=site.work))
    refused(site, "note", lambda: seal.abandon_look("0" * 64, note=" ", repo=site.work))
    assert stats.next_look_alpha(lines(site), "M1") == stats.RELOOK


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

def test_verify_says_holds_or_exactly_what_does_not(site):
    line = published(site)
    complete(site, line["digest"])
    site.commit("complete", seal.LEDGER_NAME)
    site.push(seal.round_time(line["round"]) + 100)
    clock = Clock(seal.round_time(line["round"]) + 86400)
    report = seal.verify(repo=site.work, sleep=clock.sleep, clock=clock)
    assert report == [{"look": "M1-L1", "opens": line["digest"], "status": "holds", "problems": []}]
    site.answers["drand.cloudflare.com"] = site.answers["api.drand.sh"] = lambda r: beacon(r, b"other")
    site.events.pop(1)                     # GitHub's record of the open line's push is gone; only the later one
    [item] = seal.verify(repo=site.work, sleep=clock.sleep, clock=clock)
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
    clock = Clock(seal.round_time(line["round"]) + 86400)
    [item] = seal.verify(repo=site.work, sleep=clock.sleep, clock=clock)
    assert item["status"] == "does not hold"
    assert any("could have been known" in p for p in item["problems"])
    assert "the relays' randomness is not the one recorded" in item["problems"]


def test_verify_reports_abandoned_and_open_lines_as_looks(site):
    first = open_(site)
    seal.abandon_look(first["digest"], note="rehearsal failed", repo=site.work)
    second = open_(site, look="M1-L2")
    report = seal.verify(repo=site.work)
    assert [(i["look"], i["status"], i["problems"]) for i in report] == [
        ("M1-L1", "abandoned (counts as a look)", []), ("M1-L2", "open, not completed (counts as a look)", [])]
    assert report[1]["opens"] == second["digest"]
    # a ledger where a second line was opened while the first was still open (only an altered tool writes it)
    rows = lines(site)
    site.ledger.write_text("".join(json.dumps(r) + "\n" for r in (rows[0], rows[2], rows[1])))
    assert seal.verify(repo=site.work)[1]["problems"] == ["opened while look 'M1-L1' was still open"]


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
    assert seal.main(["open", "--look", "M1-L1", "--mechanism", "M1", "--note", "   ", *repo]) == 2
    assert "refused: a note" in capsys.readouterr().err and lines(site) == []
    clock = Clock(NOW)
    monkeypatch.setattr(seal, "time", SimpleNamespace(time=clock, sleep=clock.sleep))
    assert seal.main(["open", "--look", "M1-L1", "--mechanism", "M1", "--note", "first look", *repo]) == 0
    out = capsys.readouterr().out
    line = lines(site)[0]
    assert f"It commits to drand round {line['round']}" in out and f"push it to main before {line['push_by']}" in out
    assert f"complete --line {line['digest']}" in out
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
    assert capsys.readouterr().out == "M1-L1: holds\n"
    assert seal.main(["abandon", "--line", line["digest"], "--note", "x", *repo]) == 2
