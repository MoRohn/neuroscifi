"""Rest (CONTINUAL): the owner's setting (`config`), the times of the last genuine events with the coarse history of
gaps (`observe`), and the periods in which work may be done (`period`). `model` estimates from a person's gaps how long
they stay away; `timing` writes that down before it is known and uses it once it proved right. `signals` reads from the
existing records whether the person is using the individual, `admit` says whether Rest may work now, and `run.tick` is
what the timers call.

Each `rest_*` table has one writer, the module named beside it in schema 42. Rest imports growth/ inside functions only,
and growth/ never imports rest/; of Sleep it reads the foreground signals and sleep.admit.boundary, no more
(tests/rest/test_rest_boundaries.py). Everything is off until the owner turns it on.
"""
