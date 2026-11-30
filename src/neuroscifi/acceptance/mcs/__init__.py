"""The MCS programme's measurement tools (the foundation every MCS look uses; .omc/handoffs/mcs.md, "Rulings v3").

  stats.py  paired differences and their bounds (Student t, bootstrap), power and minimum detectable effect, the alpha
            split, proper scores, calibration, risk-coverage and the continual-learning metrics
  rule.py   THE verdict: one implementation, controls first, no weighted sum
  seal.py   sealed sets by construction: a ledger line commits to a drand round before it exists, and the set is
            drawn from a seed derived from that round's randomness (python -m neuroscifi.acceptance.mcs.seal)

Measurement only: nothing in the product imports this package (background.MEASUREMENT_ONLY; tests/webcortex/
test_background.py checks it). Standard library and numpy only.
"""
