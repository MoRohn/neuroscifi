"""WebArena (and WebArena-Verified's task shape) through the product (NERVOUS SPEC 17.7; tech-research 8.2;
https://github.com/web-arena-x/webarena, Apache-2.0).

The task format is WebArena's own config file (`config_files/<task_id>.json`, or the list `test.raw.json`): `sites`,
`task_id`, `require_login`, `storage_state`, `start_url` (with the site placeholders `__SHOPPING__`,
`__SHOPPING_ADMIN__`, `__REDDIT__`, `__GITLAB__`, `__WIKIPEDIA__`, `__MAP__`, `__HOMEPAGE__`, several URLs joined by
` |AND| `), `geolocation`, `intent_template`, `instantiation_dict`, `intent`, `require_reset`, `eval` (`eval_types`
among `string_match`, `url_match`, `program_html`; `reference_answers`, `reference_url`, `program_html`, ...),
`intent_template_id`.

Mapping onto the product:
- objective: the task's `intent`, followed by the start page's path when it is not the site's root ("Start at the
  page PATH of the site."); never the address itself (the submission's privacy screen refuses an IP address in an
  objective, and the grant already names the site: the product's model goes to the granted origin first);
- environment: `web`; one `domain` grant per site host:port (from the site variables WebArena's README exports:
  SHOPPING, SHOPPING_ADMIN, REDDIT, GITLAB, WIKIPEDIA, MAP, HOMEPAGE, or `options["sites"]`), `loopback` when the
  host is loopback; highest risk `irreversible` (the site is the benchmark's own disposable copy, reset between runs);
- success: WebArena's own `evaluation_harness.evaluator_router(config_file)`, called with a one-action trajectory (the
  stop action, `browser_env.actions.create_stop_action`) and a Playwright page of the evaluator's own opened at the
  product's final address (the episode's final percept) with the task's storage state.

Blockers (`blockers`), said, never worked around:
- `string_match` tasks: the product's action report is a fixed sentence (nervous/report.py) and carries no free-text
  answer, which string_match reads from the stop action;
- `fuzzy_match` answers: WebArena's evaluator asks a hosted model to judge them;
- tasks on several sites: the product acts in one place per task (one grant is chosen);
- `require_login` tasks unless `options["logged_in"]`: the grant's browser profile must already be logged in to the
  site (importing WebArena's `storage_state` into the product's profile is not built);
- a site address that is not set.

`supported()`: on Linux aarch64 "its site images are amd64 only"; elsewhere WebArena's packages (`browser_env`,
`evaluation_harness`) must import.
"""

from __future__ import annotations

import ipaddress
import os
from urllib.parse import urlsplit

from . import common

NAME = "webarena"
SITES = {"shopping": "__SHOPPING__", "shopping_admin": "__SHOPPING_ADMIN__", "reddit": "__REDDIT__",
         "gitlab": "__GITLAB__", "wikipedia": "__WIKIPEDIA__", "map": "__MAP__", "homepage": "__HOMEPAGE__"}
EVAL_TYPES = ("string_match", "url_match", "program_html")
REQUIRED = {"sites": list, "task_id": int, "require_login": bool, "start_url": str, "intent": str, "eval": dict}
UNSUPPORTED_HERE = "WebArena cannot run on this machine: its site images are amd64 only (Linux aarch64)"
NOT_INSTALLED = ("WebArena's evaluator is not installed in this Python: clone web-arena-x/webarena, install its "
                 "requirements and `pip install -e .`, then set the site variables")
NO_ANSWER = ("its success is a string_match on the agent's final answer, and the product's action report carries no "
             "free-text answer")
FUZZY = "its evaluator asks a hosted model to judge the answer (fuzzy_match)"
MULTI_SITE = "it spans several sites, and the product acts in one place per task"
LOGIN = ("it needs a logged-in site: log the grant's browser profile in first and pass logged_in "
         "(importing WebArena's storage_state is not built)")


def _site_url(site: str, options) -> str | None:
    given = (options.get("sites") or {}).get(site)
    return given or os.environ.get(site.upper())


def start_urls(task: common.Task, options) -> list[str] | None:
    """The task's start addresses with the site placeholders replaced; None when a site address is not set."""
    raw = task.raw["start_url"]
    for site, placeholder in SITES.items():
        if placeholder in raw:
            url = _site_url(site, options)
            if not url:
                return None
            raw = raw.replace(placeholder, url.rstrip("/"))
    return [u.strip() for u in raw.split("|AND|") if u.strip()]


def _host(url: str) -> tuple[str, bool]:
    parts = urlsplit(url)
    host = parts.hostname or ""
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = host == "localhost"
    return (f"{host}:{parts.port}" if parts.port else host), loopback


def _check(record, source) -> common.Task:
    if not isinstance(record, dict):
        raise common.FormatError(f"{source}: a WebArena task is a JSON object")
    for key, kind in REQUIRED.items():
        if not isinstance(record.get(key), kind) or (kind is int and isinstance(record.get(key), bool)):
            raise common.FormatError(f"{source}: `{key}` must be {kind.__name__}")
    if not record["sites"] or not set(record["sites"]) <= set(SITES):
        raise common.FormatError(f"{source}: `sites` names WebArena's sites ({', '.join(SITES)})")
    types = record["eval"].get("eval_types")
    if not isinstance(types, list) or not types or not set(types) <= set(EVAL_TYPES):
        raise common.FormatError(f"{source}: `eval.eval_types` is a list of {', '.join(EVAL_TYPES)}")
    if "string_match" in types and not isinstance(record["eval"].get("reference_answers"), dict):
        raise common.FormatError(f"{source}: string_match needs `eval.reference_answers`")
    if "url_match" in types and not isinstance(record["eval"].get("reference_url"), str):
        raise common.FormatError(f"{source}: url_match needs `eval.reference_url`")
    if "program_html" in types and not isinstance(record["eval"].get("program_html"), list):
        raise common.FormatError(f"{source}: program_html needs `eval.program_html`")
    return common.Task(NAME, str(record["task_id"]), record["intent"], "web", record, str(source))


class WebArena:
    name = NAME

    def supported(self) -> str | None:
        system, machine = common.host()
        if system == "linux" and machine in ("aarch64", "arm64"):
            return UNSUPPORTED_HERE
        try:
            import browser_env  # noqa: F401
            import evaluation_harness  # noqa: F401
        except ImportError:
            return NOT_INSTALLED
        return None

    def load(self, path, subset=None) -> list[common.Task]:
        data = common.load_json(path)
        records = data if isinstance(data, list) else [data]
        tasks = [_check(r, f"{path}[{i}]" if isinstance(data, list) else path) for i, r in enumerate(records)]
        if subset:
            wanted = {str(s) for s in subset}
            tasks = [t for t in tasks if t.id in wanted]
        return tasks

    def blockers(self, task: common.Task, options) -> list[str]:
        out = []
        ev = task.raw["eval"]
        if "string_match" in ev["eval_types"]:
            out.append(NO_ANSWER)
            if "fuzzy_match" in (ev.get("reference_answers") or {}):
                out.append(FUZZY)
        if len(set(task.raw["sites"])) > 1:
            out.append(MULTI_SITE)
        if task.raw["require_login"] and not options.get("logged_in"):
            out.append(LOGIN)
        urls = start_urls(task, options)
        if urls is None:
            out.append("a site address is not set (export the site variable or pass sites)")
        elif len({_host(u)[0] for u in urls}) > 1 and MULTI_SITE not in out:
            out.append(MULTI_SITE)
        return out

    def grants(self, task: common.Task, options) -> list[dict]:
        out = []
        for url in start_urls(task, options) or []:
            host, loopback = _host(url)
            spec = {"environment": "web", "scope_value": host, "risk_max": "irreversible", "origins": ["cli"],
                    "note": f"WebArena task {task.id}"}
            if loopback:
                spec["loopback"] = True
            if spec not in out:
                out.append(spec)
        return out

    def objective(self, task: common.Task, options) -> str:
        urls = start_urls(task, options) or []
        path = urlsplit(urls[0]).path if urls else ""
        intent = task.objective.rstrip()
        if path in ("", "/"):
            return intent
        return f"{intent}{'' if intent[-1:] in '.?!' else '.'} Start at the page {path} of the site."

    def setup(self, task: common.Task, options):
        return {"config_file": task.source, "options": dict(options)}

    def check(self, task: common.Task, handle, run: common.Run) -> common.Evaluation:
        from browser_env.actions import create_stop_action
        from evaluation_harness import evaluator_router
        from playwright.sync_api import sync_playwright
        final_url = ((run.final or {}).get("facts") or {}).get("url")
        evaluator = evaluator_router(handle["config_file"])
        trajectory = [create_stop_action("")]
        storage = task.raw.get("storage_state")
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                context = browser.new_context(storage_state=storage if storage and os.path.exists(storage) else None)
                page = context.new_page()
                if isinstance(final_url, str) and final_url.startswith(("http://", "https://")):
                    page.goto(final_url)
                client = context.new_cdp_session(page)
                return common.evaluate(NAME, evaluator, trajectory=trajectory, config_file=handle["config_file"],
                                       page=page, client=client)
            finally:
                browser.close()

    def teardown(self, handle) -> None:
        return None


__all__ = ["EVAL_TYPES", "NAME", "SITES", "WebArena", "start_urls"]
