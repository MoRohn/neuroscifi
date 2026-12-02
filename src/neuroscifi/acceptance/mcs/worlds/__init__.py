"""The MCS belief-stream world generator (EVALUATION_PLAN 4, PREREGISTRATION 5). Measurement only: no product module
imports it (background.MEASUREMENT_ONLY lists neuroscifi.acceptance.mcs, which covers this package). Standard library
and numpy only; it imports nothing of the product.

  streams.py     seed domains (public splits from fixed labels, the rehearsal seed, the sealed domain reachable only
                 from a completed look in the ledger), named sub-streams, stable primitive draws
  draws.py       the families, the meta-ranges and the ranges drawn inside them, one instance as pure data (surface,
                 readings, truth), its canonical serialisation and digest, the prefix property, the sets, the
                 simulated owner and the reference quantities (true probabilities, oracle inputs, change points,
                 the task-by-time structure)
  leak_audit.py  the battery of simple predictors and its tolerances
  controls.py    the world side of the planted-gain and no-op controls and the control material
  __main__.py    python -m neuroscifi.acceptance.mcs.worlds: a summary of a family and the exposure arithmetic

The seal (seal.py) records the SHA-256 of every file of this package in a look's open line.
"""
