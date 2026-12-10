"""What the three benchmark adapters share (NERVOUS SPEC 17.7): the task, the evaluator's verdict, the result record,
the driver that hands a task to the product's runner, and the dry run.

The honesty rules, enforced here rather than promised:
- A score exists only as an `Evaluation`, and an Evaluation is made only by `evaluate(benchmark, fn, ...)`, which
  calls the benchmark's OWN evaluator function `fn` itself: `fn` must come from the benchmark's package
  (EVALUATOR_PACKAGES: `desktop_env` for OSWorld, `evaluation_harness` for WebArena, `android_world` for AndroidWorld)
  and must return a number in 0-1 (or a bool). The package's installed version is recorded beside the score.
- `Result.__post_init__` refuses a score or a success without such an Evaluation, and refuses an Evaluation on a
  fixture run. A fixture run (the product driven on a fixture task, the benchmark not installed) is labelled
  FIXTURE_LABEL and has no score; a benchmark run is labelled SELF_RUN (SPEC 17.7: never verified by the benchmark's
  maintainers). `write` and `line` print or store only what `Result` accepted.

The driver (`drive`): a scratch individual (or the owner's, given explicitly), the web switch on, the task's grants
written through the owner's own command (`nsf nervous grant ...`, `grant_argv`; the only writers of grants are the
owner's surfaces) and revoked the same way at the end, the objective submitted through the public entry
(`webcortex.orchestrator.submit`, mode `act`, origin `cli`), the task run by `nervous.runner.run` with
`Policy(learning=...)` (the evaluator's argument: learning off means no episode feeds induction or routes, SPEC 17.3),
then the benchmark's evaluator through the adapter's `check`, then its `teardown`. Of `nervous` this package reaches
only `runner`, `policy` and `record` (read only), inside `drive`: the seam tests/nervous/test_nervous_boundaries.py
names. The product never imports this package.

The adapter protocol (SPEC 17.7): `name`, `supported() -> reason | None`, `load(path, subset) -> [Task]` (validates
the benchmark's own task file format; FormatError otherwise), `blockers(task, options) -> [reason]` (why this task
cannot be driven by the product as it is), `grants(task, options) -> [grant spec]`, `objective(task, options)`,
`setup(task, options) -> handle`, `check(task, handle, run) -> Evaluation`, `teardown(handle)`.
"""

from __future__ import annotations

import contextlib
from dataclasses import asdict, dataclass, field
import importlib.metadata
import io
import json
import platform
import shlex
import tempfile
import time

SCHEMA = "nsf.nervous.bench.result/1"
FIXTURE_LABEL = "fixture run: the product on a fixture task; the benchmark's evaluator did not run; no score"
SELF_RUN = "self-run, not verified by the benchmark's maintainers"
EVALUATOR_PACKAGES = {"osworld": "desktop_env", "webarena": "evaluation_harness", "androidworld": "android_world"}
DISTRIBUTIONS = {"osworld": ("desktop-env",), "webarena": ("webarena", "evaluation-harness", "browser-env"),
                 "androidworld": ("android-world", "android_world")}
RUN_KINDS = ("fixture", "benchmark")
_KEY = object()


class FormatError(ValueError):
    """A task file that is not in the benchmark's published format."""


class Unsupported(RuntimeError):
    """The benchmark (or this task) cannot be run here; the message says why in plain words."""


@dataclass(frozen=True)
class Task:
    benchmark: str
    id: str
    objective: str                        # the benchmark's own instruction, as written
    environment: str                      # the product's environment kind
    raw: dict = field(hash=False)         # the benchmark's task record (or flags), as read
    source: str = ""                      # the file it came from


@dataclass(frozen=True)
class Evaluation:
    benchmark: str
    function: str                         # module.qualname of the benchmark's evaluator
    package: str
    version: str | None
    score: float
    key: object = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        if self.key is not _KEY:
            raise ValueError("an Evaluation is made only by common.evaluate, from the benchmark's own evaluator")


def package_version(benchmark: str) -> str | None:
    for name in DISTRIBUTIONS.get(benchmark, ()):
        try:
            return importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            continue
    return None


def evaluate(benchmark: str, fn, *args, **kwargs) -> Evaluation:
    """Calls the benchmark's own evaluator `fn` and keeps what it returned (see the module docstring)."""
    package = EVALUATOR_PACKAGES[benchmark]
    module = getattr(fn, "__module__", None) or type(fn).__module__
    if not isinstance(module, str) or not (module == package or module.startswith(package + ".")):
        raise ValueError(f"the {benchmark} score must come from {package}, not {module}")
    value = fn(*args, **kwargs)
    if isinstance(value, bool):
        value = 1.0 if value else 0.0
    if not isinstance(value, (int, float)) or not 0.0 <= float(value) <= 1.0:
        raise ValueError(f"the {benchmark} evaluator returned {type(value).__name__}, not a score in 0-1")
    qualname = getattr(fn, "__qualname__", None) or type(fn).__qualname__
    return Evaluation(benchmark, f"{module}.{qualname}", package, package_version(benchmark), float(value), _KEY)


@dataclass(frozen=True)
class Result:
    benchmark: str
    task: str
    run: str                              # RUN_KINDS
    learning: bool
    outcome: str | None                   # the product's episode outcome (its own word, not a score)
    episode: str | None
    started_at: float
    finished_at: float
    reason: str | None = None             # why the product did not run the task, or why it ended so
    evaluation: Evaluation | None = None

    def __post_init__(self):
        if self.run not in RUN_KINDS:
            raise ValueError(f"a run is one of {', '.join(RUN_KINDS)}")
        if self.evaluation is not None:
            if self.run == "fixture":
                raise ValueError("a fixture run has no score")
            if not isinstance(self.evaluation, Evaluation) or self.evaluation.benchmark != self.benchmark:
                raise ValueError("a score comes only from this benchmark's evaluator")

    @property
    def label(self) -> str:
        return FIXTURE_LABEL if self.run == "fixture" else SELF_RUN

    @property
    def score(self) -> float | None:
        return None if self.evaluation is None else self.evaluation.score

    def to_json(self) -> dict:
        ev = None if self.evaluation is None else {k: v for k, v in asdict(self.evaluation).items() if k != "key"}
        return {"schema": SCHEMA, "benchmark": self.benchmark, "task": self.task, "run": self.run,
                "label": self.label, "learning": self.learning, "outcome": self.outcome, "episode": self.episode,
                "score": self.score, "evaluator": ev, "reason": self.reason, "started_at": self.started_at,
                "finished_at": self.finished_at}


def line(result: Result) -> str:
    """One printed line: the benchmark's score only when its evaluator produced one; the label always."""
    shown = "no score" if result.score is None else f"score {result.score:g} ({result.evaluation.function})"
    return (f"{result.benchmark} {result.task}: product outcome {result.outcome or 'none'}; {shown}; "
            f"learning {'on' if result.learning else 'off'}; {result.label}"
            + (f"; {result.reason}" if result.reason else ""))


def write(result: Result, path) -> None:
    """Appends the result to a JSON-lines file (only a `Result`, which has passed its checks)."""
    if not isinstance(result, Result):
        raise TypeError("only a Result is stored")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(result.to_json(), sort_keys=True) + "\n")


def host() -> tuple[str, str]:
    """(system, machine) of this machine, lowercased: ("linux", "aarch64"), ("darwin", "arm64"), ..."""
    return platform.system().lower(), platform.machine().lower()


def load_json(path) -> object:
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as error:
        raise FormatError(f"{path} is not a readable JSON file ({type(error).__name__})") from None


# ---- the dry run ----------------------------------------------------------------------------------------------------
def plan(adapter, tasks, options=None, *, learning: bool = True) -> list[str]:
    """What a run would do, one line each; runs nothing, imports no benchmark."""
    options = dict(options or {})
    reason = adapter.supported()
    out = [f"{adapter.name}: {len(tasks)} task(s) in the benchmark's own format, read and checked",
           f"this machine: {'cannot run it: ' + reason if reason else 'can run it'}",
           f"learning: {'on' if learning else 'off'} (nervous.policy.Policy(learning={learning}))",
           f"scores: printed and stored only from {EVALUATOR_PACKAGES[adapter.name]}; every result is labelled "
           f"'{SELF_RUN}'"]
    for task in tasks:
        blockers = adapter.blockers(task, options)
        grants = adapter.grants(task, options) if not blockers else []
        out.append(f"- {task.id}: {task.environment} environment; objective {json.dumps(task.objective[:120])}")
        for spec in grants:
            out.append(f"    grant: nsf {shlex.join(grant_argv(spec))}")
        for blocker in blockers:
            out.append(f"    cannot be driven: {blocker}")
    return out


def dry_run(adapter, path, subset=None, options=None, *, learning: bool = True) -> list[str]:
    return plan(adapter, adapter.load(path, subset), options, learning=learning)


# ---- grants, through the owner's command ----------------------------------------------------------------------------
GRANT_KINDS = {"web": "web", "desktop": "desktop", "mobile": "mobile"}     # environment -> `nsf nervous grant` KIND


def grant_argv(spec: dict) -> list[str]:
    """The `nsf nervous grant` command (without --db) that writes an adapter's grant spec: environment, scope_value,
    risk_max, and optionally origins, note, loopback, live_session, cua and cua_secret (a Cua computer)."""
    argv = ["nervous", "grant", GRANT_KINDS[spec["environment"]], spec["scope_value"], "--up-to", spec["risk_max"]]
    if spec["risk_max"] == "irreversible":
        argv.append("--yes-irreversible")
    if spec.get("origins"):
        argv += ["--origins", ",".join(spec["origins"])]
    if spec.get("note"):
        argv += ["--note", spec["note"]]
    if spec.get("loopback"):
        argv.append("--loopback")
    if spec.get("live_session"):
        argv += ["--live-session", "--yes-live-session"]
    if spec.get("cua"):
        argv += ["--cua", spec["cua"]]
    if spec.get("cua_secret"):
        argv += ["--cua-secret", spec["cua_secret"]]
    return argv


def owner(argv: list[str], db_path) -> dict:
    """Runs one `nsf` command in this process against `db_path` and returns its JSON answer; a refusal raises
    RuntimeError with the command's own words."""
    from neuroscifi import cli
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([*argv, "--db", str(db_path), "--json"])
    if code != 0:
        raise RuntimeError(err.getvalue().strip() or f"nsf {argv[0]} {argv[1]} ended with {code}")
    return json.loads(out.getvalue())


# ---- the driver -----------------------------------------------------------------------------------------------------
@dataclass
class Services:
    """What `nervous.runner.run` reads of a worker: the database path, the clock and the lease holder."""
    db_path: object
    clock: object = time.time
    holder: str = "nsf-bench:1"


def scratch(workdir=None, now=None) -> str:
    """A new individual in a new temporary folder (under `workdir` when given), for runs that must not touch the
    owner's: one per run, shared by its tasks, so that learning on has something to learn from."""
    from neuroscifi.instance import store
    path = f"{tempfile.mkdtemp(prefix='nsf-bench-', dir=workdir)}/bench.sqlite"
    store.create(path, time.time() if now is None else now).close()
    return path


@dataclass
class Run:
    """What the product did, for the adapter's `check` (never a score)."""
    task_id: str
    episode: str | None
    outcome: str | None
    final: dict | None                    # the episode's final percept summary
    row: dict


def drive(adapter, task: Task, *, options=None, learning: bool = True, individual=None, workdir=None,
          fixture: bool = False, gateway=None, factories=None, clock=time.time) -> Result:
    """Runs one task through the product (see the module docstring). `fixture=True` is a fixture run: no benchmark
    setup or evaluator (they are not installed); `gateway` and `factories` stand in for the answer model and the
    providers in the evaluator's own tests only."""
    from neuroscifi.instance import store
    from neuroscifi.nervous import record, runner
    from neuroscifi.nervous.policy import Policy
    from neuroscifi.webcortex import orchestrator, state

    options = dict(options or {})
    started = float(clock())
    if not fixture:
        reason = adapter.supported()
        if reason is not None:
            raise Unsupported(reason)
    blockers = adapter.blockers(task, options)
    if blockers:
        return Result(adapter.name, task.id, "fixture" if fixture else "benchmark", learning, None, None, started,
                      float(clock()), reason="; ".join(blockers))
    handle = None if fixture else adapter.setup(task, options)
    path = scratch(workdir, started) if individual is None else individual
    db = store.open_existing(path)
    written = []
    was_enabled = state.get_config(db).enabled
    try:
        now = float(clock())
        if not was_enabled:
            state.set_config(db, {"enabled": True}, now)
        for spec in adapter.grants(task, options):
            written.append(owner(grant_argv(spec), path)["id"])
        submitted = orchestrator.submit(db, adapter.objective(task, options), now, mode="act", origin="cli")
        task_id = submitted["id"]
        row = runner.run(db, task_id, Services(str(path), clock), gateway=gateway, factories=factories,
                         policy=Policy(learning=learning))
        action = ((row or {}).get("result") or {}).get("action") or {}
        episode = action.get("episode")
        ep = record.episode(db, episode) if episode else None
        final = record.percept_summary(db, ep["final_digest"]) if ep and ep.get("final_digest") else None
        done = Run(task_id, episode, action.get("outcome"), final, row)
        evaluation = None if fixture else adapter.check(task, handle, done)
        return Result(adapter.name, task.id, "fixture" if fixture else "benchmark", learning, done.outcome,
                      episode, started, float(clock()), reason=action.get("reason"), evaluation=evaluation)
    finally:
        try:
            for grant_id in written:
                owner(["nervous", "revoke", grant_id], path)
            if not was_enabled and individual is not None:
                state.set_config(db, {"enabled": False}, float(clock()))
        finally:
            db.close()
            if handle is not None:
                adapter.teardown(handle)


__all__ = ["DISTRIBUTIONS", "EVALUATOR_PACKAGES", "Evaluation", "FIXTURE_LABEL", "FormatError", "Result", "Run",
           "SCHEMA", "SELF_RUN", "Services", "Task", "Unsupported", "drive", "dry_run", "evaluate", "host", "line",
           "grant_argv", "load_json", "owner", "package_version", "plan", "scratch", "write"]
