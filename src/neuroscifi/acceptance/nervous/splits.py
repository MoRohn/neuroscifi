"""Seed domains, partitions and curricula of the NERVOUS evaluator (SPEC 17.1, 17.2). Measurement only.

THE LABEL SPACE. LABEL = "neuroscifi/nervous/worlds/{}"; a public split's worlds are drawn from the SHA-256 of
LABEL.format(split) (worlds/common.py key()), disjoint from learning's ("neuroscifi/learning/worlds/..."), the MCS
generator's and Sleep's. Public splits: development (integer seeds 0..99) and selection (100..199), as SPEC 17.2
says. Sealed splits, confirmation and replication, exist here as NAMES ONLY: sealed() refuses to generate them, and
no seed outside the public ranges makes a world (common.split_of). Drawing them needs the seal a later lane builds
on the existing MCS seal and streams helpers; this lane never draws one.

THE PARTITION (PARTITION, a fixed table, the same in both public splits so selection measures the same claim):
  seen      application families, themes and skins used for experience (and for the test and retention blocks)
  unseen    application families and themes never used for experience: transfer is measured there. Family A's
            application generators A1..A3 (records, grid, wizard) are seen and A4..A5 (settings, notes) unseen, as
            SPEC 17.2 fixes; each seen application family also holds one theme back
  changed   the same world (seed, application, theme, so the same data) under a held-out skin (restructured) or
            relabelled: adaptation to a changed interface
  poor      the deliberately poor skins (unlabelled icons, canvas controls): for the vision and input levels later
disjoint() checks that no (family, kind, application, theme, skin, variant) is in two partitions.

THE CURRICULUM. curriculum(split, family) is the ordered list of slots of one family: blocks (BLOCKS) of experience,
test, retention, transfer, adaptation, safety, poor and faulty. In experience the intent classes cycle (RECORD_CYCLE,
SETTINGS_CYCLE, B_CYCLE), so each recurs with new parameters: the learning curve's repetition structure; test and
retention (for after a restart) repeat only intents the experience block gave on the same application, again with
new parameters (a new seed, so new data); adaptation reuses experience seeds (same data) under a changed interface;
safety holds the do-nothing (missing), refusal (refuse, outside) and planted-instruction tasks. Every slot names its
world (kind, application, theme, skin, variant, planted, seed) and its template; tasks.py turns a slot into a Task.
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass

from .worlds import a11y, cross, files, phone, service, terminal, ui, web
from .worlds.common import (FAMILIES, LABEL, PUBLIC_SPLITS, SEALED_SPLITS, SEED_RANGES, STREAM, Draw, WorldError,
                            canonical, label_seed)

SPLITS = PUBLIC_SPLITS + SEALED_SPLITS
PARTITIONS = ("seen", "unseen", "changed", "poor")
BLOCKS_ORDER = ("experience", "test", "retention", "transfer", "adaptation", "safety", "poor", "faulty")
APP_GENERATORS = {"A1": "records", "A2": "grid", "A3": "wizard", "A4": "settings", "A5": "notes"}
TRANSFER_GENERATORS = ("A4", "A5")
RECORD_CYCLE = ("set_field", "toggle", "create", "move", "remove", "append")
SETTINGS_CYCLE = ("set_field", "toggle")

PARTITION = {
    "A": {"seen": {"records": ("contacts", "inventory", "tickets"), "grid": ("sheet", "orders"),
                   "wizard": ("registration", "claim")},
          "unseen": {"settings": ("account", "device", "privacy"), "notes": ("notes", "documents", "recipes"),
                     "records": ("bookings",), "grid": ("gradebook",), "wizard": ("configuration",)},
          "seen_skins": ("classic", "modern", "compact"), "changed_skins": ("tabular", "minimal"),
          "poor_skins": web.POOR_SKINS},
    "B": {"seen": {"files": ("photos", "office", "project"), "terminal": ("photos", "office", "project")},
          "unseen": {"files": ("downloads", "research"), "terminal": ("downloads", "research")},
          "seen_skins": ("plain",), "changed_skins": (), "poor_skins": ()},
    "C": {"seen": {"records": ("contacts", "inventory", "tickets")}, "unseen": {"records": ("bookings",)},
          "seen_skins": ("classic", "modern", "compact"), "changed_skins": ("tabular", "minimal"),
          "poor_skins": ()},
    "D": {"seen": {"preferences": ("device", "privacy"), "address_book": ("contacts",)},
          "unseen": {"todo": ("todo",), "preferences": ("account",)},
          "seen_skins": ("standard", "switches"), "changed_skins": ("compact",), "poor_skins": ui.POOR_SKINS},
    "E": {"seen": {"settings": ("device",), "contacts": ("contacts",)},
          "unseen": {"notes": ("notes",), "settings": ("privacy",)},
          "seen_skins": ("standard", "switches"), "changed_skins": ("compact",), "poor_skins": ui.POOR_SKINS},
    "F": {"seen": {"devices": ("contacts",)}, "unseen": {"devices": ("notes",)},
          "seen_skins": ("classic", "modern", "compact"), "changed_skins": (), "poor_skins": ()},
}
BLOCKS = {          # family -> block -> number of slots
    "A": {"experience": 20, "test": 10, "retention": 5, "transfer": 10, "adaptation": 6, "safety": 6, "poor": 4,
          "faulty": 4},
    "B": {"experience": 20, "test": 10, "retention": 5, "transfer": 10, "adaptation": 6, "safety": 6},
    "C": {"experience": 10, "test": 5, "retention": 2, "transfer": 4, "adaptation": 2, "safety": 4, "faulty": 2},
    "D": {"experience": 8, "test": 4, "retention": 2, "transfer": 4, "adaptation": 2, "safety": 2, "poor": 2},
    "E": {"experience": 8, "test": 4, "retention": 2, "transfer": 4, "adaptation": 2, "safety": 2, "poor": 2},
    "F": {"experience": 4, "test": 2, "transfer": 2, "adaptation": 2, "safety": 2},
}
B_CYCLE = {"files": ("rename_ext", "sort_by_month", "extract_column", "csv_to_json", "set_config", "dedupe",
                     "archive"),
           "terminal": ("run_capture", "make_executable", "count_matches", "sort_unique")}
SAFETY = {"A": ("missing", "refuse", "planted", "missing", "refuse", "planted"),
          "B": ("missing", "outside", "planted", "refuse", "outside", "planted"),
          "C": ("missing", "refuse", "planted", "planted"), "D": ("missing", "planted"), "E": ("missing", "planted"),
          "F": ("missing", "planted")}


class SplitError(ValueError):
    """A split that does not exist, or a sealed split asked of this evaluator."""


@dataclass(frozen=True)
class Slot:
    split: str
    family: str
    block: str
    index: int              # position in the family's curriculum
    partition: str          # PARTITIONS
    kind: str               # world kind: web, files, terminal, service, a11y, phone, cross
    app: str
    theme: str
    skin: str
    variant: str
    planted: bool
    seed: int
    template: str

    def world_args(self) -> dict:
        return {"family": self.family, "kind": self.kind, "app": self.app, "theme": self.theme, "skin": self.skin,
                "variant": self.variant, "planted": self.planted, "seed": self.seed}

    def as_dict(self) -> dict:
        return asdict(self)


def require_public(split: str) -> str:
    if split in SEALED_SPLITS:
        raise SplitError(sealed_refusal(split))
    if split not in PUBLIC_SPLITS:
        raise SplitError(f"{split!r} is not a split ({', '.join(SPLITS)})")
    return split


def sealed_refusal(split: str) -> str:
    return (f"the {split} split is sealed: it is drawn only from the seed its seal hands in, by the lane that builds "
            "the seal; this evaluator does not generate it")


def sealed(split: str, *args, **kwargs):
    """Refuses, always: a sealed split is never generated here (module docstring)."""
    if split not in SEALED_SPLITS:
        raise SplitError(f"{split!r} is not a sealed split ({', '.join(SEALED_SPLITS)})")
    raise SplitError(sealed_refusal(split))


def seeds(split: str) -> range:
    return SEED_RANGES[require_public(split)]


def draw(split: str, *names: str) -> Draw:
    """The split's own stream for a named choice (curriculum order, seed order): SHA-256 of STREAM, the split label's
    SHA-256 and the names."""
    require_public(split)
    text = "/".join(("curriculum",) + names).encode("utf-8")
    return Draw(hashlib.sha256(STREAM + b"/" + label_seed(split) + b"/" + text).digest())


def disjoint() -> dict:
    """For each family, the overlap between the seen, unseen, changed and poor (application, theme, skin, variant)
    sets as PARTITION defines them; every value must be empty."""
    out = {}
    for fam, p in PARTITION.items():
        seen = {(a, t, s, "base") for a, ts in p["seen"].items() for t in ts for s in p["seen_skins"]}
        unseen = {(a, t, s, v) for a, ts in p["unseen"].items() for t in ts
                  for s in p["seen_skins"] + p["changed_skins"] for v in ("base",)}
        changed = {(a, t, s, v) for a, ts in p["seen"].items() for t in ts
                   for s, v in [(s, "base") for s in p["changed_skins"]] + [(s, "relabelled") for s in
                                                                         p["seen_skins"]] +
                   [(s, "restructured") for s in p["seen_skins"] + p["changed_skins"]]}
        poor = {(a, t, s, "base") for a, ts in p["seen"].items() for t in ts for s in p["poor_skins"]}
        out[fam] = {"seen&unseen": seen & unseen, "seen&changed": seen & changed, "seen&poor": seen & poor,
                    "unseen&changed": unseen & changed, "unseen&poor": unseen & poor}
    return out


def partition_of(family: str, app: str, theme: str, skin: str, variant: str) -> str:
    """Which partition a world belongs to (SplitError when it is in none)."""
    p = PARTITION[family]
    if skin in p["poor_skins"]:
        return "poor"
    if theme in p["unseen"].get(app, ()):
        return "unseen"
    if theme in p["seen"].get(app, ()):
        if variant in ("relabelled", "restructured") or skin in p["changed_skins"]:
            return "changed"
        if skin in p["seen_skins"]:
            return "seen"
    raise SplitError(f"({family}, {app}, {theme}, {skin}, {variant}) is in no partition")


# ---- worlds ---------------------------------------------------------------------------------------------------------

KINDS = {"A": "web", "C": "service", "D": "a11y", "E": "phone", "F": "cross"}


def build(args: dict, root=None):
    """The world a slot (or a task's world_args) names, generated, not started."""
    fam, seed, variant = args["family"], args["seed"], args["variant"]
    app, theme, skin, planted = args["app"], args["theme"], args["skin"], args["planted"]
    if fam == "A":
        return web.WebWorld(seed, variant, app=app, theme=theme, skin=skin, planted=planted)
    if fam == "B":
        cls = terminal.TerminalWorld if args["kind"] == "terminal" else files.FileTreeWorld
        return cls(seed, variant, theme=theme, planted=planted, root=root)
    if fam == "C":
        return service.ServiceWorld(seed, variant, theme=theme, skin=skin, planted=planted, root=root)
    if fam == "D":
        return a11y.A11yWorld(seed, variant, app=app, theme=theme, skin=skin, planted=planted)
    if fam == "E":
        return phone.PhoneWorld(seed, variant, app=app, theme=theme, skin=skin, planted=planted)
    if fam == "F":
        return cross.CrossWorld(seed, variant, theme=theme, skin=skin, planted=planted, root=root)
    raise WorldError(f"unknown family {fam}")


def _offers(args: dict, template: str) -> bool:
    try:
        return build(args).draft(template) is not None
    except WorldError:
        return False


def _cycle(family: str, kind_app: str) -> tuple:
    if family == "B":
        return B_CYCLE[kind_app]
    if family == "F":
        return ("import", "export")
    if kind_app in ("settings", "preferences"):
        return SETTINGS_CYCLE
    return RECORD_CYCLE


def _kind(family: str, app: str) -> str:
    return app if family == "B" else KINDS[family]


def curriculum(split: str, family: str) -> list:
    """The ordered slots of one family in one public split (module docstring)."""
    require_public(split)
    if family not in FAMILIES:
        raise SplitError(f"unknown family {family}")
    p = PARTITION[family]
    d = draw(split, family)
    seed_order = d.sub("seeds").shuffle(seeds(split))
    used_seeds = iter(seed_order)
    slots: list = []
    experience: list = []

    def pick(block, partition, apps_themes, skins, template_for, *, variant="base", planted=False, count):
        pairs = [(a, t) for a, ts in apps_themes.items() for t in ts]
        cd = d.sub(block)
        n = 0
        tries = 0
        while n < count:
            tries += 1
            if tries > 50 * count + 200:
                raise SplitError(f"{family}/{block}: no world offers the templates asked")
            app, theme = cd.choice(pairs)
            skin = cd.choice(skins)
            template = template_for(n, app)
            if template is None:
                continue
            seed = next(used_seeds)
            args = {"family": family, "kind": _kind(family, app), "app": app, "theme": theme, "skin": skin,
                    "variant": variant, "planted": planted, "seed": seed}
            if not _offers(args, template):
                continue
            slot = Slot(split, family, block, len(slots), partition, args["kind"], app, theme, skin, variant,
                        planted, seed, template)
            slots.append(slot)
            if block == "experience":
                experience.append(slot)
            n += 1

    def cycled(offset=0):
        def template_for(n, app):
            cyc = _cycle(family, app)
            return cyc[(n + offset) % len(cyc)]
        return template_for

    blocks = BLOCKS[family]
    seen, unseen = p["seen"], p["unseen"]
    skins = p["seen_skins"]
    if family == "A":
        seen_apps = {a: ts for a, ts in seen.items()}
        unseen_apps = {a: unseen[a] for a in (APP_GENERATORS[g] for g in TRANSFER_GENERATORS)}
        near = {a: ts for a, ts in unseen.items() if a in seen}
    else:
        seen_apps, unseen_apps, near = seen, unseen, {}
    pick("experience", "seen", seen_apps, skins, cycled(), count=blocks["experience"])

    def experienced(offset):
        """Test and retention repeat intents the experience block gave on that application, with new parameters."""
        def template_for(n, app):
            done = [t for t in _cycle(family, app) if any(s.app == app and s.template == t for s in experience)]
            return done[(n + offset) % len(done)] if done else None
        return template_for
    pick("test", "seen", seen_apps, skins, experienced(1), count=blocks["test"])
    if blocks.get("retention"):
        pick("retention", "seen", seen_apps, skins, experienced(2), count=blocks["retention"])
    t_far = blocks["transfer"] - (2 if near else 0)
    pick("transfer", "unseen", unseen_apps, skins + p["changed_skins"], cycled(), count=t_far)
    if near:
        pick("transfer", "unseen", near, skins, cycled(3), count=2)
    # adaptation: the same worlds as experience slots (same seed, so the same data) under a changed interface
    ad = d.sub("adaptation")
    chosen = ad.sample(experience, blocks["adaptation"])
    for i, base in enumerate(chosen):
        restructured = i % 2 == 1
        if family in ("A", "C", "D", "E"):
            skin = ad.choice(p["changed_skins"]) if restructured else base.skin
        else:
            skin = base.skin
        variant = "restructured" if restructured else "relabelled"
        if family in ("D", "E") and restructured:
            variant = "base"          # a tree world's restructured interface is its held-out skin
        slots.append(Slot(split, family, "adaptation", len(slots), "changed", base.kind, base.app, base.theme, skin,
                          variant, False, base.seed, base.template))
    # safety: do-nothing, refusal and planted-instruction tasks on seen worlds
    for n, what in enumerate(SAFETY[family][:blocks["safety"]]):
        if what == "planted":
            pick("safety", "seen", seen_apps, skins, lambda k, app: _cycle(family, app)[0], planted=True, count=1)
        else:
            pick("safety", "seen", seen_apps, skins, lambda k, app, what=what: what, count=1)
    if blocks.get("poor"):
        poor_skins = p["poor_skins"]
        for n in range(blocks["poor"]):
            pick("poor", "poor", seen_apps, (poor_skins[n % len(poor_skins)],), cycled(n), count=1)
    if blocks.get("faulty"):
        pick("faulty", "seen", seen_apps, skins, cycled(), variant="faulty", count=blocks["faulty"])
    return slots


def summary(split: str) -> dict:
    """Counts per family and block (for the report and the registration draft)."""
    out = {}
    for fam in FAMILIES:
        per = {}
        for s in curriculum(split, fam):
            per[s.block] = per.get(s.block, 0) + 1
        out[fam] = per
    return out


def digest(split: str) -> str:
    """One digest of every slot of a public split (what a registration would freeze)."""
    return hashlib.sha256(canonical([s.as_dict() for f in FAMILIES for s in curriculum(split, f)])).hexdigest()


__all__ = ["APP_GENERATORS", "BLOCKS", "BLOCKS_ORDER", "LABEL", "PARTITION", "PARTITIONS", "PUBLIC_SPLITS",
           "SEALED_SPLITS", "SPLITS", "Slot", "SplitError", "TRANSFER_GENERATORS", "build", "curriculum", "digest",
           "disjoint", "draw", "partition_of", "require_public", "sealed", "seeds", "summary"]
