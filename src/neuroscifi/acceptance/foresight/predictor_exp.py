"""The action-conditioned predictor against its baselines on decision records (PREDICTIVE lane learn, item 5;
directive 5.1). Development only: every figure is labelled "development, exploratory, not evidence".

Transitions come from resolved decision records grouped into episodes (streams.read_episodes: by goal digest, in step
order): for each record, (its cues, its choice) -> the three relational targets of foresight.predictor (the effects
observed after it). Its status (streams.status_of) is `observed` (successful or not: both are fitted and scored),
`refused` (the act not performed) or `missing` (performed, result not seen): the last two are counted as their own
classes and never fitted or scored. Records with an internal outcome source are left out.

Baselines (foresight.predictor): `persistence` (each target as it stood before the step: the previous step's observed
effects in the episode, and before the first step nothing changed, no contradiction, the goal unresolved);
`action_independent` (the same logistic model without the choice); `predicate`: the decision records carry no value of
the product's hand-authored goal predicates, so this experiment stands them in with fixed rules over the relation words
(PREDICATE_RULES: what the step's own evidence words say), stated here and in the printed header.

Split: K folds by template group (streams.template_of: the synthetic template, else the goal digest), every group held
out once; the model and the baselines are fitted on the other folds. Brier score and log-loss per target on all
held-out transitions; per group, the Brier difference (model - baseline) averaged over the three targets; the mean
difference over groups with a seeded 90 % bootstrap interval over groups (paired: same groups, same transitions). The
plain statement per baseline: the model beats it when the interval lies below 0, does worse when above 0, and does not
clearly differ otherwise.

Sources: synthetic episodes (streams.episodes, default) or `--db PATH` (a real individual's records, read from a
scratch copy). `python -m neuroscifi.acceptance.foresight.predictor_exp [--seed N] [--episodes N] [--db PATH]`.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
from pathlib import Path

import numpy as np

from ...foresight import predictor, relations
from ...foresight.estimate import brier, log_loss
from ...instance import store as instance_store
from . import streams
from .streams import LABEL, T0

FOLDS = 5
BOOTSTRAP = 2000
EPISODES = 900
BASELINES = ("persistence", "action_independent", "predicate")
EPS = predictor.EPS
PREDICATE_RULES = (
    "target_changed: likely when the cues hold information_gained or the choice repeats the write (its "
    "acknowledgement), unlikely when they hold stale",
    "contradiction_appeared: likely when the cues hold contradiction or stale",
    "goal_unresolved: unlikely when the cues hold information_gained, likely otherwise",
)


def _predicate(cues: relations.Cues, choice: str) -> dict:
    """The fixed rules of PREDICATE_RULES, as probabilities."""
    hi, lo = 1 - EPS, EPS
    changed = hi if "information_gained" in cues or choice in relations.REPEATING else lo if "stale" in cues else 0.5
    return {"target_changed": changed,
            "contradiction_appeared": hi if "contradiction" in cues or "stale" in cues else lo,
            "goal_unresolved": lo if "information_gained" in cues else hi}


def transitions(episodes) -> list:
    """predictor.Transition rows of grouped decision records (module docstring)."""
    rows = []
    for ep in episodes:
        before = {"target_changed": False, "contradiction_appeared": False, "goal_unresolved": True}
        for d in ep:
            status = streams.status_of(d)
            after = {t: t in d["observed"] for t in predictor.TARGETS} if status == "observed" else {}
            rows.append(predictor.Transition(d["cues"], d["chosen"], status, after, dict(before),
                                             _predicate(d["cues"], d["chosen"]), streams.template_of(d)))
            if status == "observed":
                before = after
    return rows


def _fold(group: str, seed: int) -> int:
    return int.from_bytes(hashlib.sha256(f"{seed}:{group}".encode()).digest()[:8], "big") % FOLDS


def evaluate(rows, *, seed: int = 0) -> dict:
    """The K-fold comparison of the module docstring: {"n", "groups", "excluded", "targets": {target: {name:
    {"brier", "log_loss"}}}, "paired": {baseline: {"mean", "lo", "hi", "statement"}}}."""
    observed = [r for r in rows if r.status == "observed"]
    excluded = {s: sum(1 for r in rows if r.status == s) for s in ("refused", "missing")}
    names = ("model",) + BASELINES
    forecasts = {n: {t: [] for t in predictor.TARGETS} for n in names}
    outcomes = {t: [] for t in predictor.TARGETS}
    per_group: dict = {}
    for k in range(FOLDS):
        train = [r for r in rows if _fold(r.group, seed) != k]
        test = [r for r in observed if _fold(r.group, seed) == k]
        if not test or not any(r.status == "observed" for r in train):
            continue
        fitted = predictor.fit(train, seed=seed)
        for r in test:
            got = {"model": predictor.predict(fitted, r.cues, r.choice)} | predictor.baselines(fitted, r)
            errors = per_group.setdefault(r.group, {n: [] for n in names})
            for n in names:
                errors[n].append(np.mean([(got[n][t] - float(r.after[t])) ** 2 for t in predictor.TARGETS]))
                for t in predictor.TARGETS:
                    forecasts[n][t].append(got[n][t])
            for t in predictor.TARGETS:
                outcomes[t].append(r.after[t])
    out = {"n": len(outcomes[predictor.TARGETS[0]]), "groups": len(per_group), "excluded": excluded, "targets": {},
           "paired": {}}
    if not out["n"]:
        return out
    for t in predictor.TARGETS:
        out["targets"][t] = {n: {"brier": brier(forecasts[n][t], outcomes[t]),
                                 "log_loss": log_loss(forecasts[n][t], outcomes[t])} for n in names}
    groups = sorted(per_group)
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(groups), size=(BOOTSTRAP, len(groups)))
    for b in BASELINES:
        diffs = np.array([np.mean(per_group[g]["model"]) - np.mean(per_group[g][b]) for g in groups])
        boot = diffs[picks].mean(axis=1)
        lo, hi = float(np.quantile(boot, 0.05)), float(np.quantile(boot, 0.95))
        statement = ("beats" if hi < 0 else "does worse than" if lo > 0 else "does not clearly differ from")
        out["paired"][b] = {"mean": float(diffs.mean()), "lo": lo, "hi": hi, "statement": statement}
    return out


def report(out: dict, source: str) -> str:
    lines = [f"Action-conditioned predictor against its baselines ({LABEL}; {source})",
             f"held-out transitions: {out['n']} observed (successful and unsuccessful) in {out['groups']} template "
             f"groups, {FOLDS} folds by group; excluded as their own classes: refused {out['excluded']['refused']}, "
             f"missing {out['excluded']['missing']}",
             "predicate baseline: fixed rules over the relation words (the records carry no predicate values): "
             + "; ".join(PREDICATE_RULES)]
    if not out["n"]:
        lines.append("no observed transition: nothing to compare")
        return "\n".join(lines)
    names = ("model",) + BASELINES
    head = ["target", "score"] + list(names)
    rows = [head]
    for t in predictor.TARGETS:
        for score in ("brier", "log_loss"):
            rows.append([t, score] + [f"{out['targets'][t][n][score]:.4f}" for n in names])
    widths = [max(len(r[i]) for r in rows) for i in range(len(head))]
    lines += ["  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip() for r in rows]
    lines.append("paired over template groups, model - baseline Brier (mean of the three targets), 90 % bootstrap "
                 "interval:")
    for b in BASELINES:
        p = out["paired"][b]
        lines.append(f"  {b}: {p['mean']:+.4f} [{p['lo']:+.4f}, {p['hi']:+.4f}]: on this data the action-conditioned "
                     f"model {p['statement']} the {b} baseline")
    return "\n".join(lines)


def synthetic(seed: int, n: int, work) -> list:
    """Synthetic episodes written into a scratch individual and read back as decision records."""
    path = Path(work) / f"episodes-{seed}.sqlite"
    if path.exists():
        path.unlink()
    db = instance_store.create(path, T0)
    try:
        for ep in streams.episodes(seed, n, scope_key=streams.scope("episodes")):
            streams.write(db, ep)
        return streams.read_episodes(db)
    finally:
        db.close()


def real(path, work) -> list:
    copy = streams.scratch_copy(path, Path(work) / "db")
    db = instance_store.connect(copy)
    try:
        return streams.read_episodes(db)
    finally:
        db.close()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.foresight.predictor_exp",
                                description="the action-conditioned predictor against its baselines (" + LABEL + ")")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--episodes", type=int, default=EPISODES)
    p.add_argument("--db", default=None, help="a real individual's file (read through a scratch copy)")
    p.add_argument("--work", default=None, help="scratch folder (default: a new temporary one)")
    args = p.parse_args(argv)
    work = Path(args.work or tempfile.mkdtemp(prefix="predictor-"))
    work.mkdir(parents=True, exist_ok=True)
    if args.db:
        episodes, source = real(args.db, work), f"a copy of {args.db}"
    else:
        episodes, source = synthetic(args.seed, args.episodes, work), f"synthetic episodes, seed {args.seed}"
    print(report(evaluate(transitions(episodes), seed=args.seed), source))
    return 0


if __name__ == "__main__":
    sys.exit(main())
