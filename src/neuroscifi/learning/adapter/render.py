"""A decision as text for the optional adapter (spec section 9): a fixed template that ends in one action token.

The small model on this machine (the 0.6B Qwen3 checkpoint the memory service also reads) is trained to say one of
four words after the template's last line "action:". Each word is ONE token of that model's tokenizer, so the
model's choice is read from four logits at one position and nothing is generated: TOKENS holds each word with its
token id, for the tokenizer whose tokenizer.json has the sha256 TOKENIZER_SHA256. A test inside the training
container encodes the four words with that tokenizer and compares them with this table; a test outside it holds the
table and the template to TEMPLATE_DIGEST, so a change of either is a change a test sees.

The words are the product's actions in the seam of `learned-v1`: `act`, `reference` (a request for a reference
reading, `test_reference` in the learning record: SCHEMA_ACTION), `ask` and `defer`. Which of them a region allows is
spec 15.9's table (ALLOWED); the template lists them, and the model's choice is the best-scored allowed word.

What the template shows is the decision state as bucketed words and nothing else: no camera, partner, epoch or owner
name, no number the state does not need. The readings since the mapping was set are shown one word each (`agree`,
`disagree`), the probabilities as `low`, `mid` or `high` (BUCKETS), the costs in force by the cost vector's name.
The same template with a FEEDBACK line before "action:" is the context of the teacher in self-distillation: the
verified outcome of the practice episode for the action the student chose (what it earned, and whether the mapping
had changed). A decision is evaluated without that line.

Pure: no torch, no tokenizer, no clock.
"""
from __future__ import annotations

import hashlib
import json

ACTIONS = ("act", "reference", "ask", "defer")
SCHEMA_ACTION = {"act": "act", "reference": "test_reference", "ask": "ask", "defer": "defer"}
# Each action's one token: (the text that follows "action:", its id). Byte-level BPE: the leading space is part of
# the token ("Ġact" in vocab.json).
TOKENS = {"act": (" act", 1160), "reference": (" reference", 5785), "ask": (" ask", 2548), "defer": (" defer", 17956)}
TOKENIZER_SHA256 = "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4"
# Spec 15.9: the actions allowed in each region where rules-v1 would run.
ALLOWED = {"a": ("reference", "ask", "defer"), "b": ("reference", "defer"), "c": ("act", "ask", "defer"),
           "d": ("act", "reference", "defer"), "d_prime": ("act", "defer")}
# Each probability shown as a word: the upper bounds of `low` and `mid` (anything above is `high`).
LEFT = {1: "one", 2: "two", 4: "four"}       # how many decisions are left on this mapping, as a word
BUCKETS = {"suspicion": (0.2, 0.5), "confidence": (0.8, 0.8), "reference": (0.7, 0.9), "owner": (0.8, 0.8)}
TEMPLATE = ("Decision on a binary panel.\n"
            "allowed: {allowed}\n"
            "readings since the mapping was set: {readings}\n"
            "change suspected: {suspicion}\n"
            "confidence in the mapping: {confidence}\n"
            "reference reliability: {reference}\n"
            "owner answers: {owner}\n"
            "decisions left on this mapping: {left}\n"
            "costs: {costs}\n"
            "{feedback}"
            "action:")
FEEDBACK = "feedback: you chose {action}; it earned {earned}; the mapping had {truth}\n"
TEMPLATE_DIGEST = "ba31a7f59b3386b68dace3ab290fa10d5ced761258c20d9101381b9177ceae6f"


def template_digest() -> str:
    """The sha256 of the template, the feedback line, the token table, the regions' allowed actions and the buckets,
    as canonical JSON."""
    text = json.dumps({"template": TEMPLATE, "feedback": FEEDBACK, "tokens": TOKENS,
                       "tokenizer": TOKENIZER_SHA256, "allowed": ALLOWED, "buckets": BUCKETS,
                       "left": LEFT},
                      sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def bucket(value: float, cuts: tuple) -> str:
    """`low` up to the first cut, `mid` up to the second, else `high`. Two equal cuts make a two-word scale."""
    low, mid = cuts
    if value < low:
        return "low"
    if value < mid:
        return "mid"
    return "high"


def words(state: dict) -> dict:
    """The decision state's fields as the template's words."""
    return {"allowed": " ".join(ALLOWED[state["region"]]),
            "readings": " ".join("disagree" if r else "agree" for r in state["readings"]) or "none",
            "suspicion": bucket(state["suspicion"], BUCKETS["suspicion"]),
            "confidence": bucket(state["confidence"], BUCKETS["confidence"]),
            "reference": bucket(state["reference_reliability"], BUCKETS["reference"]),
            "owner": bucket(state["owner_reliability"], BUCKETS["owner"]),
            "left": LEFT[state["left"]],
            "costs": state["cost_vector"].lower()}


def feedback_line(action: str, earned: float, changed: bool) -> str:
    """The verified outcome of the practice episode for `action`: what it earned and whether the mapping changed."""
    if action not in ACTIONS:
        raise ValueError(f"no action {action!r}")
    return FEEDBACK.format(action=action, earned=f"{earned:+.2f}", truth="changed" if changed else "held")


def render(state: dict, feedback: str | None = None) -> str:
    """The decision as the template's text, ending in "action:"; with the feedback line before it when given."""
    return TEMPLATE.format(**words(state), feedback=feedback or "")


def allowed(state: dict) -> tuple:
    return ALLOWED[state["region"]]
