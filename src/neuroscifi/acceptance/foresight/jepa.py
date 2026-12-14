"""A small joint-embedding predictive experiment on decision episodes (PREDICTIVE lane learn, item 6; directive 5.2).
NumPy only, experiment only: no product module reads anything here. Development only: every figure is labelled
"development, exploratory, not evidence".

What is implemented, exactly. This is NOT H-JEPA: there is no learned hierarchy, no higher level that consumes a lower
level's representations across a longer horizon. It is one level of joint-embedding prediction, run twice with
separate weights for two targets:
- the context: the relational state of the step (cue indicators of the decision record and the effects observed at
  the step before: 12 numbers) and the recent choice history (the last HISTORY choices, one-hot);
- the context encoder: a state encoder s(x) = tanh(Ws x + bs) and a history encoder h(y) = tanh(Wh y + bh), both of
  width DIM;
- the withheld future observation, encoded by a separate target encoder: the EMA (rate EMA) copy of the state encoder,
  s_ema(x'), detached (no gradient reaches it; it follows the online state encoder's weights);
- the predictor: from [s(x), h(y), the action one-hot] through one tanh layer of width HIDDEN to a vector of width DIM,
  trained by Adam on the mean squared distance to s_ema(x');
- two targets, two models: `step` (x' = the next relational state: the next record's cues and the effects observed
  after this step) and `subgoal` (x' = the end-of-episode state: no cue, the effects observed after the last step,
  so whether the goal was left unresolved).

What is reported, per target, on held-out template groups (30 % of the groups, by a seeded digest): the standard
deviation of the target representation per dimension, its effective rank (exp of the entropy of the normalised
singular values of the centred matrix; DIM at most), a collapse check (any dimension's deviation below COLLAPSE_STD or
an effective rank below COLLAPSE_RANK), the prediction error relative to predicting the mean target representation
(1 - R^2), the error with the true actions against the actions permuted among the rows (sensitivity to shuffled
actions), and usefulness for decisions: a logistic probe for the decision-relevant target (the goal still unresolved
after the step) on the predicted representation, against the same probe on the raw cues and on the raw cues with the
action, each scored by Brier score on the held-out rows.

Seeded and deterministic (the same seed gives the same figures); about a few seconds on a CPU at the defaults.
`python -m neuroscifi.acceptance.foresight.jepa [--seed N] [--episodes N] [--db PATH]`.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
from pathlib import Path

import numpy as np

from ...foresight import relations
from . import predictor_exp, streams
from .streams import LABEL

DIM = 6
HIDDEN = 24
HISTORY = 3
EMA = 0.99
STEPS = 1500
RATE = 0.01
TEST_SHARE = 0.3
COLLAPSE_STD = 0.01
COLLAPSE_RANK = 1.5
PROBE_STEPS = 800
CUES = relations.CUE_WORDS
CHOICES = relations.CHOICES
EFFECTS = relations.EFFECTS
HEADER = ("Joint-embedding prediction on decision episodes: one level, an EMA target encoder, separate step and "
          "subgoal targets. This is not H-JEPA: no learned hierarchy consumes lower-level representations")


def _cue_vector(cues) -> np.ndarray:
    return np.array([1.0 if w in cues.words else 0.0 for w in CUES])


def _effects(observed) -> np.ndarray:
    return np.array([1.0 if e in (observed or ()) else 0.0 for e in EFFECTS])


def _one_hot(choice) -> np.ndarray:
    return np.array([1.0 if c == choice else 0.0 for c in CHOICES])


def rows(episodes) -> dict:
    """The arrays of the module docstring from grouped decision records: x (state), y (history), a (action), the step
    target, the subgoal target, the probe target (goal unresolved after the step) and the group of each row. Only
    steps whose result was observed are rows (refused and missing steps stay in the history)."""
    xs, ys, acts, steps, ends, probe, groups = [], [], [], [], [], [], []
    for ep in episodes:
        seen = [d for d in ep if streams.status_of(d) == "observed"]
        if not seen:
            continue
        end = np.concatenate((np.zeros(len(CUES)), _effects(seen[-1]["observed"])))
        before = np.zeros(len(EFFECTS))
        history = []
        for i, d in enumerate(ep):
            if streams.status_of(d) == "observed":
                nxt = ep[i + 1]["cues"] if i + 1 < len(ep) else relations.Cues()
                xs.append(np.concatenate((_cue_vector(d["cues"]), before)))
                pad = [np.zeros(len(CHOICES))] * (HISTORY - len(history[-HISTORY:]))
                ys.append(np.concatenate(pad + [_one_hot(c) for c in history[-HISTORY:]]))
                acts.append(_one_hot(d["chosen"]))
                steps.append(np.concatenate((_cue_vector(nxt), _effects(d["observed"]))))
                ends.append(end)
                probe.append(1.0 if "goal_unresolved" in d["observed"] else 0.0)
                groups.append(streams.template_of(d))
                before = _effects(d["observed"])
            history.append(d["chosen"])
    return {k: np.array(v) for k, v in (("x", xs), ("y", ys), ("a", acts), ("step", steps), ("subgoal", ends),
                                        ("probe", probe))} | {"group": groups}


def _split(groups, seed):
    test = np.array([int.from_bytes(hashlib.sha256(f"{seed}:{g}".encode()).digest()[:8], "big") / 2 ** 64 < TEST_SHARE
                     for g in groups])
    return ~test, test


class _Adam:
    def __init__(self, params, rate):
        self.rate, self.t = rate, 0
        self.m = {k: np.zeros_like(v) for k, v in params.items()}
        self.v = {k: np.zeros_like(v) for k, v in params.items()}

    def step(self, params, grads):
        self.t += 1
        for k in params:
            self.m[k] = 0.9 * self.m[k] + 0.1 * grads[k]
            self.v[k] = 0.999 * self.v[k] + 0.001 * grads[k] ** 2
            m, v = self.m[k] / (1 - 0.9 ** self.t), self.v[k] / (1 - 0.999 ** self.t)
            params[k] -= self.rate * m / (np.sqrt(v) + 1e-8)


class Model:
    """The encoders, the EMA target encoder and the predictor of the module docstring."""

    def __init__(self, seed: int, nx: int, ny: int, na: int):
        rng = np.random.default_rng(seed)
        self.p = {"Ws": rng.normal(0, 1 / np.sqrt(nx), (nx, DIM)), "bs": np.zeros(DIM),
                  "Wh": rng.normal(0, 1 / np.sqrt(ny), (ny, DIM)), "bh": np.zeros(DIM),
                  "W1": rng.normal(0, 1 / np.sqrt(2 * DIM + na), (2 * DIM + na, HIDDEN)), "b1": np.zeros(HIDDEN),
                  "W2": rng.normal(0, 1 / np.sqrt(HIDDEN), (HIDDEN, DIM)), "b2": np.zeros(DIM)}
        self.ema = {"Ws": self.p["Ws"].copy(), "bs": self.p["bs"].copy()}

    def target(self, x):
        return np.tanh(x @ self.ema["Ws"] + self.ema["bs"])

    def forward(self, x, y, a):
        s = np.tanh(x @ self.p["Ws"] + self.p["bs"])
        h = np.tanh(y @ self.p["Wh"] + self.p["bh"])
        u = np.concatenate((s, h, a), axis=1)
        q = np.tanh(u @ self.p["W1"] + self.p["b1"])
        return (s, h, u, q), q @ self.p["W2"] + self.p["b2"]

    def train(self, x, y, a, x_next, steps=STEPS):
        adam = _Adam(self.p, RATE)
        n = len(x)
        for _ in range(steps):
            (s, h, u, q), z = self.forward(x, y, a)
            dz = 2 * (z - self.target(x_next)) / n               # the target is detached: no gradient into it
            g = {"W2": q.T @ dz, "b2": dz.sum(0)}
            dpre1 = (dz @ self.p["W2"].T) * (1 - q ** 2)
            g |= {"W1": u.T @ dpre1, "b1": dpre1.sum(0)}
            du = dpre1 @ self.p["W1"].T
            ds, dh = du[:, :DIM] * (1 - s ** 2), du[:, DIM:2 * DIM] * (1 - h ** 2)
            g |= {"Ws": x.T @ ds, "bs": ds.sum(0), "Wh": y.T @ dh, "bh": dh.sum(0)}
            adam.step(self.p, g)
            for k in self.ema:
                self.ema[k] = EMA * self.ema[k] + (1 - EMA) * self.p[k]

    def predict(self, x, y, a):
        return self.forward(x, y, a)[1]


def effective_rank(z) -> float:
    centred = z - z.mean(axis=0)
    sv = np.linalg.svd(centred, compute_uv=False)
    if sv.sum() <= 1e-9 * len(z):                           # no spread at all (rounding noise only)
        return 0.0
    p = sv / sv.sum()
    p = p[p > 0]
    return float(np.exp(-(p * np.log(p)).sum()))


def _probe(train_x, train_y, test_x, test_y, seed) -> float:
    """A logistic probe (bias included, L2 0.01, gradient descent) fitted on train, its Brier score on test."""
    rng = np.random.default_rng(seed)
    xa = np.hstack((np.ones((len(train_x), 1)), train_x))
    xb = np.hstack((np.ones((len(test_x), 1)), test_x))
    w = rng.normal(0, 0.01, xa.shape[1])
    for _ in range(PROBE_STEPS):
        p = 1 / (1 + np.exp(-np.clip(xa @ w, -30, 30)))
        w -= 0.5 * (xa.T @ (p - train_y) / len(train_y) + 0.01 * np.r_[0.0, w[1:]])
    p = 1 / (1 + np.exp(-np.clip(xb @ w, -30, 30)))
    return float(np.mean((p - test_y) ** 2))


def run(data: dict, *, seed: int = 0, steps: int = STEPS) -> dict:
    """Train and report both targets (module docstring)."""
    train, test = _split(data["group"], seed)
    out = {"rows": len(data["x"]), "train": int(train.sum()), "test": int(test.sum()), "targets": {}}
    if not train.any() or not test.any():
        return out
    rng = np.random.default_rng(seed + 7)
    shuffled = rng.permutation(int(test.sum()))
    x, y, a = data["x"], data["y"], data["a"]
    for i, which in enumerate(("step", "subgoal")):
        model = Model(seed * 10 + i, x.shape[1], y.shape[1], a.shape[1])
        model.train(x[train], y[train], a[train], data[which][train], steps)
        target = model.target(data[which][test])
        z = model.predict(x[test], y[test], a[test])
        z_shuffled = model.predict(x[test], y[test], a[test][shuffled])
        spread = float(np.mean((target - target.mean(axis=0)) ** 2))
        err = float(np.mean((z - target) ** 2))
        err_shuffled = float(np.mean((z_shuffled - target) ** 2))
        std = target.std(axis=0)
        rank = effective_rank(target)
        z_train = model.predict(x[train], y[train], a[train])
        raw_train = np.hstack((x[train][:, :len(CUES)], a[train]))
        raw_test = np.hstack((x[test][:, :len(CUES)], a[test]))
        py, ty = data["probe"][train], data["probe"][test]
        out["targets"][which] = {
            "std": [round(float(v), 4) for v in std], "effective_rank": round(rank, 3),
            "collapsed": bool(std.min() < COLLAPSE_STD or rank < COLLAPSE_RANK),
            "relative_error": round(err / spread, 4) if spread > 0 else None,
            "error": round(err, 5), "error_shuffled": round(err_shuffled, 5),
            "shuffle_ratio": round(err_shuffled / err, 3) if err > 0 else None,
            "probe_predicted": round(_probe(z_train, py, z, ty, seed), 4),
            "probe_cues": round(_probe(x[train][:, :len(CUES)], py, x[test][:, :len(CUES)], ty, seed), 4),
            "probe_cues_action": round(_probe(raw_train, py, raw_test, ty, seed), 4)}
    return out


def report(out: dict, source: str) -> str:
    lines = [f"{HEADER} ({LABEL}; {source})",
             f"rows: {out['rows']} observed steps; train {out['train']}, held out {out['test']} (by template group)"]
    if not out["targets"]:
        lines.append("not enough rows on both sides of the split: nothing to report")
        return "\n".join(lines)
    head = ["target", "std per dimension", "eff. rank", "collapsed", "1-R2", "error", "shuffled", "ratio",
            "probe on z", "probe cues", "probe cues+action"]
    table = [head]
    for which, t in out["targets"].items():
        table.append([which, " ".join(f"{v:.3f}" for v in t["std"]), f"{t['effective_rank']:.2f}",
                      "yes" if t["collapsed"] else "no", str(t["relative_error"]), f"{t['error']:.5f}",
                      f"{t['error_shuffled']:.5f}", str(t["shuffle_ratio"]), f"{t['probe_predicted']:.4f}",
                      f"{t['probe_cues']:.4f}", f"{t['probe_cues_action']:.4f}"])
    widths = [max(len(r[i]) for r in table) for i in range(len(head))]
    lines += ["  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip() for r in table]
    lines.append("std: of the target representation per dimension; eff. rank of at most " + str(DIM) + "; error: "
                 "mean squared distance to the target representation, with the true actions and with the actions "
                 "permuted among rows (ratio above 1: the prediction uses the action); probes: Brier score of a "
                 "logistic probe for the goal still unresolved after the step (lower is closer)")
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.foresight.jepa",
                                description=HEADER + " (" + LABEL + ")")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--episodes", type=int, default=predictor_exp.EPISODES)
    p.add_argument("--steps", type=int, default=STEPS)
    p.add_argument("--db", default=None, help="a real individual's file (read through a scratch copy)")
    p.add_argument("--work", default=None, help="scratch folder (default: a new temporary one)")
    args = p.parse_args(argv)
    work = Path(args.work or tempfile.mkdtemp(prefix="jepa-"))
    work.mkdir(parents=True, exist_ok=True)
    if args.db:
        episodes, source = predictor_exp.real(args.db, work), f"a copy of {args.db}"
    else:
        episodes, source = predictor_exp.synthetic(args.seed, args.episodes, work), \
            f"synthetic episodes, seed {args.seed}"
    print(report(run(rows(episodes), seed=args.seed, steps=args.steps), source))
    return 0


if __name__ == "__main__":
    sys.exit(main())
