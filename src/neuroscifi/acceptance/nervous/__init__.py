"""The NERVOUS evaluator (SPEC section 17): seeded worlds of six families, independent checkers that read only a
world's true state, task records and the split rule. Measurement only: no product module imports this package, and
the checkers and worlds import nothing of neuroscifi but `acceptance.nervous.worlds` (rule R4).

  worlds/     the world generators: web (A), files and terminal (B), service (C), a11y (D), phone (E), cross (F)
  checkers/   one checker per family: a pure function of (world state, task parameters) -> (verdict, reason)
  tasks.py    the task record and the generators of task instances from a split
  splits.py   the label space, the public splits, the seen / unseen / changed partition and the curriculum

The arms, the stand-in gateway, the metrics and the run (SPEC 17.3-17.5) are lane N12's.
"""
__all__: list[str] = []
