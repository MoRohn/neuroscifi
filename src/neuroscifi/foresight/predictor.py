"""An action-conditioned predictor of task-relevant relational change (PREDICTIVE spec 1.1; directive section 5.1).

From (cues, choice) it predicts three targets, the words of relations.EFFECTS: did the intended object change
(`target_changed`), did contradictory evidence appear (`contradiction_appeared`), does the goal remain unresolved
(`goal_unresolved`). The model is a logistic regression per target in NumPy: features are a bias, one indicator per
cue word, one per choice word and one per (cue, choice) pair (so a choice may matter differently under different
cues); fitted by full-batch gradient descent for a fixed number of iterations (ITERATIONS) at a fixed step (STEP) with
an L2 penalty (L2, the bias unpenalised) from a seeded small start: the same rows and seed give the same weights.

Baselines (the directive's three):
- `persistence`: the target as it stood before the step (`Transition.before`), held at 1 - EPS or EPS;
- `action_independent`: the same logistic model on the bias and cue indicators only, without the choice;
- `predicate`: the hand-authored predicate's value for the target, handed in as an input column
  (`Transition.predicate`, a probability or 0/1; a row without one gets the training base rate).

A transition's `status` is `observed` (a performed action whose result was observed, successful or not), `refused`
(the action was not performed) or `missing` (performed, result not observed). Refused and missing transitions are
separate classes: they are excluded from fitting and scoring and counted (`Fit.excluded`, `evaluate`'s
`excluded`), never taken as negatives.

`evaluate(rows, ...)` splits by group (a template group, a task, an episode family: rows of one group are all on one
side), fits on one side and reports Brier score and log-loss per target for the model and each baseline on the other,
with a plain verdict word per target: `action_helps` when the model beats the action-independent baseline by at least
MIN_GAIN in Brier score, else `no_action_effect` (the choice adds nothing a cue-only predictor lacks; on data where
action does not matter that is what it says).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib

import numpy as np

from . import relations
from .estimate import brier, log_loss

TARGETS = relations.EFFECTS
STATUSES = ("observed", "refused", "missing")
ITERATIONS = 400
STEP = 0.5
L2 = 0.01
EPS = 0.05
MIN_GAIN = 0.01
_CUES = relations.CUE_WORDS
_CHOICES = relations.CHOICES


@dataclass(frozen=True)
class Transition:
    """One step: the situation (Cues), the choice, its status, the targets observed after it ({target: bool}; empty
    unless observed), the targets as they stood before it (for persistence), the hand-authored predicate's values
    ({target: probability}), and the group it belongs to (the unit of the held-out split)."""
    cues: relations.Cues
    choice: str
    status: str = "observed"
    after: dict = field(default_factory=dict)
    before: dict = field(default_factory=dict)
    predicate: dict = field(default_factory=dict)
    group: str = ""

    def __post_init__(self):
        if not isinstance(self.cues, relations.Cues):
            raise ValueError("cues are a Cues value")
        relations.check_word(self.choice, _CHOICES, "choice")
        relations.check_word(self.status, STATUSES, "status")
        if self.status == "observed" and set(self.after) != set(TARGETS):
            raise ValueError("an observed transition gives every target")
        if self.status != "observed" and self.after:
            raise ValueError("a refused or missing transition has no observed targets")


def features(cues: relations.Cues, choice: str | None) -> np.ndarray:
    """The feature row of (cues, choice): bias, cue indicators, then (with a choice) choice and cue x choice
    indicators."""
    c = np.array([1.0 if w in cues.words else 0.0 for w in _CUES])
    if choice is None:
        return np.concatenate(([1.0], c))
    a = np.array([1.0 if w == choice else 0.0 for w in _CHOICES])
    return np.concatenate(([1.0], c, a, np.outer(c, a).ravel()))


def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def _fit_logistic(x, y, seed):
    rng = np.random.default_rng(seed)
    w = rng.normal(0.0, 0.01, x.shape[1])
    penalty = np.full(x.shape[1], L2)
    penalty[0] = 0.0
    for _ in range(ITERATIONS):
        p = _sigmoid(x @ w)
        w = w - STEP * (x.T @ (p - y) / len(y) + penalty * w)
    return w


@dataclass(frozen=True)
class Fit:
    """Fitted weights per target for the model (`model`) and the action-independent baseline (`independent`), the
    base rate per target, and the excluded transitions by status."""
    model: dict
    independent: dict
    base_rate: dict
    excluded: dict
    n: int


def fit(rows, *, seed: int = 0) -> Fit:
    """Fit the model and the action-independent baseline on the observed transitions of `rows`."""
    rows = list(rows)
    used = [r for r in rows if r.status == "observed"]
    excluded = {s: sum(1 for r in rows if r.status == s) for s in ("refused", "missing")}
    if not used:
        raise ValueError("no observed transition to fit")
    x = np.array([features(r.cues, r.choice) for r in used])
    xi = np.array([features(r.cues, None) for r in used])
    model, independent, base = {}, {}, {}
    for i, target in enumerate(TARGETS):
        y = np.array([1.0 if r.after[target] else 0.0 for r in used])
        model[target] = _fit_logistic(x, y, seed + i)
        independent[target] = _fit_logistic(xi, y, seed + 100 + i)
        base[target] = float(y.mean())
    return Fit(model, independent, base, excluded, len(used))


def predict(fitted: Fit, cues: relations.Cues, choice: str) -> dict:
    """{target: probability} of the model for (cues, choice)."""
    relations.check_word(choice, _CHOICES, "choice")
    x = features(cues, choice)
    return {t: float(_sigmoid(x @ fitted.model[t])) for t in TARGETS}


def baselines(fitted: Fit, row: Transition) -> dict:
    """{baseline: {target: probability}} for one transition: persistence, action_independent, predicate."""
    xi = features(row.cues, None)
    return {
        "persistence": {t: 1 - EPS if row.before.get(t) else EPS for t in TARGETS},
        "action_independent": {t: float(_sigmoid(xi @ fitted.independent[t])) for t in TARGETS},
        "predicate": {t: float(row.predicate[t]) if t in row.predicate else fitted.base_rate[t] for t in TARGETS},
    }


def split_by_group(rows, *, test_share: float = 0.3, seed: int = 0) -> tuple:
    """(train, test): whole groups to each side, the test side the groups whose seeded digest falls below
    `test_share` (deterministic, independent of the order of `rows`)."""
    train, test = [], []
    for r in rows:
        digest = hashlib.sha256(f"{seed}:{r.group}".encode()).digest()
        (test if int.from_bytes(digest[:8], "big") / 2 ** 64 < test_share else train).append(r)
    return train, test


def evaluate(rows, *, test_share: float = 0.3, seed: int = 0, train=None, test=None) -> dict:
    """Brier score and log-loss per target for the model and the three baselines on held-out groups (module
    docstring). `train`/`test` given: that split instead of split_by_group. Returns {"n_train", "n_test", "excluded":
    {"train": {...}, "test": {...}}, "targets": {target: {"model"|baseline: {"brier", "log_loss"}, "verdict"}}}."""
    if train is None or test is None:
        train, test = split_by_group(list(rows), test_share=test_share, seed=seed)
    fitted = fit(train, seed=seed)
    scored = [r for r in test if r.status == "observed"]
    if not scored:
        raise ValueError("no observed transition held out")
    forecasts = {name: {t: [] for t in TARGETS} for name in ("model", "persistence", "action_independent",
                                                              "predicate")}
    outcomes = {t: [] for t in TARGETS}
    for r in scored:
        model = predict(fitted, r.cues, r.choice)
        others = baselines(fitted, r)
        for t in TARGETS:
            outcomes[t].append(bool(r.after[t]))
            forecasts["model"][t].append(model[t])
            for name, values in others.items():
                forecasts[name][t].append(values[t])
    targets = {}
    for t in TARGETS:
        figures = {name: {"brier": brier(f[t], outcomes[t]), "log_loss": log_loss(f[t], outcomes[t])}
                   for name, f in forecasts.items()}
        gain = figures["action_independent"]["brier"] - figures["model"]["brier"]
        figures["verdict"] = "action_helps" if gain >= MIN_GAIN else "no_action_effect"
        targets[t] = figures
    return {"n_train": fitted.n, "n_test": len(scored),
            "excluded": {"train": fitted.excluded,
                         "test": {s: sum(1 for r in test if r.status == s) for s in ("refused", "missing")}},
            "targets": targets}
