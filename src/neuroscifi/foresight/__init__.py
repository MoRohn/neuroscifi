"""Foresight (PREDICTIVE): what experience changes in what Neuro notices, expects, checks first, does fluently and when
it stops itself. docs/foresight/ARCHITECTURE.md maps the modules.

The pure core (relations, scorer, estimate, predictor, select, deliberate, instinct) is stdlib and NumPy only: no
database, no clock, no randomness beyond a seed handed in. The store (config, store, learn) writes only the
`foresight_*` tables and the `foresight.mode` / `foresight.salt` rows of `meta`, through the instance's store helpers.
Nothing here imports the nervous system, the Web Cortex, MCS, learning, sleep, acceptance, the console, Pocket or
voice (tests/foresight/test_foresight_boundaries.py). Everything ships off (`foresight.mode` absent reads `off`).
"""
