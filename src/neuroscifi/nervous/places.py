"""The place a grant opens, as the providers read it (NERVOUS SPEC section 9): the product's one Environment builder,
for the runner and for `nsf nervous probe`.

`environment(grant, db_path=None)` -> `environments.Environment`:

- kind: the grant's environment; device and grant id: the grant's;
- id: `<kind>:<grant id>`, or `service:<server>` for an MCP server;
- root: the folder of a path grant; the commands' `detail.cwd` for a command family; for an MCP server the
  individual's workspace (`environments.workspace(db_path)`) when it is a folder, else None (the provider then uses
  a private temporary folder);
- detail: the grant's detail (never a secret value), with the scope value under the key each provider reads
  (`domain`, `host`, `server`, `application`, `package`, `family`), `network` and `live_session` as the grant's
  integers, `loopback` as an integer, and `secrets`, the names (never the values) of the secrets the grant allows.
  Nothing else is added: a key such as `trash` comes from the grant's own detail or not at all.

Built from the grant row each time it is needed (after `authority.decide` chose the grant), never cached.
"""

from __future__ import annotations

from . import environments

SCOPE_KEYS = {"domain": "domain", "http_host": "host", "mcp_server": "server", "application": "application",
              "android_package": "package", "command_family": "family"}


def environment(grant, db_path=None) -> environments.Environment:
    """The Environment of a grant (see the module docstring)."""
    detail = dict(grant.detail or {})
    env_id, root = f"{grant.environment}:{grant.id}", None
    key = SCOPE_KEYS.get(grant.scope_kind)
    if key is not None:
        detail[key] = grant.scope_value
    if grant.scope_kind == "path_prefix":
        root = grant.scope_value
    elif grant.scope_kind == "command_family":
        root = detail.get("cwd")
    elif grant.scope_kind == "mcp_server":
        env_id = f"service:{grant.scope_value}"
        workspace = environments.workspace(db_path) if db_path is not None else None
        root = str(workspace) if workspace is not None and workspace.is_dir() else None
    detail["network"], detail["live_session"] = int(grant.network), int(grant.live_session)
    detail["loopback"] = int(detail.get("loopback") or 0)
    detail["secrets"] = list(grant.secrets)
    return environments.Environment(grant.environment, env_id, grant.device, grant.id, root, detail)


__all__ = ["SCOPE_KEYS", "environment"]
