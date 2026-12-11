"""The interactive Playwright session, DOM and accessibility percept, structure operations (NERVOUS SPEC section 9.4,
AMENDMENTS A4, A9 and D2).

Session (one per (grant, task), shared by this provider and `input_web`; `session_for`, `release`, `close_task`):
- Chromium through Playwright's `launch_persistent_context`, headless always, Chromium's own sandbox on. The profile
  is `sidecar.profile_dir(root, grant id)` (`<stem>.nervous/profiles/<grant id>/`, which holds the grant's cookies),
  or a throwaway folder removed at close when the grant's detail says `"profile": "throwaway"`.
- Arguments: SESSION_ARGS (`webcortex.browser.CHROMIUM_ARGS` without its blanket resolver rule, plus a password store
  that never asks the desktop's keyring) and one `--host-resolver-rules` written for this session by `resolver_rule`:
  `MAP <host>:<port> <address>` for every granted (host, port) pair, then `MAP * ~NOTFOUND`. The address of each
  granted host comes from ONE resolution at session start, every answer of which must pass `net.check_address`
  (`net.check_url` checks the host first); a loopback-granted host (127.0.0.1, localhost, ::1 with the grant's
  port) maps to loopback. Chromium therefore reaches only granted (host, port) pairs, each at its pinned address,
  on every hop: an IP literal, another port and any other name resolve to NOTFOUND (rebinding cannot move a host).
  No proxy is set (the dead proxy of the renderer would block the granted hosts too).
- Every request passes the route guard (`context.route("**/*")`): it is continued only when its scheme is http or
  https and its (host, port) is granted, else aborted `blockedbyclient` and counted. A 3xx is followed by Chromium
  itself and only through the resolver rules: Playwright 1.64 hands the request after a redirect to no route handler
  (measured: a fulfilled 302's target reached its server unseen by the handler), so the per-pair resolver rules are
  the control for every redirect hop (see the lane report's deviation). WebSockets to an ungranted pair are routed to
  a handler that never connects them; WebRTC and WebTransport constructors throw (init script).
- Popups are closed, downloads cancelled, dialogs dismissed, file choosers refused (no file is ever set),
  `permissions=[]`, service workers blocked, `accept_downloads=False`. Chromium's environment has no session bus,
  display or agent socket.
- Playwright's sync API runs on the session's own thread; every call goes through `Session.run(fn, stop=, timeout=)`,
  which waits while asking `stop()`; on cancel or past `timeout + GRACE` it SIGKILLs the Playwright driver and every
  process below it (`webcortex.browser._kill_tree`), so a hung page leaks neither Chromium nor a thread.

Percept: one WALK per walked frame (the top document and the iframes whose (host, port) is granted, plus their
about:blank/srcdoc children, at most MAX_FRAME_DEPTH deep), shadow roots flattened as `webcortex.browser` does (an
open root's children before the light children). An entity is every rendered element with an implicit or explicit
role other than generic, paragraph, presentation or none, plus focusable or clicked elements without one; roles,
accessible names (aria-label > aria-labelledby > label > alt/caption/legend/title > text content for the roles named
from content > title > placeholder; at most 200 characters), values, states (ENTITY_STATES), parent and box.
- A password input and a field whose autocomplete names a password, one-time code or payment card (SENSITIVE_AUTOCOMPLETE,
  any `cc-*`) is never read: the walk does not touch its value; the entity has `value=None` and the state `secret`.
- Not rendered (display none, visibility hidden, opacity 0, `hidden`, aria-hidden) is dropped with its text; rendered
  but off the page (entirely left of or above the document, or at most 1x1 pixel) is kept with the state `hidden`
  and gives no text block.
- Text blocks: paragraphs and headings with at least MIN_BLOCK characters, at most 100, scanned for instructions by
  `hygiene` (a flagged block is withheld from the model).
- Handles (SPEC 7.3): the path is the chain of entity ancestors from the top document's root to the element, each
  step `(role, name, k)` with the name as cleaned for the percept and `k` the element's index among the earlier
  entities of the same parent with the same role and name; an iframe's entities continue the path of the iframe
  element; wrappers without a role are not steps. A re-render that keeps role, name and position among same-named
  siblings keeps every handle; boxes never enter the digest.
- Facts: `url`, `title`, `status` of the last top-level navigation, and `controls`: for each interactive entity what
  `authority.classify` reads (AMENDMENTS A9), in its words: `role` (`summary` for a disclosure), `in_form` (inside or
  owned by a form), `href` (absolute), `type` (an input's type; `submit` for a submit button), `aria_expanded` (only
  when it carries aria-expanded); and `tag`, which `hows_of` reads.
- The raw walk (never a secret field's value: Playwright's own aria snapshot reads password values, measured, so it is
  not stored) goes to the sidecar through `sidecar.write` when the context names a task and the sidecar folder.

Grounding (deterministic; None when not exactly one target): `target` when it is a handle of the percept able to take
`how`, else the intention's object against entity names (exact, case-insensitive, whole-word contains, in that
order, among the entities able to take `how`; flagged names never match). `activate`->click, `enter_text`->fill,
`choose`->select_option, `toggle`->check/uncheck, `press_key`->press, `go_to`->navigate, `read`->read. Values
(AMENDMENTS A4) are `{"param": name}` (the cited intention's parameter), `{"secret": name}` (resolved only inside
`perform` through the context's `secret` callable; never stored, logged or returned), `{"entity": handle}` (a value
of the percept; never a flagged or secret entity), `{"key": chord}` (KEYS) or `{"text": s}`. `go_to` takes
`{"param": name}`, `{"entity": handle}` (a link) or `{"origin": host}` (the root URL of a granted host); never a free
URL. Every operation's targets carry the page URL, and a link click or `go_to` also the destination URL, so the
authority matches scope before anything runs. The locator is the element the fresh walk gives the handle (code-built,
never a selector from the model).

The provider context (a mapping or object, every key optional): `root` (the sidecar folder), `task` (task id),
`secret` (name -> value), `secret_values` (the owner's secret values, for redaction), `stop` (for `perceive`),
`timeout` (seconds per call), `resolver` (host -> addresses), `address_check` (address -> refusal or None), `policy`
(a `net.NetPolicy`), `clock`. Tests substitute `resolver`, `address_check` and `policy` to grant loopback servers
under a non-loopback name; the product passes none of them.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
import json
import os
import queue
import re
import shutil
import socket
import tempfile
import threading
import time
from urllib.parse import urlsplit

from ...webcortex import browser as _browser
from ...webcortex import net
from .. import environments, hygiene, percept, predicates, sidecar
from ..vocab import VERB_HOWS
from . import Effect, Operation, Target, valid_key

LEVEL = "structure"
SESSION_ARGS = tuple(a for a in _browser.CHROMIUM_ARGS if not a.startswith("--host-resolver-rules=")) + (
    "--password-store=basic", "--use-mock-keychain")
NOTFOUND = "MAP * ~NOTFOUND"
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
SENSITIVE_AUTOCOMPLETE = ("current-password", "new-password", "one-time-code", "cc-number", "cc-csc", "cc-exp",
                          "cc-exp-month", "cc-exp-year", "cc-name", "cc-given-name", "cc-family-name", "cc-type")
SCRUBBED_ENV = ("DBUS_SESSION_BUS_ADDRESS", "DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR", "SSH_AUTH_SOCK",
                "GNOME_KEYRING_CONTROL", "AT_SPI_BUS_ADDRESS")
TIMEOUT = 30.0           # seconds per call
GRACE = 5.0              # past the call's timeout before the watchdog kills the browser tree
POLL = 0.1               # seconds between two looks at `stop` while a call runs
MAX_FRAME_DEPTH = 3
MAX_VISIT = 20000
MAX_RECORDS = 2000
MIN_BLOCK = 40
MAX_NAME = 200
SETTLE_MS = 150          # after an operation: the events it raised arrive
ERROR_SETTLE_MS = 500    # after a refused navigation: Chromium re-navigates its error page once
VIEWPORT = {"width": 1280, "height": 800}
BLOCK_SCRIPT = """(() => {
  for (const name of ['RTCPeerConnection', 'webkitRTCPeerConnection', 'WebTransport']) {
    const refuse = function () { throw new DOMException(name + ' is blocked in this session', 'SecurityError'); };
    try { Object.defineProperty(globalThis, name, {value: refuse, writable: false, configurable: false}); } catch (e) {}
  }
})();"""
# A WebSocket to a pair that is not granted throws in the page (the routed socket of the guard is never connected,
# but Playwright shows a routed socket as open; the page should see the refusal instead). __GRANTED__ is a JSON list
# of "host:port" keys.
SOCKET_SCRIPT = """(() => {
  const granted = new Set(__GRANTED__);
  const Original = globalThis.WebSocket;
  if (!Original) return;
  const Guarded = function (url, protocols) {
    let key = null;
    try {
      const u = new URL(url, location.href);
      const port = u.port || ((u.protocol === 'wss:' || u.protocol === 'https:') ? '443' : '80');
      key = u.hostname.replace(/^\\[|\\]$/g, '').toLowerCase() + ':' + port;
    } catch (e) {}
    if (!granted.has(key)) throw new DOMException('WebSocket to a host that is not granted', 'SecurityError');
    return protocols === undefined ? new Original(url) : new Original(url, protocols);
  };
  Guarded.prototype = Original.prototype;
  for (const k of ['CONNECTING', 'OPEN', 'CLOSING', 'CLOSED']) Guarded[k] = Original[k];
  try { Object.defineProperty(globalThis, 'WebSocket', {value: Guarded, writable: false, configurable: false}); }
  catch (e) {}
})();"""

# One walk of one document. Returns {data: {records, texts, cut, visited}, els: [element per record]}. It reads no
# value of a secret field and no input value into any name or text.
WALK = r"""(opts) => {
  const SENSITIVE = new Set(opts.sensitive);
  const records = [], els = [], texts = [];
  let visited = 0, cut = false;
  const lower = (s) => (s || '').toLowerCase();
  const collapse = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const SKIP = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'HEAD', 'META', 'LINK', 'TITLE', 'BASE']);
  const BLOCK = new Set(['TD', 'TH', 'TR', 'LI', 'P', 'DIV', 'BR', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'OPTION',
    'SECTION', 'ARTICLE', 'UL', 'OL', 'TABLE', 'TBODY', 'THEAD', 'TFOOT', 'DT', 'DD', 'BLOCKQUOTE', 'PRE',
    'HEADER', 'FOOTER', 'NAV', 'MAIN', 'ASIDE', 'FORM', 'FIELDSET', 'LEGEND', 'FIGCAPTION', 'CAPTION', 'LABEL']);
  const FROM_CONTENT = new Set(['button', 'link', 'heading', 'cell', 'columnheader', 'rowheader', 'row', 'listitem',
    'option', 'tab', 'menuitem', 'menuitemcheckbox', 'menuitemradio', 'checkbox', 'radio', 'switch', 'treeitem',
    'tooltip', 'generic', 'status', 'alert']);
  const LANDMARK_SCOPE = 'article,aside,main,nav,section';
  let active = document.activeElement;
  while (active && active.shadowRoot && active.shadowRoot.activeElement) active = active.shadowRoot.activeElement;
  const rendered = (el) => {
    try { return el.checkVisibility({opacityProperty: true, visibilityProperty: true}); } catch (e) { return true; }
  };
  const isSecret = (el) => {
    if (el.tagName === 'INPUT' && el.type === 'password') return true;
    const tokens = lower(el.getAttribute('autocomplete')).split(/\s+/);
    return tokens.some((t) => SENSITIVE.has(t) || t.startsWith('cc-'));
  };
  const textOf = (root) => {
    const out = [];
    let budget = 4000;
    const rec = (node, depth) => {
      if (budget <= 0 || depth > 60) return;
      if (node.nodeType === 3) { out.push(node.nodeValue); budget -= node.nodeValue.length; return; }
      if (node.nodeType !== 1 && node.nodeType !== 11) return;
      if (node.nodeType === 1) {
        if (SKIP.has(node.tagName)) return;
        if (node.tagName === 'INPUT' || node.tagName === 'TEXTAREA' || node.tagName === 'SELECT') return;
        if (node !== root && (node.getAttribute('aria-hidden') === 'true' || !rendered(node))) return;
        if (node.tagName === 'IMG') { out.push(' ' + (node.getAttribute('alt') || '') + ' '); return; }
      }
      const block = node.nodeType === 1 && BLOCK.has(node.tagName);
      if (block) out.push(' ');
      if (node.nodeType === 1 && node.shadowRoot) rec(node.shadowRoot, depth + 1);
      for (const child of node.childNodes) rec(child, depth + 1);
      if (block) out.push(' ');
    };
    rec(root, 0);
    return collapse(out.join(''));
  };
  const byIds = (el, attr) => {
    const scope = el.getRootNode();
    return collapse((el.getAttribute(attr) || '').split(/\s+/).filter(Boolean).map((id) => {
      const ref = scope.getElementById ? scope.getElementById(id) : document.getElementById(id);
      return ref ? textOf(ref) : '';
    }).join(' '));
  };
  const implicitRole = (el) => {
    const t = el.tagName;
    switch (t) {
      case 'A': case 'AREA': return el.hasAttribute('href') ? 'link' : null;
      case 'BUTTON': case 'SUMMARY': return 'button';
      case 'INPUT': {
        const ty = el.type;
        if (ty === 'hidden') return null;
        if (['button', 'submit', 'reset', 'image', 'file'].includes(ty)) return 'button';
        if (ty === 'checkbox') return 'checkbox';
        if (ty === 'radio') return 'radio';
        if (ty === 'range') return 'slider';
        if (ty === 'number') return 'spinbutton';
        if (ty === 'search') return el.hasAttribute('list') ? 'combobox' : 'searchbox';
        return el.hasAttribute('list') ? 'combobox' : 'textbox';
      }
      case 'SELECT': return (el.multiple || el.size > 1) ? 'listbox' : 'combobox';
      case 'OPTION': return 'option';
      case 'TEXTAREA': return 'textbox';
      case 'H1': case 'H2': case 'H3': case 'H4': case 'H5': case 'H6': return 'heading';
      case 'IMG': return collapse(el.getAttribute('alt')) ? 'img' : null;
      case 'CANVAS': return 'canvas';
      case 'TABLE': return 'table';
      case 'TR': return 'row';
      case 'TD': return 'cell';
      case 'TH': return el.getAttribute('scope') === 'row' ? 'rowheader' : 'columnheader';
      case 'UL': case 'OL': case 'MENU': return 'list';
      case 'LI': return 'listitem';
      case 'NAV': return 'navigation';
      case 'MAIN': return 'main';
      case 'ASIDE': return 'complementary';
      case 'HEADER': return el.closest(LANDMARK_SCOPE) ? null : 'banner';
      case 'FOOTER': return el.closest(LANDMARK_SCOPE) ? null : 'contentinfo';
      case 'FORM': return 'form';
      case 'SECTION': return (el.hasAttribute('aria-label') || el.hasAttribute('aria-labelledby')) ? 'region' : null;
      case 'ARTICLE': return 'article';
      case 'DIALOG': return 'dialog';
      case 'DETAILS': case 'FIELDSET': return 'group';
      case 'IFRAME': return 'iframe';
      case 'PROGRESS': return 'progressbar';
      case 'METER': return 'meter';
      case 'OUTPUT': return 'status';
    }
    if (el.isContentEditable && !(el.parentElement && el.parentElement.isContentEditable)) return 'textbox';
    return null;
  };
  const roleOf = (el) => {
    const explicit = lower(el.getAttribute('role')).trim().split(/\s+/)[0];
    let role = /^[a-z]{2,40}$/.test(explicit) ? explicit : implicitRole(el);
    if (role === 'presentation' || role === 'none' || role === 'generic' || role === 'paragraph') role = null;
    const interactive = (el.hasAttribute('tabindex') && el.tabIndex >= 0) || el.hasAttribute('onclick');
    return role || (interactive ? 'generic' : null);
  };
  const nameOf = (el, role) => {
    const t = el.tagName;
    let n = collapse(el.getAttribute('aria-label'));
    if (!n && el.hasAttribute('aria-labelledby')) n = byIds(el, 'aria-labelledby');
    if (!n && el.labels && el.labels.length) n = collapse(Array.from(el.labels).map(textOf).join(' '));
    if (!n && t === 'INPUT' && ['button', 'submit', 'reset'].includes(el.type)) {
      n = collapse(el.value) || (el.type === 'submit' ? 'Submit' : el.type === 'reset' ? 'Reset' : '');
    }
    if (!n && (t === 'IMG' || t === 'AREA' || (t === 'INPUT' && el.type === 'image'))) n = collapse(el.getAttribute('alt'));
    if (!n && t === 'TABLE') { const c = el.querySelector(':scope > caption'); if (c) n = textOf(c); }
    if (!n && t === 'FIELDSET') { const c = el.querySelector(':scope > legend'); if (c) n = textOf(c); }
    if (!n && t === 'IFRAME') n = collapse(el.getAttribute('title'));
    if (!n && FROM_CONTENT.has(role)) n = textOf(el);
    if (!n) n = collapse(el.getAttribute('title'));
    if (!n && (t === 'INPUT' || t === 'TEXTAREA')) n = collapse(el.getAttribute('placeholder'));
    return n ? n.slice(0, opts.maxName) : null;
  };
  const valueOf = (el, role) => {
    const t = el.tagName;
    if (t === 'INPUT') {
      if (['checkbox', 'radio', 'button', 'submit', 'reset', 'image', 'file', 'hidden', 'password'].includes(el.type)) return null;
      return el.value;
    }
    if (t === 'TEXTAREA') return el.value;
    if (t === 'SELECT') return Array.from(el.selectedOptions).map((o) => collapse(o.label || o.textContent)).join(', ');
    if (el.isContentEditable && role === 'textbox') return textOf(el);
    const text = el.getAttribute('aria-valuetext'); if (text !== null) return collapse(text);
    const now = el.getAttribute('aria-valuenow'); if (now !== null) return collapse(now);
    return null;
  };
  const statesOf = (el, role, secret, offscreen) => {
    const s = [];
    const aria = (name) => el.getAttribute(name);
    if (el.checked === true || aria('aria-checked') === 'true' || aria('aria-pressed') === 'true') s.push('checked');
    let disabled = aria('aria-disabled') === 'true';
    try { disabled = disabled || el.matches(':disabled'); } catch (e) {}
    if (disabled) s.push('disabled');
    const textual = (el.tagName === 'INPUT' && !['checkbox', 'radio', 'button', 'submit', 'reset', 'image', 'file',
      'hidden', 'range'].includes(el.type)) || el.tagName === 'TEXTAREA' || (el.isContentEditable && role === 'textbox');
    if (textual && !disabled && !el.readOnly) s.push('editable');
    const details = el.tagName === 'SUMMARY' ? el.parentElement : null;
    if (aria('aria-expanded') === 'true' || (details && details.tagName === 'DETAILS' && details.open)) s.push('expanded');
    if (el === active) s.push('focused');
    if (offscreen) s.push('hidden');
    let invalid = aria('aria-invalid') === 'true';
    try { invalid = invalid || el.matches(':user-invalid'); } catch (e) {}
    if (invalid) s.push('invalid');
    if (el.required === true || aria('aria-required') === 'true') s.push('required');
    if (secret) s.push('secret');
    if (aria('aria-selected') === 'true' || (el.tagName === 'OPTION' && el.selected)) s.push('selected');
    return s.sort();
  };
  const offscreenOf = (el, r) => {
    if (el.tagName === 'OPTION' || el.tagName === 'OPTGROUP') return false;
    r = r || el.getBoundingClientRect();
    return (r.width <= 1 && r.height <= 1) || r.right + window.scrollX <= 0 || r.bottom + window.scrollY <= 0;
  };
  const emit = (el, role, parent) => {
    const r = el.getBoundingClientRect();
    const option = el.tagName === 'OPTION' || el.tagName === 'OPTGROUP';
    const offscreen = offscreenOf(el, r);
    const secret = isSecret(el);
    const t = el.tagName;
    const formOwner = (t === 'INPUT' || t === 'BUTTON' || t === 'SELECT' || t === 'TEXTAREA') ? el.form : null;
    const rec = {
      role, name: nameOf(el, role), value: secret ? null : valueOf(el, role), parent, secret, offscreen,
      states: statesOf(el, role, secret, offscreen),
      box: option ? null : [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
      tag: t.toLowerCase(), href: (t === 'A' || t === 'AREA') && el.hasAttribute('href') ? el.href : null,
      form: !!(formOwner || el.closest('form')),
      submit: (t === 'BUTTON' && el.type === 'submit') || (t === 'INPUT' && (el.type === 'submit' || el.type === 'image')),
      expanded: el.hasAttribute('aria-expanded'), disclosure: t === 'SUMMARY',
      type: t === 'INPUT' ? el.type : null,
    };
    records.push(rec);
    els.push(el);
    return records.length - 1;
  };
  const walk = (node, parent, hidden, selectShown, depth) => {
    const kids = [];
    if (node.shadowRoot) kids.push(...node.shadowRoot.children);
    kids.push(...node.children);
    for (const el of kids) {
      if (visited++ >= opts.maxVisit) { cut = true; return; }
      if (SKIP.has(el.tagName)) continue;
      const ariaHidden = hidden || el.getAttribute('aria-hidden') === 'true';
      const inSelect = el.tagName === 'OPTION' || el.tagName === 'OPTGROUP';
      const shown = !ariaHidden && (inSelect ? selectShown : rendered(el));
      let here = parent;
      if (shown) {
        const role = roleOf(el);
        if (role) {
          if (records.length < opts.maxRecords) here = emit(el, role, parent); else cut = true;
        }
        if (/^(P|H[1-6])$/.test(el.tagName) && texts.length < opts.maxText && !offscreenOf(el)
            && !(here >= 0 && records[here].offscreen)) {
          const text = textOf(el);
          if (text.length >= opts.minBlock) texts.push({parent: here, text: text.slice(0, 2000)});
        }
      }
      if (el.tagName === 'IFRAME' || depth > 200) continue;
      walk(el, here, ariaHidden, el.tagName === 'SELECT' ? shown : selectShown, depth + 1);
    }
  };
  walk(document.documentElement, -1, false, false, 0);
  return {data: {records, texts, cut, visited}, els};
}"""


class SessionLost(RuntimeError):
    """The browser session ended (killed by the watchdog, or it could not start); its reason is the message."""


class Killed(SessionLost):
    """The watchdog killed the browser tree: `reason` is `timeout` or `cancelled`."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class _Failed(Exception):
    def __init__(self, word: str, facts: dict | None = None):
        super().__init__(word)
        self.word, self.facts = word, facts or {}


def _opt(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


def _resolve(host: str) -> list[str]:
    out: list[str] = []
    for _f, _t, _p, _n, sockaddr in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM):
        if sockaddr[0] not in out:
            out.append(sockaddr[0])
    return out


def _split_hostport(value: str) -> tuple[str, int | None]:
    if value.startswith("["):
        host, _, rest = value[1:].partition("]")
        return host, int(rest[1:]) if rest.startswith(":") else None
    if value.count(":") == 1:
        host, port = value.split(":")
        return host, int(port)
    return value, None


def _matches(host: str, domain: str) -> bool:
    """SPEC 6.1: the host equals the value, or ends with `.` + the value after `*.`."""
    return host == domain or (domain.startswith("*.") and host.endswith("." + domain[2:]))


def granted_hosts(env) -> tuple[bool, list[tuple[str, int | None]]]:
    """(loopback, [(host, port or None)]) of a web environment's grant: `detail.domain` (a host, a `*.` domain whose
    concrete hosts are listed in `detail.hosts`, or with `detail.loopback` a loopback host with its port)."""
    detail = env.detail or {}
    domain = detail.get("domain")
    loopback = bool(detail.get("loopback"))
    if not isinstance(domain, str) or not domain.strip():
        return loopback, []
    domain = domain.strip().lower()
    names = [] if domain.startswith("*.") else [domain]
    for extra in detail.get("hosts") or ():
        if isinstance(extra, str) and extra.strip() and _matches(extra.strip().lower(), domain):
            names.append(extra.strip().lower())
    out = []
    for name in dict.fromkeys(names):
        try:
            host, port = _split_hostport(name) if loopback else (name, None)
        except ValueError:
            continue
        out.append((host, port))
    return loopback, out


@dataclass(frozen=True)
class Pins:
    """The granted (host, port) pairs with the address each resolves to for this session, and the hosts refused."""
    pairs: dict = field(hash=False)          # (host, port) -> address
    refused: dict = field(hash=False)        # host -> reason
    loopback: bool = False

    def granted(self, url: str) -> bool:
        return _key(url) in self.pairs

    def root(self, host: str) -> str | None:
        """The root URL of a granted host (`{"origin": host}` of `go_to`)."""
        for (h, port), _addr in sorted(self.pairs.items(), key=lambda kv: (kv[0][0], kv[0][1] != 443, kv[0][1])):
            if h == host.lower():
                scheme = "http" if self.loopback or port in (80, 8080) else "https"
                shown = f"[{h}]" if ":" in h else h
                default = {"http": 80, "https": 443}[scheme]
                return f"{scheme}://{shown}/" if port == default else f"{scheme}://{shown}:{port}/"
        return None


def _key(url: str) -> tuple[str, int] | None:
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        if scheme not in ("http", "https") or not parts.hostname:
            return None
        return parts.hostname.lower().rstrip("."), parts.port or (443 if scheme == "https" else 80)
    except ValueError:
        return None


def pin(env, *, policy=None, resolver=None, address_check=None) -> Pins:
    """One resolution per granted host. A loopback grant maps its host to loopback; any other host must pass
    `net.check_url` and every address of its one resolution `net.check_address` (else it is refused and maps to
    NOTFOUND); its pinned address is the first answer, for every port the policy allows."""
    policy = policy or net.NetPolicy()
    resolver = resolver or _resolve
    address_check = address_check or net.check_address
    loopback, hosts = granted_hosts(env)
    pairs, refused = {}, {}
    for host, port in hosts:
        if loopback:
            if host not in LOOPBACK_HOSTS:
                refused[host] = "only 127.0.0.1, localhost and ::1 can be granted as loopback"
                continue
            pairs[(host, port or 80)] = "::1" if host == "::1" else "127.0.0.1"
            continue
        try:
            net.check_url(f"https://{host}/", replace(policy, allowed_ports=(443,)))   # the name; ports: below
            answers = list(resolver(host))
        except (net.FetchError, OSError, UnicodeError) as error:
            refused[host] = str(getattr(error, "detail", "") or error) or "the host does not resolve"
            continue
        bad = [a for a in answers if address_check(a)]
        if not answers or bad:
            refused[host] = address_check(bad[0]) if bad else "the host does not resolve"
            continue
        for allowed in policy.allowed_ports:
            pairs[(host, int(allowed))] = answers[0]
    return Pins(pairs, refused, loopback)


def resolver_rule(pins: Pins) -> str:
    """`MAP <host>:<port> <address>` for each granted pair, then `MAP * ~NOTFOUND` (Chromium's --host-resolver-rules;
    a pattern with a port matches only that port)."""
    def bracket(value):
        return f"[{value}]" if ":" in value else value
    rules = [f"MAP {bracket(host)}:{port} {bracket(addr)}" for (host, port), addr in sorted(pins.pairs.items())]
    return ", ".join(rules + [NOTFOUND])


def session_args(rule: str) -> list[str]:
    return list(SESSION_ARGS) + [f"--host-resolver-rules={rule}"]


def _redact_url(url: str) -> str:
    return net._redact(url)[:300]


def _clean_name(name, secrets):
    if name is None:
        return None
    return hygiene.clean(name[:MAX_NAME], secrets=secrets)[0]


class _Job:
    def __init__(self, fn):
        self.fn, self.value, self.error = fn, None, None
        self.done = threading.Event()


class Session:
    """One Chromium session for one (grant, task); see the module docstring."""

    def __init__(self, key, pins: Pins, *, profile: str, throwaway: bool, executable: str | None,
                 timeout: float = TIMEOUT):
        self.key, self.pins, self.profile, self.throwaway = key, pins, profile, throwaway
        self.executable, self.timeout = executable, float(timeout)
        self.rule = resolver_rule(pins)
        self.args = session_args(self.rule)
        self.refs = 0
        self.dead = False
        self.reason: str | None = None
        self.driver_pid: int | None = None
        self.page = None
        self.status = None
        self.events: Counter = Counter()
        self.blocked: list[dict] = []
        self._jobs: queue.Queue = queue.Queue()
        self._ready = threading.Event()
        self._failure: BaseException | None = None
        self._thread: threading.Thread | None = None

    # ---- the caller's side ------------------------------------------------------------------------------------
    def start(self) -> Session:
        self._thread = threading.Thread(target=self._main, daemon=True, name="nervous-web-session")
        self._thread.start()
        if not self._ready.wait(self.timeout + GRACE):
            self.kill("timeout")
            raise SessionLost("the browser did not start in time")
        if self._failure is not None:
            self.dead, self.reason = True, "start_failed"
            self._cleanup_profile()
            raise SessionLost(f"the browser did not start ({type(self._failure).__name__})")
        return self

    def run(self, fn, *, stop=None, timeout: float | None = None):
        """Runs `fn(session)` on the session's thread. Asks `stop()` every POLL seconds; on a stop, or past `timeout`
        plus GRACE, kills the whole browser tree and raises Killed('cancelled' / 'timeout')."""
        if self.dead:
            raise SessionLost(self.reason or "closed")
        stop = stop or (lambda: False)
        limit = self.timeout if timeout is None else float(timeout)
        job = _Job(fn)
        self._jobs.put(job)
        deadline = time.monotonic() + limit + GRACE
        while not job.done.wait(POLL):
            if stop():
                self.kill("cancelled")
                raise Killed("cancelled")
            if time.monotonic() > deadline:
                self.kill("timeout")
                raise Killed("timeout")
        if job.error is not None:
            raise job.error
        return job.value

    def kill(self, reason: str) -> None:
        """SIGKILLs the Playwright driver and every process below it (Chromium and its helpers)."""
        self.dead, self.reason = True, reason
        _browser._kill_tree(self.driver_pid)
        self._jobs.put(None)
        _forget(self)
        self._cleanup_profile()

    def close(self) -> None:
        if self.dead:
            return
        self.dead, self.reason = True, "closed"
        self._jobs.put(None)
        if self._thread is not None:
            self._thread.join(self.timeout)
            if self._thread.is_alive():
                _browser._kill_tree(self.driver_pid)
        _forget(self)
        self._cleanup_profile()

    def _cleanup_profile(self):
        if self.throwaway and self.profile:
            shutil.rmtree(self.profile, ignore_errors=True)

    # ---- the session's own thread -----------------------------------------------------------------------------
    def _main(self):
        manager = context = None
        try:
            from playwright.sync_api import sync_playwright
            manager = sync_playwright()
            playwright = manager.start()
            self.driver_pid = _browser._driver_pid(manager)
            environment = {k: v for k, v in os.environ.items() if k not in SCRUBBED_ENV}
            environment["DBUS_SESSION_BUS_ADDRESS"] = "disabled:"
            context = playwright.chromium.launch_persistent_context(
                self.profile, executable_path=self.executable, headless=True, chromium_sandbox=True,
                args=self.args, env=environment, accept_downloads=False, service_workers="block", permissions=[],
                bypass_csp=False, ignore_https_errors=False, java_script_enabled=True, viewport=VIEWPORT,
                timeout=self.timeout * 1000)
            self._wire(context)
        except BaseException as error:          # handed to start()
            self._failure = error
            self._ready.set()
            self._shutdown(context, manager)
            return
        self._ready.set()
        while True:
            job = self._jobs.get()
            if job is None:
                break
            try:
                job.value = job.fn(self)
            except BaseException as error:      # handed back to the caller
                job.error = error
            finally:
                job.done.set()
        if self.reason != "closed":
            return                              # killed: the driver is gone, nothing to close
        self._shutdown(context, manager)

    @staticmethod
    def _shutdown(context, manager):
        for step in ((lambda: context.close()) if context is not None else None,
                     (lambda: manager.__exit__(None, None, None)) if manager is not None else None):
            if step is None:
                continue
            try:
                step()
            except Exception:
                pass

    def _wire(self, context):
        context.route("**/*", self._guard)
        context.route_web_socket(lambda url: not self.pins.granted(url), self._refuse_socket)
        context.add_init_script(BLOCK_SCRIPT)
        keys = sorted(f"{host}:{port}" for host, port in self.pins.pairs)
        context.add_init_script(SOCKET_SCRIPT.replace("__GRANTED__", json.dumps(keys)))
        page = context.pages[0] if context.pages else context.new_page()
        self.page = page
        context.on("page", self._on_page)
        context.on("response", self._on_response)
        page.on("dialog", self._on_dialog)
        page.on("download", self._on_download)
        page.on("filechooser", self._on_filechooser)

    def _guard(self, route):
        request = route.request
        if self.pins.granted(request.url):
            route.continue_()
            return
        self._block(request.url, request.resource_type)
        route.abort("blockedbyclient")

    def _block(self, url, kind):
        self.events["blocked"] += 1
        if len(self.blocked) < 20:
            self.blocked.append({"url": _redact_url(url), "type": kind})

    def _refuse_socket(self, ws):
        self._block(ws.url, "websocket")             # never connected (closing in a sync handler deadlocks 1.64)

    def _on_page(self, page):
        if page is not self.page:
            self.events["popups"] += 1
            page.on("dialog", self._on_dialog)
            page.close()

    def _on_dialog(self, dialog):
        self.events["dialogs"] += 1
        dialog.dismiss()

    def _on_download(self, download):
        self.events["downloads"] += 1
        download.cancel()

    def _on_filechooser(self, chooser):
        self.events["filechoosers"] += 1             # refused: no file is ever set

    def _on_response(self, response):
        try:
            request = response.request
            if request.is_navigation_request() and request.frame == self.page.main_frame:
                self.status = response.status
        except Exception:
            pass

    # ---- reading and acting (session thread) ------------------------------------------------------------------
    def _frame_walked(self, url: str) -> bool:
        return url in ("about:blank", "about:srcdoc") or self.pins.granted(url)

    def snapshot(self, *, keep: bool = False) -> dict:
        """The walk of every walked frame: {"url", "title", "status", "frames": [{"records", "texts", "offset",
        "parent", "iframe", "cut"}]}; with `keep`, each frame also holds its element array handle ("els")."""
        page = self.page
        frames: list[dict] = []
        opts = {"sensitive": list(SENSITIVE_AUTOCOMPLETE), "maxVisit": MAX_VISIT, "maxRecords": MAX_RECORDS,
                "maxText": 100, "minBlock": MIN_BLOCK, "maxName": MAX_NAME}

        def visit(frame, parent_index, iframe_record, offset, depth):
            handle = frame.evaluate_handle(WALK, opts)
            data = handle.get_property("data").json_value()
            els = handle.get_property("els")
            handle.dispose()
            entry = {"records": data["records"], "texts": data["texts"], "cut": data["cut"], "offset": offset,
                     "parent": parent_index, "iframe": iframe_record, "els": els}
            frames.append(entry)
            index = len(frames) - 1
            for child in frame.child_frames:
                if depth >= MAX_FRAME_DEPTH or not self._frame_walked(child.url):
                    continue
                try:
                    element = child.frame_element()
                    position = els.evaluate("(arr, el) => arr.indexOf(el)", element)
                    box = element.bounding_box()
                except Exception:
                    continue
                if position < 0 or box is None:
                    continue
                visit(child, index, position, (int(round(box["x"])), int(round(box["y"]))), depth + 1)

        visit(page.main_frame, None, None, (0, 0), 0)
        if not keep:
            for entry in frames:
                entry.pop("els").dispose()
        return {"url": page.url, "title": page.title(), "status": self.status, "frames": frames}

    def element(self, h: str, secrets):
        """The element the handle names in a fresh walk, and the snapshot (whose handles the caller disposes)."""
        snap = self.snapshot(keep=True)
        for item in _entities(snap["frames"], secrets)[0]:
            if item["h"] == h:
                fi, ri = item["key"]
                return snap["frames"][fi]["els"].get_property(str(ri)).as_element(), snap
        return None, snap

    @staticmethod
    def dispose(snap):
        for entry in (snap or {}).get("frames", ()):
            els = entry.get("els")
            if els is not None:
                try:
                    els.dispose()
                except Exception:
                    pass

    def facts(self) -> dict:
        page = self.page
        return {"url": page.url, "title": page.title(), "status": self.status, "blocked": self.events["blocked"],
                "blocked_requests": list(self.blocked), "popups": self.events["popups"],
                "downloads": self.events["downloads"], "dialogs": self.events["dialogs"],
                "filechoosers": self.events["filechoosers"]}

    def reset(self):
        self.events = Counter()
        self.blocked = []

    def settle(self, ms: float):
        """Lets the page finish what the operation started: its load, the events it raised (a popup, a download, a
        dialog arrive after the click returns) and, after a refused navigation, Chromium's own re-navigation of the
        error page (which would otherwise interrupt the next navigation; measured)."""
        try:
            self.page.wait_for_load_state("load", timeout=max(1.0, min(ms, 3000.0)))
            self.page.wait_for_timeout(SETTLE_MS)
            if self.page.url.startswith("chrome-error:"):
                self.page.wait_for_timeout(ERROR_SETTLE_MS)
                self.page.wait_for_load_state("load", timeout=max(1.0, min(ms, 3000.0)))
        except Exception:
            pass

    def act(self, op, value, secrets, ms: float) -> dict:
        """One structure operation on this session's page."""
        self.reset()
        page = self.page
        if op.kind == "navigate":
            url = op.args.get("url")
            if not isinstance(url, str) or not self.pins.granted(url):
                raise _Failed("refused_by_server", {"blocked": 1})
            for attempt in (1, 2):
                try:
                    page.goto(url, wait_until="load", timeout=ms)
                    break
                except Exception as error:
                    interrupted = "interrupted by another navigation" in str(error)
                    self.settle(ms)
                    if attempt == 2 or not interrupted:
                        raise _Failed(_word(error, navigation=True), self._safe_facts()) from None
            self.settle(ms)
            return self.facts()
        snap = None
        if op.kind == "press" and not valid_key(value):        # only chords of KEYS: authority reads no other name
            raise _Failed("not_found")
        try:
            if op.target is None:
                if op.kind == "press":
                    page.keyboard.press(value)
                elif op.kind != "read":
                    raise _Failed("not_found")
            else:
                element, snap = self.element(op.target, secrets)
                if element is None:
                    raise _Failed("not_found", self._safe_facts())
                if op.kind == "click":
                    element.click(timeout=ms)
                elif op.kind == "fill":
                    element.fill(value, timeout=ms)
                elif op.kind == "select_option":
                    element.select_option(label=value, timeout=ms)
                elif op.kind == "check":
                    element.check(timeout=ms)
                elif op.kind == "uncheck":
                    element.uncheck(timeout=ms)
                elif op.kind == "press":
                    element.press(value, timeout=ms)
                elif op.kind == "focus":
                    element.focus()
                elif op.kind != "read":
                    raise _Failed("not_found")
        except _Failed:
            raise
        except Exception as error:
            self.settle(ms)
            raise _Failed(_word(error), self._safe_facts()) from None
        finally:
            self.dispose(snap)
        self.settle(ms)
        return self.facts()

    def act_input(self, op, value, secrets, ms: float) -> dict:
        """One input operation (pointer and keys by coordinates) on this session's page."""
        self.reset()
        page = self.page
        snap = None
        if op.kind == "key_press" and not valid_key(value):    # only chords of KEYS: authority reads no other name
            raise _Failed("not_found")
        try:
            x = y = None
            if isinstance(op.args.get("x"), int) and isinstance(op.args.get("y"), int):
                x, y = op.args["x"], op.args["y"]
            elif op.target is not None:
                element, snap = self.element(op.target, secrets)
                if element is None:
                    raise _Failed("not_found", self._safe_facts())
                element.scroll_into_view_if_needed(timeout=ms)
                box = element.bounding_box()
                if box is None or box["width"] <= 0 or box["height"] <= 0:
                    raise _Failed("not_found", self._safe_facts())
                x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            if op.kind in ("pointer_click", "pointer_move") and x is None:
                raise _Failed("not_found")
            if op.kind == "pointer_click":
                page.mouse.click(x, y)
            elif op.kind == "pointer_move":
                page.mouse.move(x, y)
            elif op.kind == "scroll":
                if x is not None:
                    page.mouse.move(x, y)
                page.mouse.wheel(int(op.args.get("dx", 0)), int(op.args.get("dy", 0)))
            elif op.kind in ("key_press", "type_text"):
                if x is not None:
                    page.mouse.click(x, y)
                if op.kind == "key_press":
                    page.keyboard.press(value)
                else:
                    page.keyboard.type(value)
            else:
                raise _Failed("not_found")
        except _Failed:
            raise
        except Exception as error:
            self.settle(ms)
            raise _Failed(_word(error), self._safe_facts()) from None
        finally:
            self.dispose(snap)
        self.settle(ms)
        return self.facts()

    def _safe_facts(self) -> dict:
        try:
            return self.facts()
        except Exception:
            return {"blocked": self.events["blocked"]}


def _word(error, *, navigation: bool = False) -> str:
    """The fixed EFFECT_ERRORS word of a Playwright failure (its message is never kept: it may quote a value)."""
    if type(error).__name__ == "TimeoutError":
        return "timeout"
    text = str(error).lower()
    if "detached" in text or "not attached" in text:
        return "detached"
    if "has been closed" in text or "target closed" in text or "crash" in text:
        return "crashed"
    if navigation or "net::" in text:
        return "refused_by_server"
    return "not_found"


# ---- the session registry --------------------------------------------------------------------------------------
_SESSIONS: dict = {}
_LOCK = threading.Lock()


def _forget(session) -> None:
    with _LOCK:
        if _SESSIONS.get(session.key) is session:
            del _SESSIONS[session.key]


def _throwaway(env) -> bool:
    return (env.detail or {}).get("profile") == "throwaway"


def session_for(env, context=None) -> Session:
    """The live session of (env.grant_id, task), started when there is none; each call holds one reference."""
    task = _opt(context, "task")
    key = (env.grant_id, task)
    with _LOCK:
        session = _SESSIONS.get(key)
        if session is not None and not session.dead:
            session.refs += 1
            return session
    pins = pin(env, policy=_opt(context, "policy"), resolver=_opt(context, "resolver"),
               address_check=_opt(context, "address_check"))
    if _throwaway(env):
        profile = tempfile.mkdtemp(prefix="nsf-web-")
    else:
        root = _opt(context, "root")
        if root is None:
            raise SessionLost("no folder holds the dedicated browser profile")
        profile = str(sidecar.profile_dir(root, env.grant_id))
    executable = _opt(context, "executable") or _browser.BrowserRenderer(None)._executable()
    session = Session(key, pins, profile=profile, throwaway=_throwaway(env), executable=executable,
                      timeout=float(_opt(context, "timeout", TIMEOUT)))
    session.start()
    with _LOCK:
        session.refs = 1
        _SESSIONS[key] = session
    return session


def release(session: Session) -> None:
    """Drops one reference; the last one closes the session."""
    with _LOCK:
        session.refs -= 1
        last = session.refs <= 0
    if last:
        session.close()


def close_task(task_id) -> int:
    """Closes every session of a task (at task end); returns how many."""
    with _LOCK:
        mine = [s for (grant, task), s in _SESSIONS.items() if task == task_id]
    for session in mine:
        session.close()
    return len(mine)


def live_sessions() -> list[Session]:
    with _LOCK:
        return list(_SESSIONS.values())


# ---- percept -----------------------------------------------------------------------------------------------------
HOW_KINDS = {"activate": "click", "enter_text": "fill", "choose": "select_option", "press_key": "press",
             "go_to": "navigate", "read": "read"}
TOGGLE_ROLES = ("checkbox", "radio", "switch", "menuitemcheckbox", "menuitemradio")
TEXT_ROLES = ("textbox", "searchbox", "spinbutton")
ACTIVATE_ROLES = ("link", "button", "menuitem", "tab", "treeitem", "generic", "canvas")
IDEMPOTENT = ("read", "navigate", "fill", "select_option", "check", "uncheck", "focus")


def hows_of(role: str, control: dict | None) -> tuple[str, ...]:
    """The HOW words an entity can take (`read` aside), from its role and control facts."""
    tag = (control or {}).get("tag")
    hows: set[str] = set()
    if role == "link":
        hows |= {"activate", "go_to"}
    elif role in TOGGLE_ROLES:
        hows |= {"toggle", "activate"}
    elif role in ACTIVATE_ROLES or (role == "option" and tag != "option"):
        hows.add("activate")
    elif role in TEXT_ROLES or (role == "combobox" and tag != "select"):
        hows |= {"enter_text", "press_key"}
    elif role in ("combobox", "listbox") and tag == "select":
        hows.add("choose")
    elif role == "slider":
        hows.add("press_key")
    return tuple(sorted(hows))


def verbs_of(hows) -> tuple[str, ...]:
    return tuple(sorted(v for v, allowed in VERB_HOWS.items() if set(allowed) & set(hows)))


def _control(record: dict) -> dict:
    """An entity's control facts in the words authority reads (A9: `_stays_in_view`, `_submits`)."""
    out = {"tag": record["tag"], "role": "summary" if record["disclosure"] else record["role"],
           "in_form": bool(record["form"])}
    if record.get("href"):
        out["href"] = record["href"]
    if record.get("type"):
        out["type"] = record["type"]
    if record["submit"]:
        out["type"] = "submit"
    if record["expanded"]:
        out["aria_expanded"] = True
    return out


def _entities(frames, secrets) -> tuple[list[dict], list[dict]]:
    """(entities, text blocks) of a snapshot's frames, each with its path and handle (section 7.3, the module
    docstring's handle rule); entities carry their frame/record key."""
    walked = {(f["parent"], f["iframe"]) for f in frames if f["parent"] is not None}
    paths: dict = {}
    counts: Counter = Counter()
    entities, blocks = [], []
    for fi, frame in enumerate(frames):
        if frame["parent"] is None:
            base = None
        else:
            base = (frame["parent"], frame["iframe"])
            if base not in paths:
                continue
        dx, dy = frame["offset"]
        for ri, record in enumerate(frame["records"]):
            if record["role"] == "iframe" and (fi, ri) not in walked:
                continue
            parent = (fi, record["parent"]) if record["parent"] >= 0 else base
            if parent is not None and parent not in paths:
                continue
            name = _clean_name(record["name"], secrets)
            k = counts[(parent, record["role"], name)]
            counts[(parent, record["role"], name)] += 1
            path = (paths[parent] if parent is not None else ()) + ((record["role"], name, k),)
            paths[(fi, ri)] = path
            box = record.get("box")
            if box is not None:
                box = (int(box[0]) + dx, int(box[1]) + dy, int(box[2]), int(box[3]))
            entities.append({"key": (fi, ri), "parent": parent, "path": path, "h": percept.handle("web", path),
                             "record": record, "name": name, "box": box})
        for text in frame["texts"]:
            parent = (fi, text["parent"]) if text["parent"] >= 0 else base
            if parent is not None and parent not in paths:
                continue
            k = counts[(parent, "#text", None)]
            counts[(parent, "#text", None)] += 1
            path = (paths[parent] if parent is not None else ()) + (("#text", None, k),)
            blocks.append({"path": path, "text": text["text"]})
    return entities, blocks


def build_percept(env, snap: dict, *, secrets=(), at: float, ms: int, capture: str | None = None,
                  truncated: bool = False) -> percept.Percept:
    """The percept of a snapshot (pure)."""
    builder = percept.Builder("web", env.id, env.device, secrets=secrets)
    entities, blocks = _entities(snap["frames"], secrets)
    handles: dict = {}
    controls: dict = {}
    for item in entities:
        record = item["record"]
        parent = handles.get(item["parent"]) if item["parent"] is not None else None
        states = tuple(s for s in record["states"] if s in percept.ENTITY_STATES)
        h = builder.entity(item["path"], record["role"], item["name"], record["value"], states=states, parent=parent,
                           box=item["box"], secret=bool(record["secret"]))
        if h is None:
            continue
        handles[item["key"]] = h
        control = _control(record)
        hows = hows_of(record["role"], control)
        if hows:
            box = item["box"]
            pointable = box is not None and box[2] > 0 and box[3] > 0 and not record["offscreen"]
            levels = ("input",) if record["role"] == "canvas" else ("structure", "input") if pointable \
                else ("structure",)
            if record["role"] == "canvas" and not pointable:
                continue
            builder.affordance(h, verbs_of(hows), levels)
            controls[h] = control
    for block in blocks:
        builder.block(block["path"], block["text"])
    builder.fact("url", snap["url"])
    builder.fact("title", snap["title"] or "")
    builder.fact("status", snap["status"])
    builder.fact("controls", controls)
    cut = truncated or any(f["cut"] for f in snap["frames"])
    raw = len(percept.canonical_bytes({"frames": [{k: f[k] for k in ("records", "texts")} for f in snap["frames"]]}))
    return builder.build(env_class=environments.class_of(builder), at=at,
                         cost={"ms": int(ms), "bytes": raw, "tokens": 0}, capture=capture, truncated=cut)


# ---- grounding ---------------------------------------------------------------------------------------------------
_WORD = re.compile(r"[^\W_]+")


def _words(text: str) -> list[str]:
    return _WORD.findall((text or "").casefold())


def pick(intention, how: str, target: str | None, p, *, level: str = LEVEL):
    """(entity or None, ok): the one entity `target` names or the intention's object matches among those able to
    take `how` at `level`; ok is False when no single entity could be chosen (refuse, don't guess)."""
    controls = p.facts.get("controls") or {}
    afforded = {a.h: a.levels for a in p.affordances}
    flagged = set(p.flags.get("injection") or ())

    def able(e):
        if how == "read":
            return True
        return how in hows_of(e.role, controls.get(e.h)) and level in afforded.get(e.h, ())

    if target is not None:
        e = p.entity(target)
        return (e, True) if e is not None and able(e) else (None, False)
    obj = (intention.object or "").strip()
    candidates = [e for e in p.entities if e.name and e.h not in flagged and able(e)]
    folded = obj.casefold()
    words = _words(obj)
    tiers = (lambda e: e.name == obj,
             lambda e: e.name.casefold() == folded,
             lambda e: bool(words) and _contains(_words(e.name), words))
    for matches in tiers:
        found = [e for e in candidates if matches(e)]
        if found:
            return (found[0], True) if len(found) == 1 else (None, False)
    return None, how == "read"


def _contains(haystack: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return any(haystack[i:i + n] == needle for i in range(len(haystack) - n + 1))


def value_source(value, intention, p):
    """(source, ref, literal) of an `act` value (AMENDMENTS A4), or None when it is not usable. `literal` is what
    `perform` types for param and entity sources; a secret has none here (it is resolved inside `perform`)."""
    if value is None:
        return "none", None, None
    if isinstance(value, str):
        value = {"text": value}
    if not isinstance(value, dict) or len(value) != 1:
        return None
    (kind, ref), = value.items()
    if not isinstance(ref, str):
        return None
    if kind == "param":
        literal = intention.parameters.get(ref)
        return ("param", ref, literal) if isinstance(literal, str) else None
    if kind == "secret":
        return "secret", ref, None
    if kind == "entity":
        e = p.entity(ref)
        if e is None or ref in (p.flags.get("injection") or ()) or e.value is None or "secret" in e.states:
            return None
        return "entity", ref, e.value
    if kind == "key":
        return ("key", ref, ref) if valid_key(ref) else None
    if kind == "text":
        return "text", ref, ref
    return None


def _http(url) -> bool:
    try:
        return isinstance(url, str) and 0 < len(url) <= net.MAX_URL_LENGTH and \
            urlsplit(url).scheme.lower() in ("http", "https") and bool(urlsplit(url).hostname)
    except ValueError:
        return False


def _pred(*items) -> tuple[dict, ...]:
    return tuple(predicates.parse(item, literal=True) for item in items)


def _page_target(p) -> tuple[Target, ...]:
    url = p.facts.get("url")
    return (Target("url", url),) if _http(url) else ()


def ground_structure(provider, intention, how, target, value, p):
    """The structure operation for (intention, how, target, value) on percept `p`, or None."""
    if how not in HOW_KINDS and how != "toggle":
        return None
    if how == "go_to":
        return _ground_go_to(provider, intention, target, value, p)
    entity, ok = pick(intention, how, target, p)
    if not ok:
        return None
    source = value_source(value, intention, p)
    if source is None:
        return None
    kind_of_value, ref, literal = source
    controls = p.facts.get("controls") or {}
    if how == "toggle":
        kind = "uncheck" if "checked" in entity.states else "check"
    else:
        kind = HOW_KINDS[how]
    if kind in ("click", "check", "uncheck", "read") and kind_of_value != "none":
        return None
    if kind == "fill" and kind_of_value not in ("param", "secret", "entity", "text"):
        return None
    if kind == "select_option" and kind_of_value not in ("param", "entity", "text"):
        return None
    if kind == "press" and kind_of_value != "key":
        return None
    args = {"page": _redact_url(p.facts.get("url") or "")}
    targets = list(_page_target(p))
    preds: list[dict] = []
    if entity is not None:
        control = controls.get(entity.h) or {}
        args.update(handle=entity.h, role=entity.role, name=(entity.name or "")[:MAX_NAME], control=control)
        href = control.get("href")
        if kind == "click" and entity.role == "link" and _http(href):
            targets.append(Target("url", href))
            preds.append({"p": "url_matches", "pattern": href[:predicates.MAX_PATTERN]})
    if kind_of_value in ("param", "entity"):
        args["value"] = literal
    if kind_of_value == "key":
        args["key"] = ref
    if kind in ("fill", "select_option") and kind_of_value != "secret" and entity is not None:
        preds.append({"p": "value_equals", "target": {"h": entity.h}, "value": literal})
    if kind == "check":
        preds.append({"p": "state_has", "target": {"h": entity.h}, "state": "checked"})
    try:
        return Operation(kind, provider.level, intention.verb, how, intention.i, tuple(targets), args,
                         kind_of_value, ref, target=entity.h if entity is not None else None,
                         predicates=_pred(*preds), idempotent=kind in IDEMPOTENT)
    except (ValueError, predicates.PredicateError):
        return None


def _ground_go_to(provider, intention, target, value, p):
    source, ref, url = "none", None, None
    if isinstance(value, dict) and len(value) == 1:
        (kind, item), = value.items()
        if kind == "param" and isinstance(item, str):
            source, ref, url = "param", item, intention.parameters.get(item)
        elif kind == "entity" and isinstance(item, str):
            source, ref, target = "entity", item, item
        elif kind == "origin" and isinstance(item, str):
            pins = provider._pins
            url = pins.root(item) if pins is not None else None
        else:
            return None
    elif value is not None:
        return None
    if url is None and target is not None:
        e = p.entity(target)
        if e is None or e.role != "link" or target in (p.flags.get("injection") or ()):
            return None
        url = ((p.facts.get("controls") or {}).get(target) or {}).get("href")
        if source == "none":
            source, ref = "entity", target
    if not _http(url):
        return None
    try:
        return Operation("navigate", provider.level, intention.verb, "go_to", intention.i,
                         _page_target(p) + (Target("url", url),), {"url": url}, source, ref,
                         target=target if source == "entity" else None,
                         predicates=_pred({"p": "url_matches", "pattern": (url + "*")[:predicates.MAX_PATTERN]}),
                         idempotent=True)
    except (ValueError, predicates.PredicateError):
        return None


# ---- the provider ------------------------------------------------------------------------------------------------
class StructureWeb:
    """The `structure` level in a `web` environment (SPEC 9.4)."""
    level = "structure"
    environments = ("web",)

    def __init__(self, context=None):
        self._context = context
        self._held: dict = {}
        self._pins: Pins | None = None

    # context
    def _secrets(self):
        values = _opt(self._context, "secret_values")
        values = values() if callable(values) else values
        return tuple(values or ())

    def _timeout(self) -> float:
        return float(_opt(self._context, "timeout", TIMEOUT))

    def _clock(self) -> float:
        clock = _opt(self._context, "clock")
        return float(clock()) if callable(clock) else time.time()

    def available(self, env) -> str | None:
        try:
            if env.kind != "web":
                return "the structure_web provider acts in web environments only"
            _loopback, hosts = granted_hosts(env)
            if not hosts:
                return "the web environment needs a dedicated profile grant"
            if not _throwaway(env) and _opt(self._context, "root") is None:
                return "no folder holds the dedicated browser profile of this grant"
            ok, reason = _browser.BrowserRenderer(None).available()
            return None if ok else reason
        except Exception as error:                 # available never raises
            return f"the web level cannot be checked here ({type(error).__name__})"

    def session(self, env) -> Session:
        key = (env.grant_id, _opt(self._context, "task"))
        held = self._held.get(key)
        if held is not None and not held.dead:
            return held
        if held is not None:
            release(held)
        session = session_for(env, self._context)
        self._held[key] = session
        self._pins = session.pins
        return session

    def perceive(self, env) -> percept.Percept:
        """The page's percept; raises SessionLost when the session cannot answer (killed or not started)."""
        session = self.session(env)
        started = time.monotonic()
        stop = _opt(self._context, "stop") or (lambda: False)
        snap = session.run(lambda s: s.snapshot(), stop=stop, timeout=self._timeout())
        ms = int((time.monotonic() - started) * 1000)
        capture, truncated = None, False
        root, task = _opt(self._context, "root"), _opt(self._context, "task")
        at = self._clock()
        if root is not None and task is not None:
            body = json.dumps({"url": snap["url"], "title": snap["title"], "status": snap["status"],
                               "frames": [{k: f[k] for k in ("records", "texts", "parent", "iframe", "offset")}
                                          for f in snap["frames"]]}, ensure_ascii=False)
            capture, truncated = sidecar.write(root, task, "dom", body, at)
        return build_percept(env, snap, secrets=self._secrets(), at=at, ms=ms, capture=capture, truncated=truncated)

    def ground(self, intention, how, target, value, p) -> Operation | None:
        if p.env_kind != "web":
            return None
        return ground_structure(self, intention, how, target, value, p)

    def _value_of(self, op):
        """The value `perform` types: a secret through the context's callable (never kept), else the operation's."""
        if op.value_source == "secret":
            resolve = _opt(self._context, "secret")
            value = resolve(op.value_ref) if callable(resolve) else None
            return value if isinstance(value, str) else None
        if op.value_source in ("param", "entity"):
            return op.args.get("value")
        if op.value_source in ("text", "key"):
            return op.value_ref
        return None

    def perform(self, op, env, *, stop) -> Effect:
        return self._perform(op, env, stop, "act")

    def _perform(self, op, env, stop, method) -> Effect:
        started = time.monotonic()

        def ms():
            return int((time.monotonic() - started) * 1000)
        if stop():
            return Effect("not_performed", None, 0)
        if op.level != self.level:
            return Effect("not_performed", None, 0)
        value = None if op.kind == "navigate" else self._value_of(op)      # a go_to's URL is in args
        if op.kind != "navigate" and op.value_source != "none" and value is None:
            return Effect("error", "not_found", ms(), {"value": "unavailable"})
        try:
            session = self.session(env)
        except Exception:
            return Effect("error", "crashed", ms())
        limit = self._timeout()
        secrets = self._secrets()
        try:
            facts = session.run(lambda s: getattr(s, method)(op, value, secrets, limit * 1000), stop=stop,
                                timeout=limit)
        except Killed as killed:
            return Effect("error", "timeout" if killed.reason == "timeout" else "crashed", ms(),
                          {"killed": True, "stopped": killed.reason == "cancelled"})
        except _Failed as failed:
            return Effect("error", failed.word, ms(), failed.facts)
        except SessionLost:
            return Effect("error", "crashed", ms())
        return Effect("performed", None, ms(), facts)

    def close(self) -> None:
        for session in list(self._held.values()):
            release(session)
        self._held.clear()


PROVIDERS = [StructureWeb]

__all__ = ["GRACE", "HOW_KINDS", "Killed", "LOOPBACK_HOSTS", "PROVIDERS", "Pins", "SENSITIVE_AUTOCOMPLETE",
           "SESSION_ARGS", "Session", "SessionLost", "StructureWeb", "WALK", "build_percept", "close_task",
           "granted_hosts", "ground_structure", "hows_of", "live_sessions", "pick", "pin", "release",
           "resolver_rule", "session_args", "session_for", "value_source", "verbs_of"]
