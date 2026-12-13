"""`nsf check`: is NeuroSciFi ready for its first question?

Reads what `nsf setup` recorded (~/.config/neuroscifi/setup.json) and looks at each part, one plain line each:
"ready", "needs attention" (with the command that fixes it) or "left out" (a part the install does not include).

  setup         the setup record: which install (standard or core) and the parts left out
  individual    the individual opens and is kept safe (the checks of `nsf doctor --db`, read only)
  console       the owner console can start: its parts load and its port is free (or NeuroSciFi's console already
                answers on it)
  pocket        Pocket can start: its parts load, its certificate is present, unexpired and valid for the address
                it listens on, that address is still this machine's, and its ports are free
  search, model, memory, voice
                each service the install includes runs and answers (`nsf services status`, read only)
  first answer  with a model configured, one short real question through the same gateway the agent uses, and the
                answer printed; without one, answers are extractive (from your own records and the sources found)
                until a model is configured
  example       without a model: one small sample task, run offline on a separate example individual in a
                temporary folder (never yours) and removed afterwards: a bundled example file is kept by the
                artifact store and the question about it answered from what the store measures in it, with the
                evidence shown; nothing enters your memory and nothing is sent over the network

It never starts, stops or downloads anything, and writes nothing but the token ledger's row of that one question
(--no-ask leaves the question out); a port held by a program of yours is asked who it is (one HEAD request). Without
--db the individual is the setup record's. Exit code 0: ready; 3: ready, but a part needs attention; 2: not ready (no
setup yet, or the individual cannot be opened).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import unicodedata

from .agent_words import words

READY, ATTENTION, LEFT_OUT = "ready", "needs attention", "left out"
ASK_SECONDS = 30.0
FIRST_QUESTION = "Say hello to your owner in one short sentence."
REINSTALL = "install NeuroSciFi's packages again: uv pip install -e '.[web,crypto]' in its folder"
# The bundled sample of the example task (v1 R-d): a fixed file and question; the answer's numbers come from the run.
EXAMPLE = {"name": "example-rainfall.csv",
           "data": b"day,rain_mm\nMon,2.5\nTue,0\nWed,12\nThu,4.5\nFri,0\nSat,1\nSun,3\n",
           "question": "How much rain fell on an average day of this example week, and what was the most in one day?",
           "column": "rain_mm", "unit": "mm", "rows": "days"}
EXAMPLE_SAID = ("Example (a sample task run offline on a separate example individual, which was removed afterwards; "
                "nothing entered your memory):")
EXTRACTIVE = words("no model is configured, so {agent} answers extractively (from your own records and the sources "
                   "found) until one is")


def register(sub):
    p = sub.add_parser("check", help="is NeuroSciFi ready for its first question? (reads only; one short question "
                                     "to the model)",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", type=Path, help="the individual's database (default: the setup record's)")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    p.add_argument("--no-ask", action="store_true", help="do not ask the model the first question (whether it "
                                                         "answers is still checked)")
    p.set_defaults(handler=_main)


def _plain(text) -> str:
    """Text from elsewhere (a model's answer, an error) without control or format characters: printed as it is, an
    escape sequence could move the cursor or recolour the terminal, and a bidi override could reorder the line."""
    return "".join(" " if ch in "\t\n\r" else ch for ch in str(text)
                   if ch in "\t\n\r" or unicodedata.category(ch)[0] != "C")


def _item(name, status, detail, fix=None, **extra) -> dict:
    return {"check": name, "status": status, "detail": _plain(detail), "fix": None if fix is None else _plain(fix),
            **extra}


def _short(path) -> str:
    text, home = str(path), str(Path.home())
    return "~" + text[len(home):] if home not in ("", "/") and (text == home or text.startswith(home + "/")) else text


def port_users(port) -> set | None:
    """The user ids listening on `port` (empty: free; None: cannot be told). Tests replace it."""
    from .resources import monitor
    return monitor.listener_uids(port)


def answers_as_neuroscifi(host, port, tls=False) -> bool:
    """Whether the program on host:port says it is NeuroSciFi's console or Pocket (the Server header of one HEAD
    request, a certificate not checked: only the name is read). Tests replace it."""
    import http.client
    import ssl
    try:
        if tls:
            context = ssl.create_default_context()
            context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
            conn = http.client.HTTPSConnection(host, port, timeout=3, context=context)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=3)
        try:
            conn.request("HEAD", "/")
            server = conn.getresponse().getheader("Server") or ""
        finally:
            conn.close()
    except (OSError, http.client.HTTPException, ValueError):
        return False
    return server.startswith(("nsf-console", "NeuroSciFi"))


def _port(port, what, host="127.0.0.1", tls=False) -> tuple[str, str]:
    """(status, words) for one port a part listens on: free, NeuroSciFi's own already (it answers as NeuroSciFi),
    held by another program of this account, or by another account's."""
    users = port_users(port)
    if users is None:
        return READY, f"port {port} could not be checked"
    if not users:
        return READY, f"port {port} is free"
    if users == {os.getuid()}:
        if answers_as_neuroscifi({"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host), port, tls):
            return READY, f"NeuroSciFi already answers on port {port}"
        return ATTENTION, f"port {port}, which {what} listens on, is in use by a program of yours (NeuroSciFi?)"
    return ATTENTION, f"port {port}, which {what} listens on, is in use by another account's program"


def _flag(argv, name, default=None):
    try:
        return argv[argv.index(name) + 1]
    except (ValueError, IndexError):
        return default


# ---- the checks -----------------------------------------------------------------------------------------------------

def _individual(path: Path) -> tuple[dict, bool]:
    """(the line, fatal): the doctor's read-only checks of the individual."""
    from .acceptance import doctor
    shown = _short(path)
    checks = {c["name"]: c for c in doctor.database_checks(path)}
    if "database" in checks:
        missing = not path.exists()
        return _item("individual", ATTENTION, f"there is no individual at {shown}" if missing else
                     f"{shown} cannot be read as an individual", "nsf setup" if missing else f"nsf doctor --db {shown}"
                     ), True
    if checks.get("instance", {}).get("status") == "fail":
        return _item("individual", ATTENTION, f"{shown} is not a NeuroSciFi individual", "nsf setup --db PATH "
                     "(another place)"), True
    if checks.get("schema_version", {}).get("status") == "fail":
        return _item("individual", ATTENTION, f"{shown} was written by a newer NeuroSciFi", "update NeuroSciFi "
                     "(run the installer again)"), True
    if checks.get("integrity", {}).get("status") == "fail":
        return _item("individual", ATTENTION, f"{shown} is damaged ({checks['integrity']['detail']})",
                     f"nsf doctor --db {shown}"), True
    note = None
    encryption = checks.get("encryption") or {}
    if encryption.get("status") == "ok":
        note = "its folder is on an encrypted disk"
    elif str(encryption.get("detail", "")).startswith("unknown: no dm-crypt evidence"):
        note = "its folder is not on a disk this computer shows as encrypted; for real use keep it on one"
    mode = checks.get("file_mode", {})
    if mode.get("status") == "fail":
        return _item("individual", ATTENTION, f"other accounts can read {shown}", f"chmod 600 {shown}"), False
    if checks.get("free_space", {}).get("status") == "fail":
        return _item("individual", ATTENTION, f"the disk of {shown} is too full: learning is paused",
                     "free some disk space"), False
    return _item("individual", READY, f"{shown} opens and is kept safe", note=note), False


def _console(services) -> dict:
    from importlib import import_module
    try:
        server = import_module("neuroscifi.console.server")
    except Exception as error:                      # a part that cannot load: said, never a traceback
        return _item("console", ATTENTION, f"the owner console cannot load ({type(error).__name__}: {error})",
                     REINSTALL)
    argv = services.get("console") or []
    port = int(_flag(argv, "--port", server.DEFAULT_PORT))
    status, said = _port(port, "the owner console", _flag(argv, "--bind", "127.0.0.1"))
    return _item("console", status, f"the owner console can start ({said})" if status == READY else said,
                 None if status == READY else f"stop the program on port {port}")


def _bindable(address) -> bool:
    """Whether `address` is one of this machine's (a socket can be bound to it). Nothing listens, nothing is sent."""
    if address in ("0.0.0.0", "::", ""):
        return True
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_STREAM) as probe:
            probe.bind((address, 0))
    except OSError:
        return False
    return True


def _pocket(services) -> dict:
    from importlib import import_module
    argv = services.get("pocket")
    if not argv:
        return _item("pocket", ATTENTION, "Pocket is not set up", "nsf setup")
    try:
        import_module("neuroscifi.pocket.server")
        from .pocket import tls
        tls._crypto()
    except Exception as error:
        return _item("pocket", ATTENTION, f"Pocket cannot load ({type(error).__name__}: {error})", REINSTALL)
    cert = Path(_flag(argv, "--cert", ""))
    key = Path(_flag(argv, "--key", ""))
    bind = _flag(argv, "--bind", "127.0.0.1")
    try:
        seen = tls.status(cert.parent, ca_dir=tls.DEFAULT_CA_DIR)
    except Exception as error:
        return _item("pocket", ATTENTION, f"Pocket's certificate cannot be read ({type(error).__name__})",
                     "nsf setup")
    server = seen.get("server")
    if not server or not key.is_file():
        return _item("pocket", ATTENTION, f"Pocket's certificate is missing in {_short(cert.parent)}", "nsf setup")
    if server["expires_in_days"] <= 0:
        return _item("pocket", ATTENTION, f"Pocket's certificate expired on {server['not_after'][:10]}", "nsf setup")
    if "ca" in seen and server.get("verifies_against_ca") is not True:
        return _item("pocket", ATTENTION, "Pocket's certificate does not chain to your own certificate authority",
                     "nsf setup")
    if bind not in ("0.0.0.0", "::") and bind not in server["names"]:
        return _item("pocket", ATTENTION, f"Pocket's certificate does not cover {bind}, the address it listens on",
                     "nsf setup")
    if not _bindable(bind):
        return _item("pocket", ATTENTION, f"this machine no longer has the address {bind} Pocket was set up for "
                     "(the network may have given it another one)", "nsf setup")
    said, running = [], False
    for port in (int(_flag(argv, "--port", 0)), int(_flag(argv, "--setup-port", 0))):
        if port:
            if running and port_users(port) == {os.getuid()}:
                said.append(f"its setup page already listens on port {port}")    # the same Pocket's own page
                continue
            status, text = _port(port, "Pocket", bind, tls=True)
            if status != READY:
                return _item("pocket", status, text, f"stop the program on port {port}")
            running = text.startswith("NeuroSciFi already answers")
            said.append(text)
    return _item("pocket", READY, f"Pocket can start on {bind} (certificate valid for {server['expires_in_days']} more "
                 f"days; {', '.join(said) or 'its ports are free'})")


def _services(found, db_path) -> list[dict]:
    from . import stack
    from .setup_cli import stack_host
    out, host = [], None
    from .stack.services import ON_DEMAND
    for name in stack.NAMES + ON_DEMAND:
        label = stack.STACK[name].label
        if sys.platform == "darwin" and name not in found["stack"] and name not in (found.get("on_demand") or ()):
            if found["record"] is not None and found.get("version") != 1:   # the beta on a Mac: never installable
                out.append(_item(name, LEFT_OUT, f"not on a Mac: {label} needs Docker with an NVIDIA GPU"
                                 + ("; answers come from the model server setup found, if any (first answer)"
                                    if name == "model" else "")))
            continue
        if name in ON_DEMAND and name not in (found.get("on_demand") or ()):
            if found["record"] is not None and found.get("version") != 1:
                out.append(_item(name, LEFT_OUT, f"not installed by this setup (nsf setup --with {name} adds {label})"))
            continue
        if name not in ON_DEMAND and name not in found["stack"]:
            if found["profile"] == "core" and name not in (found["without"] or ()):
                why = f"not part of the core install (nsf setup --with {name} adds {label})"
            else:
                why = f"left out as you chose (nsf setup --with {name} brings {label} back)"
            out.append(_item(name, LEFT_OUT, why))
            continue
        if host is None:
            host = stack_host()
            host.has_record = True
        try:
            seen = stack.status(name, host, db=str(db_path) if db_path else None)
        except Exception as error:        # a status that cannot be read is said, never a traceback
            out.append(_item(name, ATTENTION, f"{label} cannot be looked at ({type(error).__name__})",
                             f"nsf services status {name}"))
            continue
        if seen["state"] in ("ready", "unloaded") or (name in ON_DEMAND and seen["state"] == "stopped"):
            out.append(_item(name, READY, seen["detail"]))
        else:
            out.append(_item(name, ATTENTION, f"{label}: {seen['plain']}" + (
                "" if seen["detail"] in seen["plain"] else f" ({seen['detail']})"), seen.get("fix")))
    return out


def _first_answer(db_path, found, ask) -> tuple[dict, str | None]:
    """(the line, the answer's text or None)."""
    from .inference import config as iconfig
    from .inference.gateway import Gateway, InferenceError
    wanted = "model" in found["stack"]
    try:
        conn = sqlite3.connect(f"{Path(db_path).absolute().as_uri()}?mode=ro", uri=True)
    except sqlite3.Error as error:
        return _item("first answer", ATTENTION, f"the model settings cannot be read ({error})", "nsf llm status"), None
    try:
        cfg = iconfig.get_config(conn)
        if not cfg.configured:
            if wanted:
                return _item("first answer", ATTENTION, EXTRACTIVE, "nsf setup", extractive=True), None
            return _item("first answer", LEFT_OUT, EXTRACTIVE + " (nsf llm config --url URL)", extractive=True), None
        fix = "nsf services start model" if wanted else "nsf llm status"
        gw = Gateway.from_db(conn, Path(db_path))
        gw.wake = False            # looking leaves no wake request behind, not even when the model refuses
        health = gw.health()
        if health.get("idle_unloaded"):
            return _item("first answer", READY, f"{health['reason']}"), None
        if health["state"] != "ready":
            if health["state"] == "unauthorised":
                fix = "put the endpoint's API key in ~/.config/neuroscifi/inference/api_key (0600)"
            return _item("first answer", ATTENTION, f"the model at {cfg.base_url} does not answer ({health['state']}: "
                         f"{health['reason']})", fix), None
        if not ask:
            return _item("first answer", READY, f"the model {health['model']} answers at {cfg.base_url} (not asked: "
                         "--no-ask)"), None
        # this check starts nothing: no reload by the idle policy, no wake request, no retry
        gw.db_path, gw.wake, gw.cfg.max_retries = None, False, 0
        messages = [{"role": "system", "content": "You are the owner's own AI agent, running on the owner's machine. "
                                                  "Answer in one short, friendly sentence."},
                    {"role": "user", "content": FIRST_QUESTION}]
        try:
            result = gw.chat(messages, purpose="first_answer", max_tokens=80, timeout=ASK_SECONDS)
        except InferenceError as error:
            return _item("first answer", ATTENTION, f"the model did not answer the first question ({error.code}: "
                         f"{error})", fix), None
        text = " ".join(_plain(result.text or "").split())[:400]
        if not text:
            return _item("first answer", ATTENTION, "the model answered with nothing", fix), None
        return _item("first answer", READY, f"{result.model} answered in {result.latency_ms / 1000:.1f} s",
                     model=_plain(result.model), latency_ms=result.latency_ms), text
    finally:
        conn.close()


def _number(value) -> str:
    return f"{value:g}" if float(value).is_integer() else f"{value:.1f}"


def _example() -> tuple[dict, dict | None]:
    """(the line, the example or None): one small task run entirely offline on a separate example individual made in
    a new temporary folder (never the owner's individual, never its folder). The bundled file EXAMPLE is kept by the
    artifact store (detected, decoded, its bytes kept and read back against their hash) and the question answered
    from the measurements the store derives from it (artifacts.store.facts): no model, no network, no service. The
    folder and the example individual in it are removed however this ends."""
    import shutil
    import tempfile
    import time
    from .artifacts import store as artifacts
    from .instance import store
    folder = Path(tempfile.mkdtemp(prefix="nsf-example-"))
    try:
        now = time.time()
        db = store.create(folder / "example.sqlite", now, note="nsf check: example individual")
        try:
            record = artifacts.add(db, EXAMPLE["data"], name=EXAMPLE["name"], now=now)
            measured = artifacts.facts(db, record.id)
        finally:
            db.close()
    except Exception as error:                      # said, never a traceback
        return _item("example", ATTENTION, f"the example task did not run ({type(error).__name__}: {error})",
                     REINSTALL), None
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    found = [f for f in measured.get("facts") or () if f["name"] == "column"
             and f["value"].get("column") == EXAMPLE["column"] and f["value"].get("count")]
    if not measured.get("decoded") or not found:
        return _item("example", ATTENTION, f"the example file could not be read as a table ({measured.get('error')})",
                     REINSTALL), None
    column, how = found[0]["value"], found[0]["how"]
    unit, rows = EXAMPLE["unit"], EXAMPLE["rows"]
    answer = (f"{_number(column['mean'])} {unit} on an average day over {column['count']} {rows}; the most in one "
              f"day was {_number(column['max'])} {unit}.")
    detected = record.index.get("detected") or {}
    evidence = [f"the example file {EXAMPLE['name']} ({record.size} bytes, sha256 {record.sha256[:12]}…), kept by "
                "the artifact store and read back with its hash checked",
                f"read as a {record.format} table: " + "; ".join(detected.get("reasons") or [record.family]),
                f"the column {column['column']}: {column['count']} values, {column['missing']} missing; mean "
                f"{column['mean']:.4g} and largest {column['max']:g} ({how.split(';')[0]})"]
    example = {"label": "example", "question": EXAMPLE["question"], "answer": answer, "evidence": evidence,
               "removed": not folder.exists()}
    return _item("example", READY, "a sample task ran offline on a separate example individual, removed afterwards"
                 ), example


# ---- the run --------------------------------------------------------------------------------------------------------

def run(a) -> dict:
    from .setup_record import read_setup_record, setup_record_path
    from .stack.cli import read_record
    record_path = setup_record_path()
    found = read_record(record_path)
    report = {"ready": False, "status": "not ready", "exit": 2, "record": found["record"], "profile": found["profile"],
              "db": None, "checks": [], "first_answer": None, "example": None}
    checks = report["checks"]
    db = a.db or (Path(found["db"]) if found["db"] else None)
    if found["record"] is None:
        why = found.get("problem") or f"NeuroSciFi is not set up yet (no setup record at {_short(record_path)})"
        refused = str(found.get("problem") or "").startswith("the setup record is not used")
        checks.append(_item("setup", ATTENTION, why, f"chmod 600 {_short(record_path)}" if refused else "nsf setup"))
        if db is not None:          # --db: that individual is still looked at; without a setup, nothing more is
            db = Path(db).expanduser().absolute()
            report["db"] = str(db)
            checks.append(_individual(db)[0])
        return report
    elif found["version"] == 1:
        checks.append(_item("setup", ATTENTION, "this setup is from an earlier version", "nsf setup"))
    else:
        kind = "core install" if found["profile"] == "core" else "standard install"
        from .stack.services import NAMES, ON_DEMAND
        left = [name for name in found["without"] or () if name not in NAMES + ON_DEMAND]
        checks.append(_item("setup", READY, f"{kind}, set up by nsf setup" + (
            f" ({', '.join(left)} left out as you chose)" if left else "")))
    db = Path(db).expanduser().absolute()
    report["db"] = str(db)
    line, fatal = _individual(db)
    checks.append(line)
    if fatal:
        return report
    services = {}
    if found["record"] is not None:
        try:
            raw = read_setup_record(record_path)
            services = {s["name"]: [str(x) for x in s["argv"]] for s in raw.get("services") or ()
                        if isinstance(s, dict) and isinstance(s.get("argv"), list)}
        except Exception:
            services = {}
    checks.append(_console(services))
    checks.append(_pocket(services))
    checks.extend(_services(found, db))
    line, text = _first_answer(db, found, not a.no_ask)
    checks.append(line)
    report["first_answer"] = text
    if line.get("extractive"):          # no model: a first success all the same, on an example individual
        line, report["example"] = _example()
        checks.append(line)
    attention = [c for c in checks if c["status"] == ATTENTION]
    report.update(ready=True, status="needs attention" if attention else "ready", exit=3 if attention else 0)
    return report


def _print(report):
    print("NeuroSciFi check: is it ready for its first question?")
    for c in report["checks"]:
        print(f"  {c['check']:<13} {c['status']:<16} {c['detail']}")
        if c.get("note"):
            print(f"  {'':<13} {'':<16} Note: {c['note']}.")
    if report["first_answer"]:
        print("\n" + words("{Agent}: ") + report["first_answer"])
    if report.get("example"):
        example = report["example"]
        print(f"\n{EXAMPLE_SAID}\n  Question  {example['question']}\n  Answer    {example['answer']}")
        for n, line in enumerate(example["evidence"]):
            print(f"  {'Evidence' if n == 0 else '':<9} {line}")
    attention = [c for c in report["checks"] if c["status"] == ATTENTION]
    if report["exit"] == 2:
        first = attention[0] if attention else {"detail": "it is not set up", "fix": "nsf setup"}
        print(f"\nNeuroSciFi is not ready: {first['detail']}.\n  Run: {first['fix']}")
    elif attention:
        print(f"\nNeuroSciFi can start, but {'a part needs' if len(attention) == 1 else 'some parts need'} attention:")
        for c in attention:
            print(f"  {c['check']:<13} {c['detail']}." + (f"\n  {'':<13} Run: {c['fix']}" if c.get("fix") else ""))
    else:
        print("\nNeuroSciFi is ready for its first question.")


def _main(a):
    try:
        report = run(a)
    except KeyboardInterrupt:
        print("\nnsf check: stopped (Ctrl-C). Nothing was changed.", file=sys.stderr)
        return 130
    if a.json:
        print(json.dumps(report, indent=2, sort_keys=True, default=str))
    else:
        _print(report)
    return report["exit"]
