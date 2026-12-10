"""The evaluator of the closed learning cycle (RECURSIVE-1; spec sections 11, 15 and 16). Measurement only: no product
module imports this package (background.MEASUREMENT_ONLY lists it; tests/webcortex/test_background.py checks it),
and it is written by lanes that are not given the learner's code (neuroscifi/learning/). It reuses the MCS world
generator's primitives (stable draws, the leak audit's battery) and imports nothing of the product at import time;
the summary's run of the unchanged product goes through the MCS driver's Individual, in the parent's process.

  splits.py   the seed domains: public development and selection from fixed labels of their own, sealed
              confirmation and replication only from a seed the seal hands in
  worlds.py   an individual's life (its own parameters), its epochs of the families L-reading and L-report as pure
              data (surface, readings, references held until requested, truth), the simulated owner, soundness, the
              leak audit, the structures' novelty and disjointness, the reading-pattern signature and the summary
              (python -m neuroscifi.acceptance.learning.worlds --summary)
"""
