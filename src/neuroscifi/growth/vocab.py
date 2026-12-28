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

# (stage, slot) -> the rules it may use, the baseline first.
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
# hint word -> (how many indexes, into a list of what length)
HINTS = {"edge_case": (1, len(EDGE_CASES)), "workflow": (2, len(OPERATIONS))}
# SPDX ids a source's licence is recorded as; anything else is `unknown`, and none found is `none_stated`.
LICENSES = ("unknown", "none_stated", "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0",
            "GPL-2.0-only", "GPL-2.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later", "LGPL-2.1-only", "LGPL-3.0-only",
            "AGPL-3.0-only", "Unlicense", "CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "PSF-2.0", "Zlib", "0BSD")
