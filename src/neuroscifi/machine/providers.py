"""Service providers as data (DESIGN §6.2-6.4; package MS-18a): which runtime serves each stack service on this
computer, what it needs first, under which licence, and what it cannot promise. Level 2 of the selection: re-read at
every call, never cached (critique M8), so a Docker that comes up later, or memory a Mac does not have, is seen when
it matters.

Each adapter set gives an object with
  for_service(name) -> tuple[Provider, ...]   the candidates in the order setup tries them (never switched on its
                                              own: owner decision D23);
  availability(name, *, label)                Availability of the first candidate: "available", or why not (a
                                              memory minimum is weighed against the memory the adapter itself
                                              reads; unknown memory refuses);
  gpu(info) -> {"ok", "detail", "how"}        whether the container runtime can hand a container the NVIDIA GPU;
  fix(code, *, which) -> str | None           the command that mends a preflight code here (None: leave it out);
  priority_by_probe                           whether the model's "send priority?" answer also needs the contract's
                                              L7 row to pass on the configured endpoint (a Mac), beyond what that
                                              endpoint says of itself (owned_by == "vllm", on every machine).

A provider that has not been built says "not built yet", never "available"; nothing here claims a Mac equal to the
DGX Spark (owner decision D10)."""
from __future__ import annotations

from dataclasses import dataclass, field
import json

AVAILABLE, NOT_BUILT, OFF, BLOCKED, NONE = "available", "not built yet", "off", "blocked", "no provider"
STATUSES = (AVAILABLE, NOT_BUILT, OFF, BLOCKED, NONE)
CODES = {NOT_BUILT: "not_built", OFF: "off", BLOCKED: "blocked", NONE: "no_provider"}
GIB = 1024 ** 3                       # a Mac's memory is sold in GiB ("96 GB" is 96 GiB)
SERVICES = ("search", "model", "memory", "voice", "vision")


@dataclass(frozen=True)
class Prerequisite:
    what: str
    licence: str
    pinned: bool
    admin: bool          # asks for an administrator's password


@dataclass(frozen=True)
class Provider:
    service: str
    id: str
    runtime: str         # what runs, in plain words, with its version where one is pinned
    licence: str
    built: bool          # its package has landed (True for today's container records)
    package: str | None = None
    accelerator: str | None = None
    min_memory_gb: int | None = None
    memory_decision: str | None = None
    off: dict | None = None          # {"decision", "until", "why"}: an owner decision keeps it off
    blocked: dict | None = None      # {"decision", "until", "why"}: a control has not passed yet
    prerequisites: tuple = ()
    limitations: tuple = ()
    optional_rows: tuple = ()
    containers: bool = False         # today's container records (resources.idle) run it
    installs: tuple = ()             # what it puts on the computer ({"role", "what", "path"}, path from "~/"): data
    #                                  for the code that runs it and for an uninstall (MS-20)


@dataclass(frozen=True)
class Availability:
    status: str
    detail: str
    provider: Provider | None = None
    reasons: tuple = field(default=())
    others: int = 0                  # candidates after the first (setup never moves to one on its own: D23)

    @property
    def ok(self) -> bool:
        return self.status == AVAILABLE

    @property
    def code(self) -> str:
        return "ok" if self.ok else CODES[self.status]


def _reason(entry: dict | None) -> str:
    return f"{entry['why']} (decision {entry['decision']})" if entry else ""


def availability(providers, *, label, machine="this computer", this="this computer",
                 memory_total_bytes=None) -> Availability:
    """Whether the first candidate can serve here, in words. `label` names the service ("the local model"); every
    reason that applies is said, the first one deciding the status. A candidate with a memory minimum is refused when
    `memory_total_bytes` is below it, and also when it is unknown (None, or an Unreadable): never served on a guess."""
    if not providers:
        return Availability(NONE, f"{label} has no provider for {machine} yet")
    first = providers[0]
    reasons = []                     # (status, why)
    if first.off:
        reasons.append((OFF, _reason(first.off)))
    if first.blocked:
        reasons.append((BLOCKED, _reason(first.blocked)))
    if first.min_memory_gb:
        need = f"{label} needs at least {first.min_memory_gb} GiB (decision {first.memory_decision})"
        if not isinstance(memory_total_bytes, int) or isinstance(memory_total_bytes, bool):
            why = getattr(memory_total_bytes, "reason", None)
            reasons.append((OFF, f"how much memory {this} has cannot be read" + (f" ({why})" if why else "")
                                 + f", and {need}"))
        elif memory_total_bytes < first.min_memory_gb * GIB:
            reasons.append((OFF, f"{this} has {memory_total_bytes / GIB:.0f} GiB of memory and {need}"))
    if not first.built:
        packages = [p.strip() for p in first.package.split(",")]
        detail = (f"{label} is not built for {machine} yet: " + (f"package {packages[0]} builds it" if len(packages) == 1
                  else f"packages {', '.join(packages[:-1])} and {packages[-1]} build it"))
        if reasons:
            detail += "; once built, it stays off " + "; ".join(why if why.startswith("until ") else f"as {why}"
                                                                for _, why in reasons)
        return Availability(NOT_BUILT, detail, first, (NOT_BUILT, *(status for status, _ in reasons)))
    if reasons:
        word = "blocked" if reasons[0][0] == BLOCKED else "off"
        return Availability(reasons[0][0], f"{label} is {word} on {machine} " + "; ".join(
            why if why.startswith("until ") else f"as {why}" for _, why in reasons),
                            first, tuple(status for status, _ in reasons))
    return Availability(AVAILABLE, f"{label} can be served by {first.runtime}", first, others=len(providers) - 1)


def _strings(value, where) -> tuple:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ValueError(f"{where} must be a list of sentences")
    return tuple(value)


def _installs(value, where) -> tuple:
    """What a provider puts on the computer: [{"role", "what", "path"}], each path under the home folder ("~/...",
    no "..")."""
    if not isinstance(value, list):
        raise ValueError(f"{where}: installs must be a list")
    out = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"role", "what", "path"} or \
                not all(isinstance(v, str) and v for v in item.values()):
            raise ValueError(f"{where}: an install names its role, what it is and its path")
        if not item["path"].startswith("~/") or ".." in item["path"].split("/"):
            raise ValueError(f"{where}: an install's path is under the home folder (~/...), not {item['path']!r}")
        if any(c in item["path"] for c in "*?[]{}"):
            raise ValueError(f"{where}: an install's path names one path, with no pattern characters: {item['path']!r}")
        out.append(dict(item))
    return tuple(out)


def _decision(value, where):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"decision", "until", "why"} or \
            not all(isinstance(v, str) and v for v in value.values()):
        raise ValueError(f"{where} must name its decision, what it waits for and why")
    return dict(value)


def from_data(data) -> dict:
    """{service: (Provider, ...)} from providers.json's object, checked (ValueError with the broken entry)."""
    if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("services"), dict):
        raise ValueError("providers.json must be version 1 with a services object")
    out = {}
    for service, entries in data["services"].items():
        if service not in SERVICES or not isinstance(entries, list):
            raise ValueError(f"providers.json: {service!r} is not a stack service with a list of candidates")
        found = []
        for entry in entries:
            where = f"providers.json: {service}/{entry.get('id') if isinstance(entry, dict) else entry!r}"
            if not isinstance(entry, dict):
                raise ValueError(f"{where} is not an object")
            for key in ("id", "runtime", "licence"):
                if not isinstance(entry.get(key), str) or not entry[key]:
                    raise ValueError(f"{where}: {key} must be a non-empty string")
            if not isinstance(entry.get("built"), bool):
                raise ValueError(f"{where}: built must be true or false")
            if not entry["built"] and not (isinstance(entry.get("package"), str) and entry["package"]):
                raise ValueError(f"{where}: a provider not built yet names the package that builds it")
            prerequisites = []
            for item in entry.get("prerequisites", []):
                if not isinstance(item, dict) or set(item) != {"what", "licence", "pinned", "admin"} or \
                        not isinstance(item["pinned"], bool) or not isinstance(item["admin"], bool):
                    raise ValueError(f"{where}: a prerequisite names what, licence, pinned and admin")
                prerequisites.append(Prerequisite(**item))
            minimum = entry.get("min_memory_gb")
            if minimum is not None and (not isinstance(minimum, int) or not entry.get("memory_decision")):
                raise ValueError(f"{where}: a memory minimum is whole GB and names its decision")
            known = {"id", "runtime", "licence", "built", "package", "accelerator", "min_memory_gb",
                     "memory_decision", "off", "blocked", "prerequisites", "limitations", "optional_rows",
                     "containers", "installs"}
            if set(entry) - known:
                raise ValueError(f"{where}: unknown keys {sorted(set(entry) - known)}")
            found.append(Provider(
                service=service, id=entry["id"], runtime=entry["runtime"], licence=entry["licence"],
                built=entry["built"], package=entry.get("package"), accelerator=entry.get("accelerator"),
                min_memory_gb=minimum, memory_decision=entry.get("memory_decision"),
                off=_decision(entry.get("off"), f"{where}: off"),
                blocked=_decision(entry.get("blocked"), f"{where}: blocked"),
                prerequisites=tuple(prerequisites),
                limitations=_strings(entry.get("limitations", []), f"{where}: limitations"),
                optional_rows=_strings(entry.get("optional_rows", []), f"{where}: optional_rows"),
                containers=entry.get("containers") is True, installs=_installs(entry.get("installs", []), where)))
        out[service] = tuple(found)
    return out


def read(path) -> dict:
    with open(path, encoding="utf-8") as handle:
        return from_data(json.load(handle))
