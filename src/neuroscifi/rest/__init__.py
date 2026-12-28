"""Rest (CONTINUAL): the owner's setting (`config`), the times of the last genuine events with the coarse history of
gaps (`observe`), and the periods in which work may be done (`period`).

Each `rest_*` table has one writer, the module named beside it in schema 42. Rest imports growth/ inside functions only,
and growth/ never imports rest/ (tests/rest/test_rest_boundaries.py). Everything is off until the owner turns it on.
"""
