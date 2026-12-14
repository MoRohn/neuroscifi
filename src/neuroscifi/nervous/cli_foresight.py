"""`nsf nervous foresight status | mode MODE | adopt VERSION | rollback | forget-correction ID | forget-place PLACE` (PREDICTIVE lane learn,
item 2), registered by nervous/cli.py through `register(nsub, command)`.

- `status`: the mode; the versions in use, on trial and made, each with its associations and the decisions it added;
  the version on trial checked against the decisions that did not build it (foresight.learn.shadow_report), or a
  plain statement that nothing has checked it yet instead of a figure; the owner's corrections by place, as counts and
  ids (a place is shown by the first characters of its key; no view name or other content of a place is shown).
- `mode MODE` (off, observe, shadow, active): the owner's setting (foresight.config.set_mode, the one writer of
  foresight's mode). Nothing else here and nothing in setup changes it; absent reads `off`.
- `adopt VERSION`: the version on trial becomes the one in use (foresight.store.adopt, decided by the owner). Only
  this command adopts; consolidation only makes versions and puts them on trial.
- `rollback`: the version in use is rolled back and the one it replaced is in use again (none: nothing drawn from
  decisions is used).
- `forget-correction ID`: one of the owner's corrections is deleted.
- `forget-place PLACE`: the place a grant names (its folder, server or domain, as `nsf nervous grants` shows it, a
  grant in force or revoked) is forgotten: its corrections, decision records and local associations are deleted in
  every version (foresight.store.forget_place). Revoking a grant does not forget its place: the evaluator's harness
  revokes its grants after every task, and a place granted again keeps what was learned for it.

Every sentence is a plain literal rendered by `agent_words.words`, its UPPERCASE words filled after; none claims an
improvement. A refusal raises nervous/cli.py's `Refused` (one line, exit 2).
"""

from __future__ import annotations

import re

from ..agent_words import words
from ..foresight import config, learn, relations, store
from ..instance.errors import Conflict, NotFound, ValidationError
from .status import when

MODES = {
    "off": "off: no decision is recorded and nothing drawn from decisions is used",
    "observe": "observing: decisions are recorded; nothing drawn from them is used",
    "shadow": ("in shadow: decisions are recorded and the version on trial notes what it would have chosen; that "
               "changes nothing"),
    "active": ("active: the fixed rules act (an update only the service acknowledged is read back once, an update "
               "whose outcome is uncertain is not repeated before a reading settles it, an update the readings show "
               "did not land is made once more), your correction of a place chooses which view the final check reads "
               "there, and the version in use may change which view is read first or when to pause; permissions and "
               "the words a check gives its result never change"),
}
MODE = "Foresight is MODE."
MODE_SET = "Foresight is now MODE."
NO_VERSION = "No version yet: nothing has been drawn from decisions."
VERSION = "Version ID: STATE. ASSOC associations; RECORDS more decisions than the version before it; made WHEN."
STATES = {"candidate": "made, not on trial yet", "shadow": "on trial, changes nothing",
          "adopted": "in use (only while foresight is active)", "superseded": "replaced by a newer version",
          "rolled_back": "rolled back", "retired": "retired"}
EARLIER = "Earlier versions: SUPERSEDED replaced, ROLLED rolled back, RETIRED retired."
TRIAL_NONE = ("Version ID has not been checked yet: no decision it was not drawn from has ended, so no figure is "
              "shown.")
TRIAL = ("Version ID checked against COUNT decisions it was not drawn from. Of the REPLAYED it could replay: the "
         "same choice in SAME, another choice in CHANGED, no choice of its own in ABSTAINED.")
FORECAST = ("Its forecasts of what followed: Brier score BRIER over FORECASTS forecasts (0 is exact, 0.25 is a "
            "coin toss); none given in NONE cases.")
FORECAST_NONE = "It gave no forecast of what followed (NONE cases without one)."
ENDED = ("Where it would have chosen otherwise, the choice actually made ended as expected SUPPORTED times, not as "
         "expected CONTRADICTED times, unknown UNKNOWN times.")
SPARSE = "Few decisions so far (COUNT): these figures can change a lot."
APART = "Not counted: INTERNAL settled only by an internal read-back or a replay, MISSING whose result was not seen."
CORRECTIONS_NONE = "Corrections you gave: none."
CORRECTIONS = "Corrections you gave: COUNT, in PLACES places; each place keeps its own."
CORRECTION = "Place PLACE: correction ID, given WHEN; later outcomes agreed SUPPORT times and disagreed AGAINST times."
ADOPTED = "Version ID is now in use. It changes a choice only while foresight is active (now: MODE)."
UNCHECKED = "It was adopted before any decision it was not drawn from had ended."
REPLACED = "Version OLD is no longer used."
ROLLED_BACK = "Version ID was rolled back."
RESTORED = "Version OLD is in use again."
NO_EARLIER = "No earlier version is in use now: nothing drawn from decisions is used."
DELETED = "Correction ID was deleted."
PLACE_FORGOTTEN = "Everything foresight held for PLACE was forgotten."
TEMPLATES = (MODE, MODE_SET, NO_VERSION, VERSION, EARLIER, TRIAL_NONE, TRIAL, FORECAST, FORECAST_NONE, ENDED, SPARSE,
             APART, CORRECTIONS_NONE, CORRECTIONS, CORRECTION, ADOPTED, UNCHECKED, REPLACED, ROLLED_BACK, RESTORED,
             NO_EARLIER, DELETED, PLACE_FORGOTTEN)
PLACE_CHARS = 12                    # the characters of a place's key shown


def _refused(error):
    from .cli import Refused
    return Refused(str(error))


def _fill(template: str, **values) -> str:
    """The rendered template with its UPPERCASE words filled in one pass (a value is never read again)."""
    if not values:
        return words(template)
    keys = re.compile(r"\b(" + "|".join(sorted(map(re.escape, values), key=len, reverse=True)) + r")\b")
    return keys.sub(lambda m: str(values[m.group(1)]), words(template))


def _place(scope: str) -> str:
    return "no project" if scope == relations.NO_PROJECT else scope[:PLACE_CHARS]


def _present(db):
    if not store.present(db):
        raise _refused("this file has no foresight tables yet (open it with this version of nsf first)")


def _version_line(db, v) -> tuple:
    shown = {"id": v["id"], "state": v["state"], "associations": len(store.assoc_rows(db, v["id"])),
             "records": int(v["summary"].get("spent", 0)), "created_at": v["created_at"]}
    return shown, _fill(VERSION, ID=v["id"], STATE=STATES[v["state"]], ASSOC=shown["associations"],
                        RECORDS=shown["records"], WHEN=when(v["created_at"]))


def trial_lines(report: dict) -> list:
    """The plain lines of a shadow_report."""
    if report["out_of_sample"] == 0:
        return [_fill(TRIAL_NONE, ID=report["version"])]
    out = [_fill(TRIAL, ID=report["version"], COUNT=report["out_of_sample"], REPLAYED=report["replayed"],
                 SAME=report["same"], CHANGED=report["changed"], ABSTAINED=report["abstained"])]
    if report["brier"] is None:
        out.append(_fill(FORECAST_NONE, NONE=report["no_forecast"]))
    else:
        out.append(_fill(FORECAST, BRIER=f"{report['brier']:.3f}", FORECASTS=report["forecasts"],
                         NONE=report["no_forecast"]))
    if report["changed"]:
        ended = report["ended"]["changed"]
        out.append(_fill(ENDED, SUPPORTED=ended["supported"], CONTRADICTED=ended["contradicted"],
                         UNKNOWN=ended["unknown"]))
    if "sparse" in report["warnings"] or "few_forecasts" in report["warnings"]:
        out.append(_fill(SPARSE, COUNT=report["out_of_sample"]))
    if report["internal"] or report["missing"]:
        out.append(_fill(APART, INTERNAL=report["internal"], MISSING=report["missing"]))
    return out


def _corrections(db) -> tuple:
    rows = db.execute("SELECT id, scope, at, support, contradiction FROM foresight_corrections WHERE state='active' "
                      "ORDER BY scope, at, id").fetchall()
    shown = [{"id": i, "place": _place(s), "at": at, "support": sup, "against": con} for i, s, at, sup, con in rows]
    if not shown:
        return shown, [words(CORRECTIONS_NONE)]
    lines = [_fill(CORRECTIONS, COUNT=len(shown), PLACES=len({c["place"] for c in shown}))]
    lines += [_fill(CORRECTION, PLACE=c["place"], ID=c["id"], WHEN=when(c["at"]), SUPPORT=c["support"],
                    AGAINST=c["against"]) for c in shown]
    return shown, lines


def _cmd_status(db, args, now):
    _present(db)
    mode = config.mode(db)
    lines = [_fill(MODE, MODE=MODES[mode])]
    held = store.versions(db)
    live = [v for v in held if v["state"] in ("adopted", "shadow", "candidate")]
    live.sort(key=lambda v: (("adopted", "shadow", "candidate").index(v["state"]), -v["generation"]))
    shown = []
    for v in live:
        row, line = _version_line(db, v)
        shown.append(row)
        lines.append(line)
    if not held:
        lines.append(words(NO_VERSION))
    earlier = {s: sum(1 for v in held if v["state"] == s) for s in ("superseded", "rolled_back", "retired")}
    if any(earlier.values()):
        lines.append(_fill(EARLIER, SUPERSEDED=earlier["superseded"], ROLLED=earlier["rolled_back"],
                           RETIRED=earlier["retired"]))
    trial = store.current(db, "shadow")
    report = None
    if trial is not None:
        report = learn.shadow_report(db, trial)
        lines += trial_lines(report)
    corrections, more = _corrections(db)
    lines += more
    return {"mode": mode, "versions": shown, "earlier": earlier, "trial": report, "corrections": corrections}, lines


def _cmd_mode(db, args, now):
    _present(db)
    try:
        config.set_mode(db, args.mode, explore=args.explore)
    except ValidationError as error:
        raise _refused(error) from None
    return {"mode": args.mode}, [_fill(MODE_SET, MODE=MODES[args.mode])]


def _cmd_adopt(db, args, now):
    _present(db)
    try:
        version_id = store.check_id(args.version, "version")
        held = store.version(db, version_id)
        if held is None:
            raise NotFound(f"no version {version_id}")
        if held["state"] != "shadow":
            raise Conflict(f"version {version_id} is {STATES[held['state']]}; only the version on trial can be "
                           "adopted")
        report = learn.shadow_report(db, version_id)
        before = store.current(db, "adopted")
        store.adopt(db, version_id, now, "owner")
    except (Conflict, NotFound, ValidationError) as error:
        raise _refused(error) from None
    lines = [_fill(ADOPTED, ID=version_id, MODE=config.mode(db))]
    if report["out_of_sample"] == 0:
        lines.append(words(UNCHECKED))
    if before is not None:
        lines.append(_fill(REPLACED, OLD=before))
    return {"adopted": version_id, "replaced": before, "checked_on": report["out_of_sample"]}, lines


def _cmd_rollback(db, args, now):
    _present(db)
    held = store.current(db, "adopted")
    try:
        if held is None:
            raise Conflict("no version is in use, so there is nothing to roll back")
        back = store.rollback(db, now, "owner")
    except Conflict as error:
        raise _refused(error) from None
    lines = [_fill(ROLLED_BACK, ID=held), _fill(RESTORED, OLD=back) if back else words(NO_EARLIER)]
    return {"rolled_back": held, "adopted": back}, lines


def _cmd_forget_correction(db, args, now):
    _present(db)
    try:
        done = store.delete_correction(db, args.id)
    except ValidationError as error:
        raise _refused(error) from None
    if not done:
        raise _refused(f"no correction {args.id}")
    return {"deleted": args.id}, [_fill(DELETED, ID=args.id)]


def _cmd_forget_place(db, args, now):
    from . import authority, record
    _present(db)
    named = [g for g in (authority.load(db, revoked=True) if record.present(db, "nervous_grants") else [])
             if g.scope_value == args.place]
    if not named:
        raise _refused("no grant names that place")
    for kind in sorted({g.environment for g in named}):
        store.forget_place(db, kind, args.place)
    return {"forgotten": args.place}, [_fill(PLACE_FORGOTTEN, PLACE=args.place)]


def register(nsub, command) -> None:
    """The subcommands of this module (see the module docstring)."""
    f = nsub.add_parser("foresight", help="what is drawn from past decisions: its setting, its versions, your "
                                          "corrections")
    fsub = f.add_subparsers(dest="foresight_action", required=True, metavar="ACTION")
    command(fsub, "status", "the setting, the versions and how the one on trial compares, your corrections",
            _cmd_status)
    q = command(fsub, "mode", "set foresight off, observing, in shadow or active", _cmd_mode)
    q.add_argument("mode", choices=config.MODES)
    q.add_argument("--explore", type=float, default=0.0,
                   help=f"share of after-write decisions that read the other view first (0 to {config.EXPLORE_MAX})")
    q = command(fsub, "adopt", "put the version on trial in use", _cmd_adopt)
    q.add_argument("version", metavar="VERSION", help="the version's id (fv_...), as status shows it")
    command(fsub, "rollback", "stop using the version in use and return to the one before it", _cmd_rollback)
    q = command(fsub, "forget-correction", "delete one of your corrections", _cmd_forget_correction)
    q.add_argument("id", metavar="ID", help="the correction's id (fc_...), as status shows it")
    q = command(fsub, "forget-place", "forget everything foresight holds for a place", _cmd_forget_place)
    q.add_argument("place", metavar="PLACE", help="the place a grant names (its folder, server or domain)")


__all__ = ["TEMPLATES", "register", "trial_lines"]
