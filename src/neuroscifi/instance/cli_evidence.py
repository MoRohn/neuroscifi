"""`nsf` commands for the evidence journal, beliefs and the executive (W2-A)."""
from pathlib import Path
import zipfile

import numpy as np

from .. import inputfiles
from . import beliefs, datasets, evidence, executive, legacy, store
from .errors import ValidationError


def _arrays(args, archive):
    if not isinstance(archive, np.lib.npyio.NpzFile):
        raise ValidationError(f"{args.file} is not an .npz archive")
    with archive:
        if set(archive.files) != {"states", "targets"}:
            raise ValidationError(f"{args.file} must hold exactly the arrays states and targets")
        try:
            return archive["states"], archive["targets"]
        except (ValueError, zipfile.BadZipFile) as error:
            raise ValidationError(f"Cannot read {args.file}: {error}") from None


def _observe(db, args, now):
    obs = {"id": args.id, "epoch": args.epoch, "channel": args.channel, "action": args.action,
           "bit": args.bit, "root": args.root}
    if args.sample_id is not None:
        obs["sample_id"] = args.sample_id
    if args.actor is not None:
        obs["actor"] = args.actor
    if args.memory_only:
        obs["consent"] = "memory_only"
    if args.simulated:
        obs["provenance"] = "simulated"
    if args.acquired_at is not None:
        obs["acquired_at"] = args.acquired_at
    return evidence.observe(db, obs, now, path=store.resolve_db(args))


def _stream(db, args, now):
    """`nsf epoch stream NAME FILE.npz`: arrays `states` and `targets`, read with allow_pickle=False, from a plain
    file whose zip directory and array headers were checked first (datasets.check_npz)."""
    try:
        with inputfiles.open_regular(args.file) as fp:
            datasets.check_npz(fp)
            states, targets = _arrays(args, np.load(fp, allow_pickle=False))
    except (ValueError, EOFError, zipfile.BadZipFile) as error:       # inputfiles.InputRefused is a ValueError
        raise ValidationError(f"Cannot read {args.file} as an .npz archive: {error}") from None
    return evidence.attach_stream(db, args.name, states, targets, now,
                                  provenance="simulated" if args.simulated else "observed", path=store.resolve_db(args))


def _explain(db, epoch):
    """beliefs.explain, and beside it (ADR-051, display only) each question's exact expected information gain."""
    out = beliefs.explain(db, epoch)
    if store.config(db).decision_information:
        from . import information
        out["information"] = information.gains(db, epoch)
    return out


def _explain_command(db, args, now):
    """`nsf explain EPOCH`, or `nsf explain --prediction ID` (V1 K12): a web prediction's outcome, reason and the
    cause class stored when it failed (webcortex/settle.py)."""
    if (args.epoch is None) == (args.prediction is None):
        raise ValidationError("name an epoch, or a prediction with --prediction ID (one of the two)")
    if args.epoch is not None:
        return _explain(db, args.epoch)
    from ..webcortex import predictions, settle
    pred = predictions._row(db, args.prediction)
    attribution = pred["detail"].get("attribution")
    return {"prediction_id": pred["id"], "knowledge_id": pred["knowledge_id"], "hypothesis_id": pred["hypothesis_id"],
            "expectation": pred["expectation"], "made_at": pred["created_at"], "outcome": pred["outcome"],
            "checked_at": pred["checked_at"], "reason": pred["detail"].get("reason"), "attribution": attribution,
            "sentence": settle.sentence(attribution) if attribution else
            "Not failed: no cause to attribute." if pred["outcome"] != "error" else
            "Failed before causes were recorded: no cause is stored."}


def register(sub, *, with_db, run):
    """Add epoch (start, context, stream, match), observe, status, decide, explain, pending, resolve and import-legacy."""
    def command(name, handler, help, *arguments):
        parser = sub.add_parser(name, help=help)
        store.add_db_argument(parser)
        for args, kwargs in arguments:
            parser.add_argument(*args, **kwargs)
        parser.set_defaults(handler=with_db(handler))
        return parser

    epoch = sub.add_parser("epoch", help="calibration epochs")
    ops = epoch.add_subparsers(dest="epoch_command", required=True, metavar="OP")
    start = ops.add_parser("start", help="start (or reuse) a calibration epoch")
    store.add_db_argument(start)
    start.add_argument("name")
    start.add_argument("--note")
    start.add_argument("--context", help="graph context of this epoch's panel")
    start.set_defaults(handler=with_db(lambda db, a, now: evidence.start_epoch(db, a.name, now, a.note, a.context)))
    context = ops.add_parser("context", help="declare the graph context of an epoch's panel")
    store.add_db_argument(context)
    context.add_argument("name")
    context.add_argument("context")
    context.set_defaults(handler=with_db(lambda db, a, now: evidence.set_epoch_context(db, a.name, a.context, now)))
    stream = ops.add_parser("stream", help="attach a short population stream (npz: states, targets) to an epoch")
    store.add_db_argument(stream)
    stream.add_argument("name")
    stream.add_argument("file", type=Path)
    stream.add_argument("--simulated", action="store_true", help="provenance 'simulated'")
    stream.set_defaults(handler=with_db(_stream))
    match = ops.add_parser("match", help="which earlier epoch does this epoch's recent evidence come from?")
    store.add_db_argument(match)
    match.add_argument("name")
    match.add_argument("--last", type=int, default=beliefs.MATCH_EVENTS, help="learning events to score")
    match.set_defaults(handler=with_db(lambda db, a, now: beliefs.match_epochs(db, a.name, last=a.last)))

    command("observe", _observe, "journal one observation",
            (("epoch",), {}), (("id",), {}), (("channel",), {"choices": evidence.CHANNELS}),
            (("action",), {"type": int, "choices": [0, 1]}), (("bit",), {"type": int, "choices": [0, 1]}),
            (("root",), {}), (("--sample-id",), {}), (("--actor",), {}),
            (("--memory-only",), {"action": "store_true", "help": "store without learning from it"}),
            (("--simulated",), {"action": "store_true", "help": "provenance 'simulated'"}),
            (("--acquired-at",), {"type": float, "help": "Unix seconds when the reading was taken"}))
    command("status", lambda db, a, now: beliefs.compute(db, a.epoch), "beliefs for an epoch", (("epoch",), {}))
    command("decide", lambda db, a, now: executive.decide(db, a.epoch, now, record=a.record,
                                                          path=store.resolve_db(a)),
            "choose the next step for an epoch", (("epoch",), {}),
            (("--record",), {"action": "store_true", "help": "record the decision and any open question"}))
    command("explain", _explain_command,
            "beliefs with supporting evidence, uncertainty, revisions and change detection; with --prediction, why a "
            "prediction failed", (("epoch",), {"nargs": "?"}),
            (("--prediction",), {"type": int, "metavar": "ID",
                                 "help": "a settled web prediction: its outcome and the one cause class of a failure"}))
    command("pending", lambda db, a, now: executive.pending(db, epoch=a.epoch, include_resolved=a.all),
            "open questions", (("--epoch",), {}),
            (("--all",), {"action": "store_true", "help": "include resolved questions"}))
    resolve = command("resolve", lambda db, a, now: executive.resolve(
        db, a.id, a.text, now, confirm=True if a.skip_forward and a.confirm is None else a.confirm,
        skip_forward=a.skip_forward, surface="cli"), "answer an open question", (("id",), {"type": int}), (("text",), {}),
        (("--skip-forward",), {"action": "store_true",
                               "help": "Skip the approval on these going forward: confirm this question and do not "
                                       "ask its type again (`nsf approvals ask TYPE` asks again)"}))
    answer = resolve.add_mutually_exclusive_group()
    answer.add_argument("--confirm", dest="confirm", action="store_const", const=True,
                        help="the change happened: relearn only that scope from its changepoint")
    answer.add_argument("--reject", dest="confirm", action="store_const", const=False,
                        help="no change: keep pooling and stop reporting it until new evidence arrives")
    command("import-legacy", lambda db, a, now: legacy.import_legacy(db, a.path, now, path=store.resolve_db(a)),
            "import a prototype live database (read-only)", (("path",), {"type": Path}))
