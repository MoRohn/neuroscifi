"""Sleep: a cycle of offline work that runs inside the owner's sleep window, within fixed budgets, and gives way
to the owner.

It is an orchestrator outside `mcs/`: every phase calls a module that already exists. Setup enables it for new
individuals. This package holds the schedule arithmetic (window.py) and the one settings row with the fixed budget table
(config.py); the cycle, its admission and its phases are added beside them.
"""
