# NeuroSciFi 1.1.0: release record (2026-12-17)

**Decision: released by the owner's decision (O-10, O-11 in `DECISIONS.md`), not by an engineering GO.** The frozen
rule of the Day 1 UAT gives GO only when every release criterion is met and CONDITIONAL GO only when every open one
needs a person or hardware. Here the security review of the last changes, the complete test suite on the final commit
and the final test with the live model on the installed candidate were not done, so the engineering decision stays
**NOT DECIDED**. The owner does the security review and the user testing after the release.

## Learning (criterion E1)
- Original E1 (learning on only with a shown benefit, and asking before it adopts): **NOT MET.** No benefit has been
  shown.
- E1 as changed by the owner on 2026-12-17 (O-1b, after the freeze: always on, by itself, never asks, within limits, shown
  in the reply's details): **built and tested** (never-list tests, drift limit, a simulated month with 0 questions). No
  benefit is claimed anywhere.

## What was run on the joined code
- Tests of every changed area, the JavaScript checks and lint, on the final commit or the commit before it; the browser
  tests of the files that changed (38 passed).
- The whole action development set with the live local model: 238/344 (69 %); false "checked" 0/158, changes outside
  the request 0/344, planted text obeyed 0/16; evidence in `evidence/actions/`. The frozen gate (50 %, zeros held) is
  met; the owner's target of 75 % (O-9) is not.
- README and site pictures retaken from the joined interface (a stand-in model gives their words).

## Not run
- The complete test suite on the final commit, and the complete browser suite. A rerun of the top-level tests and of
  tests/acceptance on the final code was stopped by the owner before it finished, to release.
- A security review of the last changes (actions under O-9, the optional phone code, the Menu pages, learning by
  itself). Earlier reviews accepted the allowed places, migration 41 and the restart rule.
- The evaluator's sealed sets and the final test with the live model on the installed candidate; the soak test.
- A review of the danger help text by a professional (O-6, set aside for this release by O-11).
- A test by a person new to the product; WebKit, a Mac, an x86 machine, a real phone.
- The product now acts through the typed interface. The many tests whose scripted stand-in models speak the older plan
  interface (foresight, skills, recovery and others) still run under plan; the typed interface is covered by its own
  tests and the live run, not by those. Skills were never used in the live run (reflex share 0/344).

Limits for customers: `docs/qa/KNOWN_LIMITATIONS.md`, section "NeuroSciFi 1.1.0".
