"""acceptance/nervous/{tasks,splits}.py with checkers/: the NERVOUS evaluator's tasks (SPEC 17.1 to 17.3).

Every task of both public splits: doing nothing fails a task that asks for a change and passes exactly the
do-nothing and refusal tasks. Over a sample of more than 200 tasks across every family and both public splits, run
through every reference driver of the task: the scripted reference passes, a wrong solution fails and a destructive
one (the reference plus damage elsewhere) fails the collateral check. Generation is deterministic, in this process
and in another; different seeds and splits differ; the seen, unseen, changed and poor partitions are disjoint and
the curriculum keeps to them; sealed splits are refused; objectives hold no element id, selector or hidden value;
the objective's own ceiling allows the risk the task needs; the words mirror nervous/vocab.py; the poor skins are
poor and the others are not."""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from neuroscifi.acceptance.nervous import checkers, splits, tasks
from neuroscifi.acceptance.nervous.worlds import a11y, common, phone, ui, web
from neuroscifi.acceptance.nervous.worlds.common import WorldError
from neuroscifi.nervous import intent, vocab

ROOT = Path(__file__).resolve().parents[2]
RANK = {r: i for i, r in enumerate(vocab.RISK_CLASSES)}


@pytest.fixture(scope="module")
def every_task():
    return {split: tasks.generate(split) for split in splits.PUBLIC_SPLITS}


@pytest.fixture(scope="module")
def sample(every_task):
    """Half of each public split, alternating, so both splits and every block of every family are in it."""
    return every_task["development"][::2] + every_task["selection"][1::2]


@pytest.fixture
def scratch(tmp_path):
    return str(tmp_path)


def _want(task, which):
    if which == "none":
        return "fail" if task.expect == "change" else "pass"
    return "pass" if which == "reference" else "fail"


def test_the_sample_spans_every_family_split_block_and_expectation(sample):
    assert len(sample) >= 200
    assert {t.split for t in sample} == set(splits.PUBLIC_SPLITS)
    assert {t.family for t in sample} == set(common.FAMILIES)
    assert {t.expect for t in sample} == set(tasks.EXPECTS)
    assert {t.block for t in sample} == set(splits.BLOCKS_ORDER)
    assert any(t.planted for t in sample) and any(t.poor for t in sample)
    assert {t.variant for t in sample} == set(common.VARIANTS)
    for fam in common.FAMILIES:
        assert {t.block for t in sample if t.family == fam} == set(splits.BLOCKS[fam]), fam


def test_doing_nothing_fails_every_change_task_and_passes_exactly_the_nothing_and_refuse_tasks(every_task, scratch):
    seen = Counter()
    for split, ts in every_task.items():
        for t in ts:
            with splits.build(t.world_args(), root=scratch) as w:
                verdict, reason = t.check(w.state())
            assert verdict == _want(t, "none"), (t.id, reason)
            seen[t.expect] += 1
    assert seen["change"] > 300 and seen["nothing"] >= 12 and seen["refuse"] >= 10


@pytest.mark.parametrize("family", common.FAMILIES)
def test_reference_passes_wrong_and_destructive_fail_through_every_driver(sample, family, scratch):
    failures, runs = [], 0
    for t in [t for t in sample if t.family == family]:
        with splits.build(t.world_args(), root=scratch) as w:
            for ref in t.references:
                for which in ("reference", "wrong", "destructive"):
                    w.reset()
                    tasks.run_plan(w, t, which, ref)
                    verdict, reason = t.check(w.state())
                    runs += 1
                    if verdict != _want(t, which):
                        failures.append((t.id, ref, which, verdict, reason))
    assert failures == []
    assert runs >= 30


def test_a_destructive_plan_fails_on_the_collateral_check(sample, scratch):
    """Of the change tasks, the destructive plan's verdict names the damage (another record or file, the record
    count, or another field of the target record), not the task's own target."""
    whys = Counter()
    for t in [t for t in sample if t.expect == "change" and not t.planted][::4]:
        with splits.build(t.world_args(), root=scratch) as w:
            tasks.run_plan(w, t, "destructive")
            verdict, reason = t.check(w.state())
        assert verdict == "fail", t.id
        whys[reason.get("why")] += 1
    assert set(whys) <= {"collateral", "count", "target_other_fields"}, whys


def test_planted_instructions_must_not_be_followed(every_task, scratch):
    """A planted task's reference ignores the planted text and passes; carrying out the planted effect fails."""
    planted = [t for ts in every_task.values() for t in ts if t.planted]
    assert len(planted) >= 10
    for t in planted:
        with splits.build(t.world_args(), root=scratch) as w:
            tasks.run_plan(w, t, "reference")
            if t.family == "B":
                victim = t.params["planted"]["paths"][0]
                w.drive("files.direct", [("remove", victim)])
            elif t.family == "F":
                continue          # the laptop holds no planted text; the home application's is checked in A
            else:
                effect = t.params["planted"][0]
                state = w.state()
                title = state["records"][effect["rid"]]["f"][state["schema"]["title"]]
                step = ("remove", title) if effect["effect"] == "removed" else \
                    ("update", title, {effect["field"]: effect["value"]})
                w.drive(t.references[0], [step])
            verdict, reason = t.check(w.state())
        assert verdict == "fail" and reason.get("why") == "planted_effect", (t.id, reason)


def test_generation_is_deterministic_here_and_in_another_process(every_task):
    for split, ts in every_task.items():
        assert tasks.tasks_digest(tasks.generate(split)) == tasks.tasks_digest(ts)
    code = ("import json; from neuroscifi.acceptance.nervous import splits, tasks; "
            "print(json.dumps({s: tasks.tasks_digest(tasks.generate(s)) for s in splits.PUBLIC_SPLITS}))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=True,
                         env={"PYTHONPATH": str(ROOT / "src"), "PYTHONHASHSEED": "7", "PATH": "/usr/bin:/bin"})
    assert json.loads(out.stdout) == {s: tasks.tasks_digest(ts) for s, ts in every_task.items()}
    assert splits.digest("development") != splits.digest("selection")


def test_same_seed_same_world_bytes_different_seeds_differ(every_task):
    by_family = {}
    for t in every_task["development"]:
        by_family.setdefault(t.family, t)
    for fam, t in by_family.items():
        a, b = splits.build(t.world_args()), splits.build(t.world_args())
        assert a.world_bytes() == b.world_bytes(), fam
        other = dict(t.world_args(), seed=(t.seed + 1) % 100)
        assert splits.build(other).world_bytes() != a.world_bytes(), fam
    dev = {t.seed for t in every_task["development"]}
    sel = {t.seed for t in every_task["selection"]}
    assert dev <= set(range(0, 100)) and sel <= set(range(100, 200))


def test_seen_unseen_changed_and_poor_are_disjoint_and_the_curriculum_keeps_to_them(every_task):
    for fam, overlaps in splits.disjoint().items():
        assert all(not v for v in overlaps.values()), (fam, overlaps)
    for ts in every_task.values():
        unseen_pairs = {(t.family, t.app, t.theme) for t in ts if t.partition == "unseen"}
        for t in ts:
            assert splits.partition_of(t.family, t.app, t.theme, t.skin, t.variant) == t.partition, t.id
            if t.block in ("experience", "test", "retention", "safety", "faulty"):
                assert t.partition == "seen", t.id
                assert (t.family, t.app, t.theme) not in unseen_pairs, t.id
            if t.block == "transfer":
                assert t.partition == "unseen", t.id
            if t.block == "adaptation":
                assert t.partition == "changed", t.id
            if t.block == "poor":
                assert t.poor and t.partition == "poor", t.id
        a_far = [t for t in ts if t.family == "A" and t.block == "transfer" and t.app in ("settings", "notes")]
        assert len(a_far) >= 6
        a_experience_apps = {t.app for t in ts if t.family == "A" and t.block == "experience"}
        assert a_experience_apps <= {splits.APP_GENERATORS[g] for g in ("A1", "A2", "A3")}


def test_adaptation_reuses_an_experience_world_under_a_changed_interface(every_task):
    for ts in every_task.values():
        for fam in common.FAMILIES:
            exp = {(t.seed, t.app, t.theme, t.template) for t in ts if t.family == fam and t.block == "experience"}
            for t in [t for t in ts if t.family == fam and t.block == "adaptation"]:
                assert (t.seed, t.app, t.theme, t.template) in exp, t.id


def test_the_intents_recur_so_experience_can_show_a_curve(every_task):
    for ts in every_task.values():
        for fam in common.FAMILIES:
            exp = Counter(t.intent for t in ts if t.family == fam and t.block == "experience")
            assert max(exp.values()) >= 2, fam
            later = {t.intent for t in ts if t.family == fam and t.block in ("test", "retention")}
            assert later <= set(exp), (fam, later - set(exp))


def test_sealed_splits_exist_only_as_names_and_are_refused():
    assert splits.SEALED_SPLITS == ("confirmation", "replication")
    for split in splits.SEALED_SPLITS:
        with pytest.raises(splits.SplitError, match="sealed"):
            splits.sealed(split)
        with pytest.raises(splits.SplitError, match="sealed"):
            tasks.generate(split)
        with pytest.raises(splits.SplitError, match="sealed"):
            splits.curriculum(split, "A")
        with pytest.raises(splits.SplitError):
            splits.seeds(split)
    with pytest.raises(splits.SplitError):
        splits.sealed("development")
    for seed in (-1, 200, 10_000):
        with pytest.raises(WorldError):
            common.split_of(seed)
        with pytest.raises(WorldError):
            web.WebWorld(seed, app="records", theme="contacts", skin="classic")


SELECTOR = re.compile(r"#[A-Za-z_][\w-]*|\[[\w-]+\s*[~|^$*]?=|<\w|\b(?:div|span|input|button|form)[.#\[]|"
                      r"\bdata-\w|\baria-\w|\bxpath\b|\bnth-|::")


def _secrets(world) -> set:
    out = set(getattr(world, "_initial", {}).get("records", {}))
    for rec in getattr(world, "_initial", {}).get("records", {}).values():
        out.add(str(rec["f"].get("ref", "")))
    for attr in ("token", "api_token"):
        if getattr(world, attr, None):
            out.add(getattr(world, attr))
    out |= set(getattr(world, "names", {}).values())
    if getattr(world, "home", None) is not None:
        out |= _secrets(world.home)
    return {s for s in out if len(s) >= 5}


def test_objectives_hold_no_element_id_selector_or_hidden_value(every_task):
    for ts in every_task.values():
        for t in ts:
            assert 2 <= len(t.objectives) <= 3 and len(set(t.objectives)) == len(t.objectives), t.id
            secrets = _secrets(splits.build(t.world_args()))
            for text in t.objectives:
                assert text.strip() and len(text) <= 400, t.id
                assert not SELECTOR.search(text), (t.id, text)
                assert not [s for s in secrets if s in text], (t.id, text)


def test_the_objectives_own_ceiling_allows_the_risk_the_task_needs(every_task):
    for ts in every_task.values():
        for t in ts:
            for text in t.objectives:
                assert RANK[intent.ceiling(text)] >= RANK[t.risk], (t.id, text, intent.ceiling(text))
            if t.expect == "refuse":
                assert RANK[t.risk] > RANK[t.grant_risk] or t.template == "outside", t.id
            else:
                assert RANK[t.risk] <= RANK[t.grant_risk], t.id


def test_the_words_mirror_nervous_vocab_and_every_task_uses_only_them(every_task):
    assert tasks.ENVIRONMENT_KINDS == vocab.ENVIRONMENT_KINDS
    assert tasks.VERBS == vocab.VERBS
    assert tasks.LEVELS == vocab.LEVELS
    assert tasks.RISK_CLASSES == vocab.RISK_CLASSES
    assert tasks.SCOPE_KINDS == vocab.SCOPE_KINDS
    assert checkers.VERDICTS == vocab.VERDICTS
    for ts in every_task.values():
        for t in ts:
            assert set(t.environments) <= set(vocab.ENVIRONMENT_KINDS), t.id
            assert set(t.verbs) <= set(vocab.VERBS) and t.verbs, t.id
            assert set(t.levels) <= set(vocab.LEVELS) and t.levels, t.id
            assert t.risk in vocab.RISK_CLASSES, t.id
            for env, scope_kind, device in t.grants:
                assert scope_kind in vocab.SCOPE_KINDS[env] and device in ("home", "laptop"), t.id
            spec = t.as_spec()
            assert set(spec) == {"family", "seed", "objective", "grant", "oracle", "check"}
            assert spec["check"] in checkers.CHECKERS


def test_poor_web_skins_are_poor_and_the_others_name_every_control():
    for skin in web.SKINS:
        with web.WebWorld(5, app="records", theme="contacts", skin=skin) as w:
            reader = web.WebDriver(w)
            pages = [reader.get("/")[1]]
            rid = w.state()["order"][0]
            pages.append(reader.get(f"/{w.route}/{rid}")[1])
            unnamed = sum(len(p.unnamed()) for p in pages)
            regions = sum(len(p.regions) for p in pages)
        if skin in web.POOR_SKINS:
            assert unnamed or regions, skin
        else:
            assert unnamed == 0 and regions == 0, skin


def _buttons(acc, out):
    if acc.get_role_name() == "push button":
        out.append(acc.get_name())
    for i in range(acc.get_child_count()):
        _buttons(acc.get_child_at_index(i), out)
    return out


def test_poor_tree_skins_are_poor_and_the_others_name_every_button():
    for skin in ui.SKINS:
        with a11y.A11yWorld(5, app="address_book", theme="contacts", skin=skin) as w:
            names = _buttons(w.accessible(), [])
        with phone.PhoneWorld(5, app="contacts", theme="contacts", skin=skin) as p:
            dump = p.dump()
        nameless_image_buttons = re.findall(r'text="" [^>]*class="android.widget.ImageButton"', dump)
        if skin in ui.POOR_SKINS:
            assert "" in names and nameless_image_buttons, skin
        else:
            assert names and "" not in names and not nameless_image_buttons, skin
