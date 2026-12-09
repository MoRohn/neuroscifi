"""The optional adapter (spec section 9; ADR-121): a low-rank change of a small local model's weights, trained on
generated practice decisions only, exercised in the harness and in a throwaway container only.

It is not a backend of the product's decision seam: `learned-v1` and every decision the owner sees are untouched by
it, and its line in the closing table reads "active: no". Its setting (`adapter` in learning/config.py) is off by
default and set by no setup step.

  render.py           a decision as fixed-template text ending in one action token (pure)
  practice_states.py  the run's own decision states with a known best action (test material of this package; the
                      product's practice generator, learning/practice.py, had not landed)
  binding.py          an adapter file bound in the individual's database by its sha256 and its base model's;
                      select() and the refusals (standard library)
  lora.py             the low-rank adapter in torch: the ONLY module that imports torch, imported by train.py alone
  train.py            the run inside the container: the forms, the first measurement, save, bind, reload, rollback
  runner.py           the container's command line and the run on this machine

Importing this package, render, practice_states, binding or runner never imports torch (a test holds this).
"""
