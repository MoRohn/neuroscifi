"""The fixed words of growth. The lists the database checks are schema.py's own (one list, read by both); the lists
below them are checked by the module that writes the column. No free text is ever stored: a value outside these lists is
refused before anything is written."""
from __future__ import annotations

from ..instance import schema

ID_PREFIXES = schema.GROWTH_ID_PREFIXES
KINDS = schema.GROWTH_KINDS
NEEDS = schema.GROWTH_SOURCES_OF_NEED              # growth_opportunities.source
STATES = schema.GROWTH_STATES
CLOSED_STATES = schema.GROWTH_CLOSED_STATES
UNDECIDED_STATES = schema.GROWTH_UNDECIDED_STATES
TRANSITIONS = schema.GROWTH_TRANSITIONS
HOLDS = schema.GROWTH_HOLDS
WAYS = schema.GROWTH_WAYS
RETENTION = schema.GROWTH_RETENTION
STEP_KINDS = schema.GROWTH_STEP_KINDS
STEP_STATES = schema.GROWTH_STEP_STATES
STEP_FINISHED = schema.GROWTH_STEP_FINISHED
STEP_TRANSITIONS = schema.GROWTH_STEP_TRANSITIONS
MODES = schema.GROWTH_MODES
REF_OWNERS = schema.GROWTH_REF_OWNERS
# `hint`: on an acquisition, a source found outside that decided which variants its trials took first. It is no evidence
# and no lesson: nothing counts it, and it goes with the source (view.SOURCE_ROLE has its sentence).
REF_ROLES = schema.GROWTH_REF_ROLES
REF_KINDS = schema.GROWTH_REF_KINDS
FORECAST_KINDS = schema.GROWTH_FORECAST_KINDS
DEMANDS = schema.GROWTH_DEMANDS
CHECK_WORDS = schema.GROWTH_CHECK_WORDS
FORECAST_STATES = schema.GROWTH_FORECAST_STATES
OUTCOMES = schema.GROWTH_OUTCOMES
STAGES = schema.GROWTH_STAGES
METHOD_STATES = schema.GROWTH_METHOD_STATES
METHOD_TRANSITIONS = schema.GROWTH_METHOD_TRANSITIONS
SOURCE_TYPES = schema.GROWTH_SOURCE_TYPES
SOURCE_EVIDENCE = schema.GROWTH_SOURCE_EVIDENCE
SOURCE_STATES = schema.GROWTH_SOURCE_STATES
SOURCE_TRANSITIONS = schema.GROWTH_SOURCE_TRANSITIONS
IN_FORCE = ("baseline", "adopted")                 # the method version a slot uses
MAX_DEPTH = 2                                      # growth_opportunities.depth
ZERO_BASIS = "0" * 32                              # a baseline version rests on no case

# (stage, slot) -> the rules it may use, the baseline first (their code: rules.admitted).
SLOTS = {
    ("discovery", "rank"): ("evidence_count", "failure_first", "demand_weighted"),
    ("development", "cover"): ("goal_order", "fewest_components", "most_used"),
    ("validation", "variants"): ("seeded", "edge_first", "failed_first"),
    ("retention", "due"): ("fixed_30", "use_scaled", "failure_scaled"),
    ("selection", "rank"): ("fixed_value", "thompson"),
}

# What a source may point at: an index into one of these two lists, never its words.
EDGE_CASES = ("space_in_name", "unicode_name", "leading_dot", "long_name", "nested_target", "existing_target",
              "empty_folder", "trailing_slash", "case_only_change", "column_order", "crlf", "bom", "no_final_newline",
              "quoted_comma")
OPERATIONS = ("rename files", "move files", "make directory", "remove files", "file permissions", "sort unique lines",
              "csv column", "csv to json", "ini value", "count words")
# What a look outside may ask for (growth/outside.py): every word of a query is one of these, and no other list or value
# is ever read into one. One template a type of source.
TEMPLATES = {"repository": "open source {name} {operation} {shape} edge cases",
             "paper": "study of {operation} {shape} errors {name}",
             "tool": "{name} {operation} {shape} manual edge cases"}
SHAPES = ("folder", "text", "lines", "csv", "json", "ini")
PUBLIC_NAMES = ("python", "bash", "coreutils", "pandas", "jq")
# what the requests did (nervous.learn.EFFECTS) -> the queries asked for it, one look at a time in this order, one a type of
# source: a template, and places in OPERATIONS, SHAPES and PUBLIC_NAMES
_ABOUT = {"move_path": (1, 0, 0), "make_dir": (2, 0, 0), "remove_path": (3, 0, 0), "sorted_unique": (5, 1, 2),
          "column_of": (6, 3, 0), "rows_as_json": (7, 4, 0), "ini_value": (8, 5, 0), "counted": (9, 1, 2)}
LOOKS = {effect: tuple((sought, *places) for sought in ("tool", "repository", "paper"))
         for effect, places in _ABOUT.items()}
# a phrase of a page (lower case, single spaces) -> the edge case it names
PHRASES = {"spaces in file names": 0, "spaces in filenames": 0, "names with spaces": 0, "names containing spaces": 0,
           "non-ascii": 1, "unicode file names": 1, "unicode filenames": 1, "leading dot": 2, "hidden files": 2,
           "long file names": 3, "long filenames": 3, "file name too long": 3, "nested folders": 4,
           "nested directories": 4, "destination exists": 5, "target exists": 5, "already exists": 5,
           "empty directory": 6, "empty folder": 6, "trailing slash": 7, "case-insensitive": 8, "column order": 9,
           "crlf": 10, "byte order mark": 11, "newline at end of file": 12, "trailing newline": 12, "quoted comma": 13}
# hint word -> (how many indexes, into a list of what length)
HINTS = {"edge_case": (1, len(EDGE_CASES)), "workflow": (2, len(OPERATIONS))}
# SPDX ids a source's licence is recorded as; anything else is `unknown`, and none found is `none_stated`.
LICENSES = ("unknown", "none_stated", "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0",
            "GPL-2.0-only", "GPL-2.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later", "LGPL-2.1-only", "LGPL-3.0-only",
            "AGPL-3.0-only", "Unlicense", "CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "PSF-2.0", "Zlib", "0BSD")
