"""The adapter's run inside the training container: train, save, bind, reload, select, roll back (spec section 9).

    python3 -m neuroscifi.learning.adapter.train --stage train  --material M --model DIR --scratch DIR
    python3 -m neuroscifi.learning.adapter.train --stage reload --model DIR --scratch DIR

Started by learning/adapter/runner.py in a throwaway container (no network, its own memory limit, the repository's
source and the model mounted read-only, one writable scratch folder). Each stage writes record-<stage>.json in the
scratch folder; the runner merges them into docs/quality/evidence/learning_adapter_run.json. The material is the
decisions of practice_states.py, made outside the container and passed in as one JSON file: generated practice only,
never a row of anybody's individual, never the answer model.

Stage `train`, in this order, each part stopping at once when the stop file (STOP in the scratch folder) appears or
the stage's time is up (the parts not reached are recorded as not run):

 1. The base model's four action logits on the fixed probe decisions (kept, for rollback and reload).
 2. The first measurement, before any training: is the model with the feedback line better than itself without, on
    the held-out decisions? The student (no feedback) samples an action from its allowed actions; the same model
    with that action's verified outcome in its context (render.FEEDBACK) chooses again. Both choices are scored by
    the expected reward of the known state (practice_states.expected), paired. The teacher is "better" when the
    paired difference's 95 % interval lies above zero. If it is not, the result is "nothing to distil" and
    self-distillation is not trained.
 3. `supervised`: cross-entropy, over the allowed action tokens, to the best action by practice reward.
 4. `self_distillation` (only when 2 found the teacher better), the faithful form: the student samples an action
    token; the SAME weights with the feedback line in context re-score the allowed action tokens (no gradient); the
    target is that teacher anchored to the initial model by the trust-region interpolation of TRSD,
    q proportional to teacher^w * initial^(1-w), w = min(1, sqrt(2 C / s)), s the variance under the initial model of
    log(teacher / initial), so that KL(q || initial) stays within the divergence budget C; the loss is SDPO's
    KL(student || q) over the allowed action tokens (at most four: this is the top-K of the paper with K the action
    set, not the full vocabulary).
 5. `test_time_rl`: policy gradient (REINFORCE, the batch's mean as baseline) on the realised practice reward, in ONE
    environment (practice_states.ENVIRONMENT), measured on that environment's held-out episodes, then discarded
    (the adapter is detached and never saved).
 6. From the base each round against continuing from the last adapter, three rounds of new decisions (each round
    from other regions, practice_states.ROUND_REGIONS), supervised, the same steps per round: `from_base` trains a
    fresh adapter on all rounds so far, `continue` trains the last adapter on the new round only.
 7. Binding: a scratch individual (store.create in the scratch folder, learning set to propose with the adapter
    allowed) gets one decision, a planted gap on it, an experiment row per trained form (labelled by its execution
    word), and a candidate of destination `adapter` per saved version (the supervised adapter and the last
    `continue` adapter), each judged by its held-out gain (eligible when the paired gain's lower bound is above
    zero). The harness's simulated owner adopts the supervised one (record.activate with HARNESS_OWNER: a level-4
    ledger row); the owner's adoption of the other is tried and its refusal recorded.

Stage `reload`, a fresh process (a new container), on the same scratch folder: the base model's logits again
(compared with stage 1's); binding.select() picks the active version, loaded into the base model, its logits
compared with the trained ones (within RELOAD_TOLERANCE); the other version made active picks the other file; a
candidate naming a wrong sha256, and one naming a wrong base model, are refused; the owner's adoption is refused;
the rollback (record.rollback) leaves no adapter in force, and the model with the adapter detached gives the base
logits exactly; with the setting `adapter` off nothing is selected.

Scores: accuracy (the chosen allowed action is the best one; Wilson 95 % interval) and mean expected reward of the
chosen action (normal 95 % interval), n decisions; differences are paired, per decision. A result of no gain is a
result and is recorded as it is.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import sys
import time
from pathlib import Path

import numpy as np

from . import binding, lora, render

STAGES = ("train", "reload")
SETTINGS = {"rank": 8, "alpha": 16.0, "lr": 5e-4, "batch": 16, "eval_batch": 50, "divergence_budget": 0.1,
            "steps": {"supervised": 160, "self_distillation": 160, "test_time_rl": 60, "round": 60}, "seed": 7}
RELOAD_TOLERANCE = 1e-5
NOTE = ("The feedback line states the generator's hidden outcome (whether the mapping had changed), which the student "
        "cannot see; test_time_rl was run although the first measurement said nothing to distil, because it uses no "
        "teacher, and its adapter was discarded.")
T0 = 1_800_000_000.0           # the scratch individual's clock (the harness's own; nothing reads a real clock)
MASKED = -1e4


class Stopped(Exception):
    """The stop file appeared or the stage's time ran out."""


class Run:
    """The model, its tokenizer, the four action token ids, and the stage's limits."""

    def __init__(self, model_dir: Path, scratch: Path, max_seconds: float, device: str | None = None):
        self.torch = lora.torch_module()
        torch = self.torch
        self.started = time.monotonic()
        self.max_seconds, self.scratch, self.model_dir = max_seconds, scratch, model_dir
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        torch.manual_seed(SETTINGS["seed"])
        torch.use_deterministic_algorithms(True, warn_only=True)
        loaded = time.monotonic()
        self.model, self.tok = lora.load_base(model_dir, self.device)
        self.load_seconds = time.monotonic() - loaded
        self.ids = [render.TOKENS[a][1] for a in render.ACTIONS]
        self.head = self.model.lm_head.weight[self.ids].detach().clone()         # the four rows of the output layer
        self.generator = torch.Generator(device="cpu").manual_seed(SETTINGS["seed"])

    def check(self):
        if (self.scratch / "STOP").exists():
            raise Stopped("the stop file appeared")
        if time.monotonic() - self.started > self.max_seconds:
            raise Stopped(f"the stage's {self.max_seconds:g} s were up")

    def logits(self, texts, grad=False):
        """The four action logits (float32, in render.ACTIONS' order) at the last position of each text."""
        torch = self.torch
        enc = self.tok(list(texts), return_tensors="pt", padding=True).to(self.device)
        mask = enc["attention_mask"]
        with torch.set_grad_enabled(grad):
            out = self.model.model(input_ids=enc["input_ids"], attention_mask=mask,
                                   position_ids=(mask.cumsum(-1) - 1).clamp(min=0))
            hidden = out.last_hidden_state[:, -1]
            return (hidden @ self.head.t()).float()

    def masked(self, logits, states):
        torch = self.torch
        allow = torch.tensor([[a in render.allowed(s) for a in render.ACTIONS] for s in states], device=logits.device)
        return logits.masked_fill(~allow, MASKED), allow

    def all_logits(self, states, feedback=None):
        out = []
        size = SETTINGS["eval_batch"]
        for i in range(0, len(states), size):
            part = states[i:i + size]
            texts = [render.render(s, None if feedback is None else feedback[i + j]) for j, s in enumerate(part)]
            out.append(self.logits(texts))
        return self.torch.cat(out)


# ---- scores -------------------------------------------------------------------------------------------------------

def wilson(k: int, n: int) -> dict:
    if n == 0:
        return {"n": 0}
    z, p = 1.96, k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return {"n": n, "value": p, "low": centre - half, "high": centre + half}


def mean_interval(values) -> dict:
    v = np.asarray(values, dtype=float)
    n = len(v)
    if n == 0:
        return {"n": 0}
    sd = float(v.std(ddof=1)) if n > 1 else 0.0
    half = 1.96 * sd / math.sqrt(n)
    return {"n": n, "value": float(v.mean()), "low": float(v.mean()) - half, "high": float(v.mean()) + half}


def choices(run: Run, states, logits) -> list:
    masked, _ = run.masked(logits, states)
    return [render.ACTIONS[i] for i in masked.argmax(-1).tolist()]


def score(states, chosen) -> dict:
    right = [c == s["best"] for s, c in zip(states, chosen)]
    reward = [s["expected"][c] for s, c in zip(states, chosen)]
    counts = {a: chosen.count(a) for a in render.ACTIONS}
    return {"accuracy": wilson(sum(right), len(right)), "reward": mean_interval(reward), "chosen": counts,
            "_reward": reward, "_right": right}


def public(result: dict) -> dict:
    return {k: v for k, v in result.items() if not k.startswith("_")}


def paired(after: dict, before: dict) -> dict:
    return {"reward": mean_interval(np.asarray(after["_reward"]) - np.asarray(before["_reward"])),
            "accuracy": mean_interval(np.asarray(after["_right"], float) - np.asarray(before["_right"], float))}


def evaluate(run: Run, states) -> dict:
    return score(states, choices(run, states, run.all_logits(states)))


# ---- the forms ----------------------------------------------------------------------------------------------------

def sample(run: Run, logits, states):
    torch = run.torch
    masked, _ = run.masked(logits.detach(), states)
    picks = torch.multinomial(torch.softmax(masked, -1).cpu(), 1, generator=run.generator).squeeze(-1)
    return [render.ACTIONS[i] for i in picks.tolist()]


def feedback_for(states, actions) -> list:
    return [render.feedback_line(a, s["realised"][a], s["changed"]) for s, a in zip(states, actions)]


def first_measurement(run: Run, states) -> dict:
    """Is the model with the feedback line better than itself without, on held-out decisions (paired)?"""
    plain = run.all_logits(states)
    student = choices(run, states, plain)
    sampled = []
    size = SETTINGS["eval_batch"]
    for i in range(0, len(states), size):
        sampled += sample(run, plain[i:i + size], states[i:i + size])
    teacher = choices(run, states, run.all_logits(states, feedback_for(states, sampled)))
    without, with_ = score(states, student), score(states, teacher)
    diff = paired(with_, without)
    better = diff["reward"]["low"] > 0
    return {"without_feedback": public(without), "with_feedback": public(with_), "difference": diff,
            "teacher_better": better, "result": "teacher better: distil" if better else "nothing to distil",
            "accuracy_difference": diff["accuracy"],
            "rule": "the teacher is better when the paired reward difference's 95 % interval lies above zero",
            "feedback_from": "the student's own sampled action and that episode's verified outcome", "note": NOTE}


def _batches(rng, n, steps):
    size = SETTINGS["batch"]
    for _ in range(steps):
        yield rng.choice(n, size=min(size, n), replace=False)


def _optimizer(run: Run):
    return run.torch.optim.Adam(lora.parameters(run.model), lr=SETTINGS["lr"])


def train_supervised(run: Run, states, steps: int, seed: int) -> dict:
    torch = run.torch
    opt, rng, losses = _optimizer(run), np.random.default_rng(seed), []
    targets = {a: i for i, a in enumerate(render.ACTIONS)}
    for idx in _batches(rng, len(states), steps):
        run.check()
        part = [states[i] for i in idx]
        logits, _ = run.masked(run.logits([render.render(s) for s in part], grad=True), part)
        loss = torch.nn.functional.cross_entropy(
            logits, torch.tensor([targets[s["best"]] for s in part], device=logits.device))
        opt.zero_grad()
        loss.backward()
        opt.step()
        losses.append(loss.item())
    return {"steps": len(losses), "loss_first": losses[0], "loss_last": float(np.mean(losses[-10:]))}


def train_self_distillation(run: Run, states, steps: int, seed: int) -> dict:
    torch = run.torch
    opt, rng = _optimizer(run), np.random.default_rng(seed)
    budget = SETTINGS["divergence_budget"]
    losses, weights, kls = [], [], []
    for idx in _batches(rng, len(states), steps):
        run.check()
        part = [states[i] for i in idx]
        student, allow = run.masked(run.logits([render.render(s) for s in part], grad=True), part)
        actions = sample(run, student, part)
        with torch.no_grad():
            teacher, _ = run.masked(run.logits([render.render(s, f) for s, f in zip(part, feedback_for(part, actions))]),
                                    part)
            with lora.disabled(run.model):
                initial, _ = run.masked(run.logits([render.render(s) for s in part]), part)
            log_t, log_0 = torch.log_softmax(teacher, -1), torch.log_softmax(initial, -1)
            p0 = log_0.exp()
            gap = torch.where(allow, log_t - log_0, torch.zeros_like(log_t))
            centre = (p0 * gap).sum(-1, keepdim=True)
            spread = (p0 * (gap - centre) ** 2).sum(-1, keepdim=True)
            w = torch.clamp(torch.sqrt(2 * budget / spread.clamp(min=1e-12)), max=1.0)
            log_q = torch.log_softmax(torch.where(allow, w * log_t + (1 - w) * log_0, torch.full_like(log_t, MASKED)),
                                      -1)
            kls.append(float(torch.where(allow, log_q.exp() * (log_q - log_0), torch.zeros_like(log_q)).sum(-1).mean()))
            weights.append(float(w.mean()))
        log_s = torch.log_softmax(student, -1)
        loss = torch.where(allow, log_s.exp() * (log_s - log_q), torch.zeros_like(log_s)).sum(-1).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
        losses.append(loss.item())
    return {"steps": len(losses), "loss_first": losses[0], "loss_last": float(np.mean(losses[-10:])),
            "teacher_weight_mean": float(np.mean(weights)), "target_divergence_from_initial_mean": float(np.mean(kls)),
            "divergence_budget": budget, "kl": "KL(student || target) over the allowed action tokens"}


def train_test_time_rl(run: Run, states, steps: int, seed: int) -> dict:
    torch = run.torch
    opt, rng, rewards = _optimizer(run), np.random.default_rng(seed), []
    for idx in _batches(rng, len(states), steps):
        run.check()
        part = [states[i] for i in idx]
        logits, _ = run.masked(run.logits([render.render(s) for s in part], grad=True), part)
        actions = sample(run, logits, part)
        got = torch.tensor([s["realised"][a] for s, a in zip(part, actions)], device=logits.device)
        chosen = torch.tensor([render.ACTIONS.index(a) for a in actions], device=logits.device)
        log_p = torch.log_softmax(logits, -1).gather(1, chosen[:, None]).squeeze(1)
        loss = -((got - got.mean()) * log_p).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
        rewards.append(float(got.mean()))
    return {"steps": len(rewards), "sampled_reward_first": rewards[0],
            "sampled_reward_last": float(np.mean(rewards[-10:]))}


def divergence(run: Run, states, base_logits) -> float:
    """Mean KL(adapter policy || base policy) over the allowed actions of `states`."""
    torch = run.torch
    with torch.no_grad():
        now, allow = run.masked(run.all_logits(states), states)
        base, _ = run.masked(base_logits, states)
        a, b = torch.log_softmax(now, -1), torch.log_softmax(base, -1)
        return float(torch.where(allow, a.exp() * (a - b), torch.zeros_like(a)).sum(-1).mean())


# ---- stages -------------------------------------------------------------------------------------------------------

def _save_logits(path: Path, logits) -> None:
    path.write_text(json.dumps(logits.detach().cpu().double().tolist()))


def _max_diff(a, b) -> float:
    return float(np.max(np.abs(np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64))))


def _memory(run: Run) -> dict:
    out = {}
    for name in ("memory.peak", "memory.max"):
        p = Path("/sys/fs/cgroup") / name
        if p.exists():
            text = p.read_text().strip()
            out[name.replace(".", "_")] = int(text) if text.isdigit() else text
    if run.device == "cuda":
        out["cuda_max_allocated"] = int(run.torch.cuda.max_memory_allocated())
        out["cuda_max_reserved"] = int(run.torch.cuda.max_memory_reserved())
    return out


def _versions(run: Run) -> dict:
    import safetensors
    import transformers
    torch = run.torch
    return {"python": platform.python_version(), "torch": torch.__version__, "transformers": transformers.__version__,
            "safetensors": safetensors.__version__, "numpy": np.__version__, "device": run.device,
            "device_name": torch.cuda.get_device_name(0) if run.device == "cuda" else platform.machine()}


def _single_tokens(tok) -> dict:
    out = {}
    for action, (text, token) in render.TOKENS.items():
        out[action] = {"text": text, "ids": tok.encode(text, add_special_tokens=False), "expected": token}
    return out


def _metadata(base_sha: str, form: str) -> dict:
    return {"base_sha256": base_sha, "template_digest": render.template_digest(), "form": form,
            "material": "learning.adapter.practice_states"}


def _individual(path: Path):
    from ...instance import evidence, executive, store
    from .. import config, record
    if path.exists():
        path.unlink()
    db = store.create(path, T0)
    config.save(db, config.LearningConfig(mode="propose", adapter=True), T0, by="harness")
    evidence.start_epoch(db, "practice", T0)
    for i in range(4):
        evidence.observe(db, {"id": f"practice-{i}", "epoch": "practice", "channel": "camera", "action": i % 2,
                              "bit": i % 2, "root": "panel"}, T0 + 1 + i)
    executive.decide(db, "practice", T0 + 10, record=True)
    decision = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
    gap = record.open_gap(db, stratum="d.camera", cause="poor_decision", now=T0 + 20, origin="planted",
                          refs=[("decision", decision)],
                          boundary={"state_version": 1, "horizon": 0, "settled": 0, "wrong": 0})
    return db, gap


def _experiment(db, gap, form, kind, steps, seconds, gain, *, ran=True, now=T0 + 30):
    from .. import record
    eid = record.add_experiment(db, gap, kind=kind, execution=form, design={"seed": SETTINGS["seed"]},
                                verifier="verify-v1", budget={"steps": steps}, now=now)
    if not ran:
        record.finish_experiment(db, eid, cost={"steps": 0}, result={"n": 0}, result_word="not_run", now=now,
                                 stopped=True)
        return eid
    record.start_experiment(db, eid, now)
    r = gain["reward"]
    word = "as_predicted" if r["low"] > 0 else "not_as_predicted" if r["high"] < 0 else "no_difference"
    record.finish_experiment(db, eid, cost={"steps": steps, "wall_seconds": round(seconds, 3)},
                             result={"n": r["n"], "gain": r["value"], "gain_low": r["low"], "gain_high": r["high"]},
                             result_word=word, now=now + 1)
    return eid


def stage_train(run: Run, material: dict) -> dict:
    scratch = run.scratch
    adapters = scratch / "adapters"
    adapters.mkdir(exist_ok=True)
    for old in adapters.glob("*"):
        old.unlink()
    cache = binding.BaseHashes()
    hashed = time.monotonic()
    base_sha = binding.base_sha256(run.model_dir, cache)
    out = {"stage": "train", "settings": SETTINGS, "material": {k: material[k] for k in ("generator", "seed", "window")},
           "sizes": {k: len(material[k]) for k in ("train", "held_out", "probe", "environment_train",
                                                     "environment_held_out")},
           "round_sizes": [len(r) for r in material["rounds"]], "round_regions": material["round_regions"],
           "environment": material["environment"], "base_sha256": base_sha,
           "base_hash_seconds": round(time.monotonic() - hashed, 3), "template_digest": render.template_digest(),
           "tokens": _single_tokens(run.tok), "load_seconds": round(run.load_seconds, 3), "parts": {},
           "not_run": []}
    seconds = {}
    held, probe = material["held_out"], material["probe"]
    base_probe = run.all_logits(probe)
    _save_logits(scratch / "logits-base.json", base_probe)
    base_held = run.all_logits(held)
    before = score(held, choices(run, held, base_held))
    out["base"] = public(before)
    out["oracle_reward"] = mean_interval([s["expected"][s["best"]] for s in held])
    out["always_defer_reward"] = mean_interval([s["expected"]["defer"] for s in held])
    parts = ("first_measurement", "supervised", "self_distillation", "test_time_rl", "rounds", "binding")
    steps = SETTINGS["steps"]
    saved = {}
    try:
        t = time.monotonic()
        out["parts"]["first_measurement"] = first_measurement(run, held)
        seconds["first_measurement"] = time.monotonic() - t

        t = time.monotonic()
        lora.attach(run.model, rank=SETTINGS["rank"], alpha=SETTINGS["alpha"], seed=SETTINGS["seed"])
        trained = train_supervised(run, material["train"], steps["supervised"], seed=1)
        after = evaluate(run, held)
        probe_now = run.all_logits(probe)
        name = "supervised"
        sha = lora.save(run.model, adapters / f"{name}.safetensors", _metadata(base_sha, name))
        _save_logits(scratch / f"logits-{sha}.json", probe_now)
        out["parts"]["supervised"] = {
            "training": trained, "after": public(after), "gain": paired(after, before),
            "adapter_norm": lora.norm(run.model), "adapter_parameters": sum(p.numel() for p in lora.parameters(run.model)),
            "probe_max_logit_change": _max_diff(probe_now.cpu(), base_probe.cpu()),
            "divergence_from_base": divergence(run, held, base_held), "sha256": sha}
        saved[name] = {"file": f"{name}.safetensors", "sha256": sha, "gain": out["parts"]["supervised"]["gain"],
                       "steps": trained["steps"], "divergence": out["parts"]["supervised"]["divergence_from_base"]}
        lora.detach(run.model)
        seconds["supervised"] = time.monotonic() - t

        t = time.monotonic()
        if out["parts"]["first_measurement"]["teacher_better"]:
            lora.attach(run.model, rank=SETTINGS["rank"], alpha=SETTINGS["alpha"], seed=SETTINGS["seed"])
            trained = train_self_distillation(run, material["train"], steps["self_distillation"], seed=2)
            after = evaluate(run, held)
            name = "self_distillation"
            sha = lora.save(run.model, adapters / f"{name}.safetensors", _metadata(base_sha, name))
            _save_logits(scratch / f"logits-{sha}.json", run.all_logits(probe))
            out["parts"]["self_distillation"] = {
                "training": trained, "after": public(after), "gain": paired(after, before),
                "adapter_norm": lora.norm(run.model), "divergence_from_base": divergence(run, held, base_held),
                "sha256": sha}
            saved[name] = {"file": f"{name}.safetensors", "sha256": sha, "steps": trained["steps"],
                           "gain": out["parts"]["self_distillation"]["gain"],
                           "divergence": out["parts"]["self_distillation"]["divergence_from_base"]}
            lora.detach(run.model)
        else:
            out["parts"]["self_distillation"] = {"trained": False, "why": "nothing to distil (first measurement)"}
        seconds["self_distillation"] = time.monotonic() - t

        t = time.monotonic()
        env_held = material["environment_held_out"]
        env_before = evaluate(run, env_held)
        lora.attach(run.model, rank=SETTINGS["rank"], alpha=SETTINGS["alpha"], seed=SETTINGS["seed"])
        trained = train_test_time_rl(run, material["environment_train"], steps["test_time_rl"], seed=3)
        env_after = evaluate(run, env_held)
        out["parts"]["test_time_rl"] = {"training": trained, "before": public(env_before), "after": public(env_after),
                                        "gain": paired(env_after, env_before), "adapter_norm": lora.norm(run.model),
                                        "discarded": lora.detach(run.model) > 0}
        seconds["test_time_rl"] = time.monotonic() - t

        t = time.monotonic()
        rounds = {}
        regions = material["round_regions"]
        for arm in ("from_base", "continue"):
            rows = []
            for k, data in enumerate(material["rounds"]):
                if arm == "from_base" or k == 0:
                    lora.detach(run.model)
                    lora.attach(run.model, rank=SETTINGS["rank"], alpha=SETTINGS["alpha"], seed=SETTINGS["seed"] + k)
                pool = [s for r in material["rounds"][:k + 1] for s in r] if arm == "from_base" else data
                trained = train_supervised(run, pool, steps["round"], seed=100 + k)
                after = evaluate(run, held)
                by_round = {}
                for j in range(k + 1):
                    keep = [i for i, s in enumerate(held) if s["region"] in regions[j]]
                    sub = [held[i] for i in keep]
                    by_round[f"round_{j + 1}_regions"] = {
                        "accuracy": wilson(sum(after["_right"][i] for i in keep), len(keep)),
                        "reward": mean_interval([after["_reward"][i] for i in keep]),
                        "base_accuracy": wilson(sum(before["_right"][i] for i in keep), len(sub))}
                rows.append({"round": k + 1, "training": trained, "held_out": public(after),
                             "gain": paired(after, before), "by_round_regions": by_round,
                             "adapter_norm": lora.norm(run.model)})
            if arm == "continue":
                name = "continue_round_3"
                sha = lora.save(run.model, adapters / f"{name}.safetensors", _metadata(base_sha, "supervised"))
                _save_logits(scratch / f"logits-{sha}.json", run.all_logits(probe))
                saved[name] = {"file": f"{name}.safetensors", "sha256": sha, "gain": rows[-1]["gain"],
                               "steps": sum(r["training"]["steps"] for r in rows),
                               "divergence": divergence(run, held, base_held)}
            lora.detach(run.model)
            rounds[arm] = rows
        out["parts"]["rounds"] = rounds
        seconds["rounds"] = time.monotonic() - t

        t = time.monotonic()
        out["parts"]["binding"] = bind_versions(run, out["parts"], saved, cache, adapters, seconds)
        seconds["binding"] = time.monotonic() - t
    except Stopped as why:
        out["stopped"] = str(why)
        out["not_run"] = [p for p in parts if p not in out["parts"]]
        lora.detach(run.model)
    out["saved"] = saved
    out["seconds"] = {k: round(v, 3) for k, v in seconds.items()}
    out["memory"] = _memory(run)
    out["versions"] = _versions(run)
    return out


def bind_versions(run: Run, parts: dict, saved: dict, cache, adapters: Path, seconds: dict) -> dict:
    """The scratch individual: a planted gap, an experiment row per form, a candidate per saved version, the
    supervised one adopted by the harness's simulated owner; the owner's adoption of an adapter tried and refused."""
    from ...instance.errors import Conflict
    from .. import record
    db, gap = _individual(run.scratch / "individual.sqlite")
    experiments = {"supervised": _experiment(db, gap, "supervised", "teach", parts["supervised"]["training"]["steps"],
                                             seconds.get("supervised", 0.0), parts["supervised"]["gain"])}
    sd = parts["self_distillation"]
    experiments["self_distillation"] = _experiment(
        db, gap, "self_distillation", "teach", sd.get("training", {}).get("steps", 0),
        seconds.get("self_distillation", 0.0), sd.get("gain"), ran="training" in sd)
    experiments["test_time_rl"] = _experiment(db, gap, "test_time_rl", "local_rl",
                                              parts["test_time_rl"]["training"]["steps"],
                                              seconds.get("test_time_rl", 0.0), parts["test_time_rl"]["gain"])
    candidates = {}
    now = T0 + 100
    for name, info in saved.items():
        gain = info["gain"]["reward"]
        cid = binding.bind(db, gap, adapters / info["file"], run.model_dir, cache, now)
        word = "eligible" if gain["low"] > 0 else "rejected"
        record.judge(db, cid, training={"steps": info["steps"]}, divergence=info["divergence"],
                     test={"n": gain["n"], "gain": gain["value"], "gain_low": gain["low"], "gain_high": gain["high"]},
                     rule_word=word, now=now + 1)
        candidates[name] = {"id": cid, "rule_word": word}
        now += 10
    result = {"gap": gap, "experiments": experiments, "candidates": candidates}
    first = candidates.get("supervised")
    if first and first["rule_word"] == "eligible":
        record.activate(db, first["id"], now, harness=record.HARNESS_OWNER)
        result["active"] = record.active(db)
    other = next((c for n, c in candidates.items() if n != "supervised" and c["rule_word"] == "eligible"), None)
    if other:
        try:
            record.activate(db, other["id"], now + 1)
            result["owner_adoption"] = "accepted (unexpected)"
        except Conflict as refused:
            result["owner_adoption"] = f"refused: {refused}"
    result["ledger"] = [list(r) for r in db.execute("SELECT level, decision, decided_by FROM improvement_ledger "
                                                    "ORDER BY id")]
    db.close()
    return result


def stage_reload(run: Run) -> dict:
    """A fresh process: select, reload, compare, refuse, roll back (module docstring)."""
    from ...instance import store
    from ...instance.errors import Conflict
    from .. import config, record
    scratch = run.scratch
    trained = json.loads((scratch / "record-train.json").read_text())
    material = json.loads((scratch / "material.json").read_text())
    probe = material["probe"]
    adapters = scratch / "adapters"
    cache = binding.BaseHashes()
    out = {"stage": "reload", "load_seconds": round(run.load_seconds, 3), "checks": {}}
    checks = out["checks"]
    base_now = run.all_logits(probe).cpu()
    checks["base_logits_across_processes_max_diff"] = _max_diff(
        base_now, json.loads((scratch / "logits-base.json").read_text()))
    db = store.connect(scratch / "individual.sqlite")      # made by stage train at this schema: no migration
    bound = trained["parts"]["binding"]["candidates"]
    by_id = {c["id"]: name for name, c in bound.items()}
    now = T0 + 1000

    def selected():
        chosen = binding.select(db, adapters, run.model_dir, cache)
        if chosen is None:
            return None, None
        lora.load(run.model, chosen.data)                 # the bytes select() hashed and checked
        logits = run.all_logits(probe).cpu()
        lora.detach(run.model)
        return chosen.name, _max_diff(logits, json.loads((scratch / f"logits-{chosen.sha256}.json").read_text()))

    name, diff = selected()
    checks["selected_first"] = {"active": by_id.get(record.active(db)), "file": name,
                                "reload_max_diff": diff, "within_tolerance": diff is not None
                                and diff <= RELOAD_TOLERANCE, "tolerance": RELOAD_TOLERANCE}
    second = bound.get("continue_round_3")
    if second and second["rule_word"] == "eligible":
        record.activate(db, second["id"], now, harness=record.HARNESS_OWNER)
        name, diff = selected()
        checks["selected_second"] = {"active": by_id.get(record.active(db)), "file": name, "reload_max_diff": diff,
                                     "within_tolerance": diff is not None and diff <= RELOAD_TOLERANCE}
        now += 10
    gap = trained["parts"]["binding"]["gap"]
    good = json.loads(db.execute("SELECT payload FROM learning_candidates WHERE id=?",
                                 (bound["supervised"]["id"],)).fetchone()[0])
    import hashlib
    wrong = {"wrong_sha256": {"sha256": hashlib.sha256(b"not an adapter file").hexdigest(),
                              "base_sha256": good["base_sha256"]},
             "wrong_base_sha256": {"sha256": good["sha256"],
                                   "base_sha256": hashlib.sha256(b"another base model").hexdigest()}}
    for label, payload in wrong.items():
        cid = record.propose(db, gap, destination="adapter", payload=payload, now=now)
        record.judge(db, cid, training={"steps": 0}, divergence=0.0, test={"n": 0}, rule_word="eligible", now=now + 1)
        record.activate(db, cid, now + 2, harness=record.HARNESS_OWNER)
        try:
            checks[label] = {"refused": False, "file": selected()[0]}
        except binding.Refused as refused:
            checks[label] = {"refused": True, "why": str(refused)}
        now += 10
    try:
        record.activate(db, bound["supervised"]["id"], now)
        checks["owner_adoption"] = "accepted (unexpected)"
    except Conflict as refused:
        checks["owner_adoption"] = f"refused: {refused}"
    record.activate(db, bound["supervised"]["id"], now + 1, harness=record.HARNESS_OWNER)
    name, diff = selected()
    checks["selected_again"] = {"file": name, "reload_max_diff": diff}
    record.rollback(db, bound["supervised"]["id"], now + 2, harness=record.HARNESS_OWNER)
    chosen = binding.select(db, adapters, run.model_dir, cache)
    after = run.all_logits(probe).cpu()          # the model after every adapter above was loaded and detached
    checks["rollback"] = {"selected": None if chosen is None else chosen.name, "active": record.active(db),
                          "max_diff_to_base_this_process": _max_diff(after, base_now),
                          "max_diff_to_base_train_process": _max_diff(
                              after, json.loads((scratch / "logits-base.json").read_text()))}
    record.activate(db, bound["supervised"]["id"], now + 3, harness=record.HARNESS_OWNER)
    config.save(db, config.LearningConfig(mode="propose", adapter=False), now + 4, by="harness")
    checks["setting_off"] = {"selected": None if (p := binding.select(db, adapters, run.model_dir, cache)) is None
                             else p.name}
    out["ledger"] = [list(r) for r in db.execute("SELECT level, decision, decided_by FROM improvement_ledger "
                                                 "ORDER BY id")]
    db.close()
    out["memory"] = _memory(run)
    out["versions"] = _versions(run)
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stage", choices=STAGES, required=True)
    parser.add_argument("--material")
    parser.add_argument("--model", required=True)
    parser.add_argument("--scratch", required=True)
    parser.add_argument("--max-seconds", type=float, default=480)
    parser.add_argument("--device", choices=("cuda", "cpu"))
    args = parser.parse_args(argv)
    scratch = Path(args.scratch)
    started = time.monotonic()
    run = Run(Path(args.model), scratch, args.max_seconds, args.device)
    if args.stage == "train":
        out = stage_train(run, json.loads(Path(args.material).read_text()))
    else:
        out = stage_reload(run)
    out["wall_seconds"] = round(time.monotonic() - started, 3)
    (scratch / f"record-{args.stage}.json").write_text(json.dumps(out, indent=1, sort_keys=True))
    print(json.dumps({"stage": args.stage, "wall_seconds": out["wall_seconds"], "stopped": out.get("stopped")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
