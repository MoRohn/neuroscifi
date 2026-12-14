# Foresight: architecture

`src/neuroscifi/foresight/` carries experience between decisions: it records each meaningful decision with what it
expected, resolves the record once from a later observation, consolidates resolved records into versioned
associations, and reads them back as estimates that rank observations, choose a route and bound a deliberation. It
ships off (`foresight.mode` = `off`); nothing outside the package writes its tables or settings.

## Modules

Pure core (standard library and NumPy only; no database; deterministic):

| module | role |
|---|---|
| `relations.py` | the shared vocabulary: relation and cue words, choices, effects, decision points, outcome sources, `Cues` (a frozen sorted tuple of words) and association keys |
| `scorer.py` | `rank`: expected reduction in decision error per unit of cost, in exact fractions; an observation whose outcome is equally likely under every hypothesis scores 0; abstains on thin or rule-only likelihoods |
| `estimate.py` | three separate estimators over one machinery (Beta(1,1)-smoothed decayed counts, 90 % interval, abstention below 5 outcomes or a wider interval than 0.5): `World` P(effect given cues and choice), `Critic` later measured cost, `Ego` P(a channel agrees with the later authoritative reading); calibration scores |
| `predictor.py` | action-conditioned logistic predictor of the three effects, against persistence, action-independent and predicate baselines; refused and missing outcomes are their own classes |
| `instinct.py` | fixed priorities outside any score: preserve work, resolve consequential uncertainty, keep the verify reserve |
| `deliberate.py` | one-step lookahead over at most six allowed options (ask and defer always): world model for the next state, critic for the cost beyond it, added once |
| `select.py` | `choose`: route `reflex`, `intuition`, `deliberate` or `existing`, with why; `decide` applies the priorities, then the route |

Store side (`config.py`, `store.py`, `learn.py`): the mode and the salt of scope digests; the decision record,
associations, versions and corrections; selective consolidation (priority against uniform order, decay,
contradiction retirement, internal outcomes apart, contrast for a skill's exceptions, the irreducible-noise stop; the
formulas are in `learn.py`'s docstring).

## Tables (migration 37)

| table | holds | producer | reader | lifetime and deletion |
|---|---|---|---|---|
| `foresight_decisions` | fixed words, numbers, digests and ids of one decision: point, cues, allowed choices, scores, route and why, choice, expected effects and cost, version and evidence read; the resolution (once), its source, attribution, observed effects and measured cost; the learned contribution (once); the version that consumed it | `store.commit`, `store.resolve`, `store.contribution`, `learn.consolidate` | consolidation, replay, reports | goes with the task, episode or source it names (triggers through `foresight_refs`), live and in a restored copy; with its scope on the owner's forget |
| `foresight_refs` | (decision, kind `task`/`episode`/`source`, id); only ids this individual holds | `store.commit` | the forget triggers | with its decision |
| `foresight_assoc` | per (version, scope, kind, key) decayed counts `n s ss hi`, missing and internal counts, contradictions, state; `shared` holds fixed words only (CHECK) | `learn.consolidate` | `store.estimators` (adopted or shadow version only) | numbers: a forgotten record's counts stay and decay; deleted with a retired version or the owner's forget of the scope |
| `foresight_versions` | id, parent, replaced, generation, state `candidate`/`shadow`/`adopted`/`superseded`/`rolled_back`/`retired`, decided by, times, summary | consolidation, owner command (`to_shadow`, `adopt`, `rollback`, `retire`) | every reader | audit; a restore keeps the live file's states |
| `foresight_corrections` | the owner's answer in one scope: rule word, view name, time, later support and contradiction counts, state | `store.record_correction` | the action consumer | owner command or scope forget; a restore keeps the live file's rows |

Settings: `foresight.mode` (carried into a restored copy), `foresight.salt` (kept with the archive). The rules are
in `instance/forget_rules.py` and `docs/mcs/FORGET_RULES.md`.

## Mapping to LeCun (2022), Figure 2

| Figure 2 | here |
|---|---|
| intrinsic cost | `instinct.py` (fixed priorities) plus the deterministic permission, privacy, evidence and stop rules that stay outside foresight |
| trainable critic | `estimate.Critic`, trained only on measured later costs |
| world model | `estimate.World` (counts) and `predictor.py` (action-conditioned) |
| actor, Mode 1 | the `reflex` and `intuition` routes of `select.py` |
| actor, Mode 2 | `deliberate.py` |
| configurator | `select.choose` (the route and why) |
| short-term memory | `foresight_decisions` |
| perception | not here: cues come from the consumers' percepts as relation words |

Departures: no learned representation or energy minimisation (cues are fixed words and every estimate is a smoothed
count or a small logistic model, so it can abstain and be audited); the critic predicts a scalar later cost per
(cues, choice), not a value over latent states; deliberation is one step deep with the critic as the horizon value,
not a gradient-based plan over a latent trajectory; the configurator is a fixed rule over support and triggers, not
a learned module; the ego model (§4.8) is a separate channel-reliability estimate rather than part of the world model.
