"""The agent's words: a sentence about the one a person talks to holds a token (one of the four keys of FORMS: agent,
Agent, agent's or Agent's in braces) and is said through words(). Until a name is chosen the token reads "your Neuro
agent"; a chosen name stands alone. tests/data/agent_words.json is the contract, shared with presence/web/agent.mjs.
Standard library only.

A token is never written inside an f-string, a str.format template or a docstring: words() runs on a plain literal,
and the values are filled in after it (tests/test_agent_tokens.py)."""
import re

FORMS = {"en": {
    "{agent}": {"default": "your Neuro agent", "named": "{name}"},
    "{Agent}": {"default": "Your Neuro agent", "named": "{name}"},
    "{agent's}": {"default": "your Neuro agent's", "named": "{name}'s"},
    "{Agent's}": {"default": "Your Neuro agent's", "named": "{name}'s"},
}}
ISOLATE = ("⁨", "⁩")
_PATTERNS = {lang: re.compile("|".join(re.escape(k) for k in sorted(forms, key=len, reverse=True)))
             for lang, forms in FORMS.items()}


def words(template: str, name: str | None = None, *, lang: str = "en", isolate: bool = False) -> str:
    """`template` with each token shown: the default words while `name` is None, else the name (inserted literally;
    wrapped in Unicode isolates when `isolate`). One pass, left to right; the output is never scanned again. A "."
    right after a name that ends in "." is dropped once. An unknown `lang` raises ValueError."""
    if lang not in FORMS:
        raise ValueError(f"no agent words for language {lang!r}")
    forms = FORMS[lang]
    out, at = [], 0
    for m in _PATTERNS[lang].finditer(template):
        form = forms[m.group(0)]
        if name is None:
            shown = form["default"]
        else:
            shown = form["named"].replace("{name}", ISOLATE[0] + name + ISOLATE[1] if isolate else name)
        out.append(template[at:m.start()] + shown)
        at = m.end()
        if name is not None and name.endswith(".") and form["named"].endswith("{name}") \
                and template[at:at + 1] == ".":
            at += 1
    return "".join(out) + template[at:]
