"""OSWorld (and OSWorld-Verified's task shape) through the product (NERVOUS SPEC 17.7; tech-research 8.1;
https://github.com/xlang-ai/OSWorld, Apache-2.0).

The task format is OSWorld's own example file (`evaluation_examples/examples/<domain>/<id>.json`): `id`, `snapshot`,
`instruction`, `source`, `config` (a list of `{type, parameters}` setup steps the benchmark runs in its virtual
machine), `trajectory`, `related_apps`, `evaluator` (`func`, a name or a list of names of OSWorld's metric functions,
`infeasible` for a task that cannot be done; `result` and `expected` getters; `conj` for a list). A meta file
(`evaluation_examples/test_all.json`, `test_small.json`, `test_nogdrive.json`: domain -> [id]) names a set of them; the
examples are read beside it under `examples/<domain>/<id>.json`.

Mapping onto the product:
- objective: the task's `instruction`, as written;
- environment: `desktop`, one `application` grant for the task's one related application (APPLICATIONS: OSWorld's
  app word -> the accessible application name in the virtual machine, which is this adapter's reading and is NOT
  verified on OSWorld's image; `options["applications"]` overrides it), highest risk `irreversible` (the machine is
  the benchmark's own snapshot, reverted by `reset`);
- the machine is reached as a Cua computer (organs/cua.py: the Cua Driver inside the VM, its MCP endpoint published to
  this machine's loopback, `options["cua"]`, and the stored secret that is its key, `options["cua_secret"]`): both go
  into the grant's specification (`cua`, `cua_secret`, nervous/grants.py), which accepts a loopback URL only;
- success: OSWorld's own `desktop_env.desktop_env.DesktopEnv.evaluate()` after `reset(task_config=...)` ran the
  task's `config` steps.

Blockers (`blockers`), said, never worked around:
- no Cua computer given (`options["cua"]` absent): the task has no machine to act on. Authority still asks a desktop
  input operation for `live_session` (it cannot tell a Cua computer from the owner's session), so the grant sets it:
  on a Cua grant the session is the benchmark machine's;
- a task of several applications, or of the whole desktop (domain `os`, or no related app): one place per task;
- an `infeasible` task: its success is the agent saying so (OSWorld's FAIL action), which the product's report does
  not produce.

`supported()`: on Linux aarch64 "OSWorld's virtual machines are x86 only" (its Docker provider fetches x86 images;
VMware picks the ARM image only on macOS); elsewhere `desktop_env` must import.
"""

from __future__ import annotations

from pathlib import Path

from . import common

NAME = "osworld"
APPLICATIONS = {"chrome": "Google Chrome", "gimp": "GNU Image Manipulation Program",
                "libreoffice_calc": "LibreOffice Calc", "libreoffice_impress": "LibreOffice Impress",
                "libreoffice_writer": "LibreOffice Writer", "thunderbird": "Thunderbird", "vlc": "VLC media player",
                "vs_code": "Visual Studio Code"}
REQUIRED = {"id": str, "instruction": str, "config": list, "evaluator": dict}
UNSUPPORTED_HERE = ("OSWorld cannot run on this machine: its virtual machines are x86 only on Linux; run it on the "
                    "Mac Studio (VMware Fusion with OSWorld's ARM image) or an x86 machine")
NOT_INSTALLED = ("OSWorld is not installed in this Python: clone xlang-ai/OSWorld, `pip install -r requirements.txt`, "
                 "and give the virtual machine's path or provider")
INFEASIBLE = "an infeasible task succeeds when the agent declares it impossible, which the product's report does not"


def _check(record, source) -> common.Task:
    if not isinstance(record, dict):
        raise common.FormatError(f"{source}: an OSWorld task is a JSON object")
    for key, kind in REQUIRED.items():
        if not isinstance(record.get(key), kind):
            raise common.FormatError(f"{source}: `{key}` must be {kind.__name__}")
    for step in record["config"]:
        if not isinstance(step, dict) or not isinstance(step.get("type"), str) or not isinstance(
                step.get("parameters"), dict):
            raise common.FormatError(f"{source}: each `config` step is {{type, parameters}}")
    func = record["evaluator"].get("func")
    names = func if isinstance(func, list) else [func]
    if not names or not all(isinstance(n, str) and n for n in names):
        raise common.FormatError(f"{source}: `evaluator.func` names OSWorld's metric function(s)")
    if names != ["infeasible"] and "result" not in record["evaluator"]:
        raise common.FormatError(f"{source}: `evaluator.result` says what the metric reads")
    apps = record.get("related_apps", [])
    if not isinstance(apps, list) or not all(isinstance(a, str) for a in apps):
        raise common.FormatError(f"{source}: `related_apps` is a list of app words")
    return common.Task(NAME, record["id"], record["instruction"], "desktop", record, str(source))


class OSWorld:
    name = NAME

    def supported(self) -> str | None:
        system, machine = common.host()
        if system == "linux" and machine in ("aarch64", "arm64"):
            return UNSUPPORTED_HERE
        try:
            import desktop_env  # noqa: F401
        except ImportError:
            return NOT_INSTALLED
        return None

    def load(self, path, subset=None) -> list[common.Task]:
        data = common.load_json(path)
        path = Path(path)
        if isinstance(data, dict) and "instruction" in data:
            tasks = [_check(data, path)]
        elif isinstance(data, dict) and all(isinstance(v, list) for v in data.values()):
            tasks = []
            for domain, ids in data.items():
                for task_id in ids:
                    if not isinstance(task_id, str):
                        raise common.FormatError(f"{path}: the ids of {domain} are strings")
                    file = path.parent / "examples" / domain / f"{task_id}.json"
                    tasks.append(_check(common.load_json(file), file))
        else:
            raise common.FormatError(f"{path}: neither an OSWorld example nor a meta file (domain -> [id])")
        if subset:
            wanted = {str(s) for s in subset}
            tasks = [t for t in tasks if t.id in wanted]
        return tasks

    def blockers(self, task: common.Task, options) -> list[str]:
        out = []
        apps = task.raw.get("related_apps") or []
        if len(set(apps)) != 1 or apps[0] == "os":
            out.append("it is not one application (related_apps: " + (", ".join(apps) or "none")
                       + "), and the product acts in one place per task")
        elif apps[0] not in APPLICATIONS and apps[0] not in (options.get("applications") or {}):
            out.append(f"no accessible name is known for {apps[0]} (pass applications)")
        func = task.raw["evaluator"].get("func")
        if func == "infeasible" or (isinstance(func, list) and "infeasible" in func):
            out.append(INFEASIBLE)
        if not options.get("cua"):
            out.append("no Cua computer endpoint given (cua: the loopback MCP URL of the driver inside the VM)")
        return out

    def grants(self, task: common.Task, options) -> list[dict]:
        apps = task.raw.get("related_apps") or []
        if len(apps) != 1:
            return []
        name = (options.get("applications") or {}).get(apps[0]) or APPLICATIONS.get(apps[0])
        if not name:
            return []
        spec = {"environment": "desktop", "scope_value": name, "risk_max": "irreversible", "origins": ["cli"],
                "live_session": True, "note": f"OSWorld task {task.id[:40]}"}
        if options.get("cua"):
            spec["cua"] = options["cua"]
            if options.get("cua_secret"):
                spec["cua_secret"] = options["cua_secret"]
        return [spec]

    def objective(self, task: common.Task, options) -> str:
        return task.objective

    def setup(self, task: common.Task, options):
        from desktop_env.desktop_env import DesktopEnv
        env = DesktopEnv(provider_name=options.get("provider", "vmware"), path_to_vm=options.get("path_to_vm"),
                         action_space="pyautogui", headless=True, require_a11y_tree=True)
        env.reset(task_config=task.raw)
        return env

    def check(self, task: common.Task, handle, run: common.Run) -> common.Evaluation:
        return common.evaluate(NAME, handle.evaluate)

    def teardown(self, handle) -> None:
        handle.close()


__all__ = ["APPLICATIONS", "NAME", "OSWorld"]
