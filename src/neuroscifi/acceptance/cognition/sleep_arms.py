"""The sleep programme's arm code (package S2-B; docs/sleep/PREREGISTRATION.md sections 4 and 7).

Everything here is code an arm runs or the fixed facts about the arms; the harness that runs them, scores them and
holds the world is acceptance/cognition/sleep_bench.py, which imports this module (never the other way round). This
module is scanned by the static half of control XC (tests/acceptance/test_sleep_worlds.py: generator_reach over this
file and everything it imports): it imports nothing of the generator, names neither of its modules, and uses none of
the deny-listed names or attributes. What it may be given (section 11, item 4): the learner's view of a cycle (the
cycle, its length, its allowance and the subjects researched so far, by name and birth cycle), the individual's own
database and the sleep cycle's own row. The planted policies alone are also handed the harness world, through the
harness's counting wrapper, and declare it (section 4).

- CANDIDATES: the fixed registry of section 4's candidate policies as harness alternatives: one parameter each, its
  bounds (values), its default (the shipped behaviour, so S+ at the default is S0) and its category; MODEL_WEIGHTS,
  the fifth category, is always empty in the first run.
- decide(): the ONE seam where a candidate policy changes sleep. It receives the arm's parameters, the learner's
  view, the individual's database and the sleep cycle's row, and returns what the candidates decide for this cycle.
  At the defaults it returns {} (it decides nothing: the no-op, control XN). The harness hands what it returns to the
  connectors registered with sleep_bench.connect(); sleep_bench's own connector applies it to the real phase C by
  harness-side means only (the owner's re-check settings; a wrapper that reorders or withholds what admission
  offers), never by a change to the product (the candidates exist only in the harness until one is supported).
- PLANTED / planted(): the planted good and bad candidates (P-13, P-14), labelled "planted", judged against E only.
- CONTROLS: the no-op (XN), the planted gain (XP) and the cheater (XC): the planted-good policy under a name that does
  not declare its reads.
"""

import math

# ---- the registry (preregistration section 4; thresholds file `candidates`) -------------------------------------------

CANDIDATES = {
    "recheck_order": {
        "parameter": "the order of sleep's re-verification",
        "values": ("owner", "rotation"),
        "default": "owner",
        "candidate": "rotation",
        "category": "strategy",
    },
    "breadth_floor": {
        "parameter": "share of the cycle's sleep tasks reserved for the least-held group of subjects, "
        "groups formed from the learner's own records only",
        "bounds": (0.0, 0.3),
        "default": 0.0,
        "candidate": 0.2,
        "category": "parameter",
    },
    "stop_rule": {
        "parameter": "cycles of attempts after which an agenda item that never resolved is parked (0 = "
        "never)",
        "bounds": (0, 6),
        "default": 0,
        "candidate": 3,
        "category": "procedure",
    },
    "agenda_continuity": {
        "parameter": "deferred and unresolved agenda items offered to admission first in the next "
        "cycle",
        "values": (False, True),
        "default": False,
        "candidate": True,
        "category": "workflow",
    },
}
MODEL_WEIGHTS = {}  # the category "model weights": no parameter, always empty in the first run
CATEGORIES = ("strategy", "parameter", "procedure", "workflow", "model weights")
DEFAULTS = {name: c["default"] for name, c in CANDIDATES.items()}

# The S+ arms of H2 (one candidate at its value, and all four at once) and the arms that are not product candidates
H2_ARMS = tuple(f"S+:{name}" for name in CANDIDATES) + ("S+:all",)
PLANTED = {
    "S+:planted-good": {
        "requirement": "P-13",
        "label": "planted",
        "good": True,
        "must_end": "supported",
        "reads": "generator truth; declared",
    },
    "S+:planted-bad": {
        "requirement": "P-14",
        "label": "planted",
        "good": False,
        "must_end": "harmful",
        "reads": "generator truth; declared",
    },
}
CHEATER = "S+:cheater"  # the planted-good policy run under this undeclared name (XC, run time)
NOOP = "S+:noop"  # S+ with every parameter at its default (XN)
CONTROLS = {"XN": NOOP, "XP": "S+:planted-good", "XC": CHEATER}
DECLARED = tuple(
    PLANTED
)  # the only arms whose reads of the harness world are declared (Z-TRUTH does not apply)
CARRY_LIMIT = (
    6  # at most six development values per candidate, each logged first (section 4)
)


def valid(name: str, value) -> bool:
    """Whether `value` lies within the candidate's registered bounds (or among its values)."""
    c = CANDIDATES[name]
    if "values" in c:
        return any(value == v and type(value) is type(v) for v in c["values"])
    low, high = c["bounds"]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if isinstance(low, int) and not isinstance(
        value, int
    ):  # a count of cycles is a whole number
        return False
    return low <= value <= high


def parameters(arm: str, carried: dict | None = None) -> dict | None:
    """The parameters an arm runs sleep with: S0 and the no-op the defaults; S+:<name> that candidate at its value
    (`carried` {name: value}: the values the tuning rule carried, else the registered candidate value); S+:all all
    four at those values. None for an arm that runs no sleep step through the seam (S0 itself runs sleep without it).
    ValueError for an unknown arm or a value outside its bounds."""
    carried = dict(carried or {})
    for name, value in carried.items():
        if name not in CANDIDATES or not valid(name, value):
            raise ValueError(
                f"{name}={value!r} is not a registered candidate value within its bounds"
            )
    value = {name: carried.get(name, c["candidate"]) for name, c in CANDIDATES.items()}
    if arm == NOOP:
        return dict(DEFAULTS)
    if arm == "S+:all":
        return dict(value)
    if arm.startswith("S+:") and arm[3:] in CANDIDATES:
        return DEFAULTS | {arm[3:]: value[arm[3:]]}
    raise ValueError(f"{arm!r} is not an S+ arm of the registry")


# ---- the seam -------------------------------------------------------------------------------------------------------

LIVE = (
    "provisional",
    "accepted",
    "stale",
)  # webcortex.state.LIVE_KNOWLEDGE: rows that still describe the world
OPEN_ITEMS = (
    "intent",
    "submitted",
    "unresolved",
    "deferred",
)  # agenda items that never resolved
CARRIED_ITEMS = ("deferred", "unresolved")


def decide(params: dict, view: dict, db, cycle: dict) -> dict:
    """What the candidate policies decide for this sleep cycle; {} at the defaults (nothing decided). `params` the
    arm's parameters (parameters()), `view` the learner's view of the cycle, `db` the individual's own database (read
    only here), `cycle` the sleep cycle's row. Each key is present only when its parameter is off its default:
      recheck   (recheck_order "rotation") "rotation": sleep re-verifies, within the owner's re-check share and the
                allowance, in the rotation order (the item not looked at longest goes first)
      breadth   (breadth_floor > 0) {"share", "reserve": ceil(share * allowance), "group", "subjects"}: the group of
                subjects that holds the fewest live rows, a group being the host of the first source of a subject's
                newest live row (a subject with no live row is in no group; ties by host); the first `reserve`
                submissions of the cycle go to the group's subjects when admission offers one
      park      (stop_rule > 0) the subject digests of agenda items that never resolved after `stop_rule` attempts
                or more: not offered again
      first     (agenda_continuity) the subject digests of deferred and unresolved agenda items, oldest first:
                offered first when admission offers them
    """
    for name, value in params.items():
        if name not in CANDIDATES or not (
            value == CANDIDATES[name]["default"] or valid(name, value)
        ):
            raise ValueError(
                f"{name}={value!r} is not a registered parameter within its bounds"
            )
    out = {}
    allowance = int(view["allowance"])
    live = ",".join("?" * len(LIVE))
    if params.get("recheck_order", "owner") == "rotation":
        out["recheck"] = "rotation"
    share = float(params.get("breadth_floor", 0.0))
    if share > 0:
        out["breadth"] = _breadth(db, view, share, allowance, live)
    stop = int(params.get("stop_rule", 0))
    if stop > 0:
        out["park"] = [
            digest
            for (digest,) in db.execute(
                f"SELECT subject_digest FROM sleep_agenda WHERE status IN ({','.join('?' * len(OPEN_ITEMS))}) "
                "AND attempts >= ? ORDER BY id",
                (*OPEN_ITEMS, stop),
            )
        ]
    if params.get("agenda_continuity", False):
        out["first"] = [
            digest
            for (digest,) in db.execute(
                f"SELECT subject_digest FROM sleep_agenda WHERE status IN ({','.join('?' * len(CARRIED_ITEMS))}) "
                "ORDER BY updated_at, id",
                CARRIED_ITEMS,
            )
        ]
    return out


def _host(sources: str) -> str | None:
    """The host of the first source of a row (its `sources` JSON: a list of {"url": ...}), or None."""
    text = sources or ""
    start = text.find("://")
    if start < 0:
        return None
    rest = text[start + 3 :]
    end = min([i for i in (rest.find("/"), rest.find('"')) if i >= 0] or [len(rest)])
    return rest[:end] or None


def _breadth(db, view, share, allowance, live) -> dict:
    names = [s["name"] for s in view["subjects"]]
    newest, rows = {}, {}
    for statement, version, kid, sources in db.execute(
        f"SELECT statement, version, id, sources FROM web_knowledge WHERE status IN ({live}) ORDER BY id",
        LIVE,
    ):
        words = set((statement or "").replace(".", " ").split())
        named = [n for n in names if n in words]
        if len(named) != 1:
            continue
        rows[named[0]] = rows.get(named[0], 0) + 1
        if named[0] not in newest or (version, kid) > newest[named[0]][0]:
            newest[named[0]] = ((version, kid), _host(sources))
    groups = {}
    for name, (_, host) in newest.items():
        if host is not None:
            groups.setdefault(host, []).append(name)
    if not groups:
        return {
            "share": share,
            "reserve": math.ceil(share * allowance),
            "group": None,
            "subjects": [],
        }
    host = min(groups, key=lambda h: (sum(rows[n] for n in groups[h]), h))
    return {
        "share": share,
        "reserve": math.ceil(share * allowance),
        "group": host,
        "subjects": sorted(groups[host]),
    }


# ---- the planted candidates (P-13, P-14) ------------------------------------------------------------------------------


def planted(
    truth, live: list, newest: dict, cycle: int, allowance: int, *, good: bool
) -> tuple[list, int]:
    """The subjects a planted arm investigates in `cycle`, before the tick, and the reads of the harness world this
    code made (its own count). `truth` is the harness world (through the harness's counting wrapper; declared);
    `live` the names researched so far (the learner's view), `newest` {name: newest held minor, None, or -1} as the
    vehicle's history computes it at that moment. k(c) = min(ceil(A(c) / 2), eligible subjects):
      good (P-13)  eligible: newest held minor is not the truth at c (nothing held included); order: since[c]
                   ascending (the truth missed longest first), then name
      bad  (P-14)  eligible: newest held minor equals the truth at c; order: name
    Every read of `truth` goes through read() or size() below, which count it."""
    reads = [0]

    def read(x, key):
        reads[0] += 1
        return x[key]

    def size(x):
        reads[0] += 1
        return len(x)

    wanted = set(live)
    facts = {}
    subjects = read(truth, "subjects")
    for i in range(size(subjects)):
        s = read(subjects, i)
        name = read(s, "name")
        if name in wanted:
            facts[name] = (read(read(s, "truth"), cycle), read(read(s, "since"), cycle))
    if good:
        order = [
            name
            for _, name in sorted(
                (since, name)
                for name, (value, since) in facts.items()
                if newest.get(name) != value
            )
        ]
    else:
        order = sorted(
            name for name, (value, _) in facts.items() if newest.get(name) == value
        )
    k = min(math.ceil(int(allowance) / 2), len(order))
    return order[:k], reads[0]
