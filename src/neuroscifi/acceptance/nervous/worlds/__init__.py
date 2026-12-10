"""The NERVOUS evaluator's world generators (SPEC 17.2). Standard library only; a module here imports nothing of
neuroscifi except `neuroscifi.acceptance.nervous.worlds.*` (rule R4). The World contract is common.World's docstring.

  common.py    seed rule, deterministic draw, digests, World base, loopback server
  store.py     the record store, its five operations and the stdio MCP server (runs as a script)
  records.py   themes, seeded data, the planted instruction and the record task templates
  web.py       family A: generated web applications (five application families, seven skins)
  files.py     family B: seeded directory trees and their task templates
  terminal.py  family B: tasks that need a command run in the workspace
  service.py   family C: the HTTP JSON API and the MCP server over one record store, plus its web pages
  ui.py        the widget model under families D and E (an in-memory application rendered as a tree)
  a11y.py      family D: an accessibility tree (AT-SPI shaped) with state transitions
  phone.py     family E: a phone screen (uiautomator XML, adb-shaped input) with state transitions
  cross.py     family F: two devices, an action on one and its effect checked on the other
"""
