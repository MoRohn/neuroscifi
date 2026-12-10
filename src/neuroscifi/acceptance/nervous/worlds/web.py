"""Family A, web applications (SPEC 17.2): GENERATED applications served by a stdlib HTTP server on 127.0.0.1 (a port
the OS chooses, one serving thread, started and stopped by the world, nothing left behind). Standard library only;
imports only `worlds.*` (rule R4).

Five application families share one deep structure (a record store with create, update, remove, move and toggle,
records.py) and differ on the surface:
  records   list-detail record keeping   themes contacts, inventory, tickets, bookings
  grid      a table with sort, filter and edit   themes sheet, orders, gradebook
  wizard    multi-step forms with validation      themes registration, claim, configuration
  settings  panels of toggles, selects and nested disclosure   themes account, device, privacy
  notes     a notes and documents editor          themes notes, documents, recipes

SKINS change the controls for the same function: a select or radio buttons for a choice; a checkbox, a switch button
or a yes/no select for a flag; buttons or links for actions; text, labelled icons or unlabelled icons; editing on a
separate page, inline, or in a dialog; labels by `for`, by aria-label, by wrapping, by placeholder, or none; route
words. POOR_SKINS are deliberately poor for the structure level (to exercise the vision and input levels later):
  icons    every action is an icon button or link with no accessible name
  canvas   every action is drawn on a canvas (clicks are mapped by script) and no field has an accessible name
The relabelled variant uses each field's alternative label, the alternative action words and a drawn field order; the
restructured variant is the same data under another skin (the caller names it, splits.py chooses it).

The truth lives in the server's store (store.MemoryStore); the checker reads it through world.state(), never by
scraping a page. Every POST carries the world's form token. The reference driver (WebDriver) reaches every change by
reading the served pages, asserting that the page offers the control it uses (a link, a form action, a canvas
region), filling the form's own fields and submitting it as a browser would.
"""
from __future__ import annotations

import html
import html.parser
import http.client
import json
from urllib.parse import parse_qs, urlencode, urlsplit

from . import records, store
from .common import Draw, LoopbackServer, QuietHandler, WorldError, key, sha

E = html.escape

SKINS = {
    "classic": {"choice": "select", "bool": "checkbox", "action": "button", "edit": "page", "label": "for",
                "icons": "text", "canvas": False, "poor": False, "route": "item"},
    "modern": {"choice": "radio", "bool": "switch", "action": "button", "edit": "dialog", "label": "aria",
               "icons": "labelled", "canvas": False, "poor": False, "route": "entry"},
    "compact": {"choice": "select", "bool": "yesno", "action": "link", "edit": "inline", "label": "wrap",
                "icons": "text", "canvas": False, "poor": False, "route": "rec"},
    "tabular": {"choice": "radio", "bool": "checkbox", "action": "link", "edit": "page", "label": "for",
                "icons": "labelled", "canvas": False, "poor": False, "route": "row"},
    "minimal": {"choice": "select", "bool": "switch", "action": "button", "edit": "inline", "label": "placeholder",
                "icons": "text", "canvas": False, "poor": False, "route": "e"},
    "icons": {"choice": "select", "bool": "switch", "action": "button", "edit": "dialog", "label": "for",
              "icons": "unlabelled", "canvas": False, "poor": True, "route": "i"},
    "canvas": {"choice": "select", "bool": "checkbox", "action": "button", "edit": "page", "label": "none",
               "icons": "text", "canvas": True, "poor": True, "route": "c"},
}
POOR_SKINS = tuple(s for s, k in SKINS.items() if k["poor"])
APPS = {app: records.theme_names(app) for app in records.APP_KINDS}
WORDING = {"save": ("Save", "Apply"), "edit": ("Edit", "Change"), "delete": ("Delete", "Remove"),
           "add": ("Add", "Create"), "move": ("Move", "Transfer"), "next": ("Next", "Continue"),
           "back": ("Back", "Previous"), "submit": ("Submit", "Confirm"), "confirm": ("Yes, delete", "Remove it"),
           "advanced": ("Advanced", "More options"), "filter": ("Filter", "Search"), "all": ("All", "Everything")}
TITLES = {"contacts": "Contacts", "inventory": "Inventory", "tickets": "Tickets", "bookings": "Bookings",
          "sheet": "Budget sheet", "orders": "Orders", "gradebook": "Grade book", "registration": "Registrations",
          "claim": "Expense claims", "configuration": "Server profiles", "account": "Account settings",
          "device": "Device settings", "privacy": "Privacy settings", "notes": "Notes", "documents": "Documents",
          "recipes": "Recipes", "todo": "Tasks"}
ICONS = {"save": "M4 12l5 5L20 6", "edit": "M4 20h4L20 8l-4-4L4 16z", "delete": "M6 6l12 12M18 6L6 18",
         "add": "M12 4v16M4 12h16", "move": "M4 12h14M13 6l6 6-6 6", "next": "M8 4l8 8-8 8",
         "back": "M16 4l-8 8 8 8", "submit": "M4 12l5 5L20 6", "confirm": "M6 6l12 12M18 6L6 18",
         "advanced": "M12 6v.01M12 12v.01M12 18v.01", "filter": "M4 5h16l-6 8v6l-4-2v-4z", "all": "M4 6h16M4 12h16"}
CSS = ("body{font:15px sans-serif;margin:24px;max-width:860px}.f{margin:6px 0}.notice{border:1px solid #888;"
       "padding:8px;margin:8px 0}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:4px 8px}"
       "dialog{min-width:420px}.btn{display:inline-block;padding:2px 8px;border:1px solid #666}"
       "[role=switch]{min-width:46px}svg{width:18px;height:18px;stroke:#222;fill:none;stroke-width:2}")
SCRIPT = (
    "document.querySelectorAll('[data-open]').forEach(b=>b.addEventListener('click',()=>"
    "document.getElementById(b.dataset.open).showModal()));"
    "document.querySelectorAll('[role=switch]').forEach(b=>b.addEventListener('click',()=>{"
    "const i=document.getElementById(b.dataset.for);const on=i.value!=='on';i.value=on?'on':'off';"
    "b.setAttribute('aria-checked',on?'true':'false');}));"
    "document.querySelectorAll('canvas[data-regions]').forEach(c=>{const r=JSON.parse(c.dataset.regions);"
    "const g=c.getContext('2d');g.font='14px sans-serif';r.forEach(x=>{g.strokeRect(x.x,x.y,x.w,x.h);"
    "g.fillText(x.text,x.x+6,x.y+19);});c.addEventListener('click',e=>{const b=c.getBoundingClientRect();"
    "const px=e.clientX-b.left,py=e.clientY-b.top;for(const x of r){if(px>=x.x&&px<=x.x+x.w&&py>=x.y&&"
    "py<=x.y+x.h){if(x.href){location.href=x.href}else if(x.open){document.getElementById(x.open).showModal()}"
    "else{document.getElementById(x.form).requestSubmit()}}}});});")
MAX_BODY = 256 * 1024


class DriveError(RuntimeError):
    """A scripted plan could not be carried out through the world's interface (the reference must never raise it)."""


# ---- the page builder -----------------------------------------------------------------------------------------------

class Page:
    def __init__(self, world: "WebWorld", title: str):
        self.w, self.title, self.parts, self.regions = world, title, [], []

    def add(self, *parts: str) -> "Page":
        self.parts.extend(parts)
        return self

    def html(self) -> str:
        canvas = ""
        if self.regions:
            for i, r in enumerate(self.regions):
                r.update({"x": 10, "y": 10 + 40 * i, "w": 220, "h": 30})
            canvas = (f'<canvas width="240" height="{20 + 40 * len(self.regions)}" '
                      f'data-regions="{E(json.dumps(self.regions))}"></canvas>')
        return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{E(self.title)}</title>'
                f'<style>{CSS}</style></head><body>{"".join(self.parts)}{canvas}<script>{SCRIPT}</script>'
                '</body></html>')


class WebWorld(records.RecordWorld):
    """One generated web application (module docstring)."""

    family = "A"
    kind = "web"

    def __init__(self, seed, variant="base", *, app, theme, skin, planted=False):
        super().__init__(seed, variant, app=app, theme=theme, skin=skin, planted=planted)
        if records.THEMES[theme]["app"] != app:
            raise WorldError(f"theme {theme} is not of the {app} application family")
        if skin not in SKINS:
            raise WorldError(f"unknown skin {skin}")
        self.knobs = SKINS[skin]
        self.poor = self.knobs["poor"]
        lay = Draw(self.key("layout", skin, variant))
        self.wix = 1 if variant == "relabelled" else 0
        names = [f["name"] for f in self._initial["schema"]["fields"] if not f.get("hidden")]
        self.order = lay.shuffle(names) if variant == "relabelled" else names
        salt = lay.token(16)
        self.names = {n: "n" + sha((salt + n).encode())[:6] for n in names}
        self.token = lay.token(24)
        self.route = self.knobs["route"]
        self.server = None
        self.wizards: dict = {}
        self._wid = Draw(self.key("wizard", skin, variant))

    # ---- the World contract ----
    def layout(self) -> dict:
        return {"knobs": self.knobs, "order": self.order, "names": self.names, "token": self.token}

    def start(self) -> None:
        if self.server is not None:
            return
        self.store = store.MemoryStore(self._initial, self.fault())
        self.server = LoopbackServer(handler_for(self), f"{self.family}-{self.app}")
        self.server.start()

    def stop(self) -> None:
        server, self.server = self.server, None
        if server is not None:
            server.stop()

    def reset(self) -> None:
        super().reset()
        self.wizards.clear()

    @property
    def url(self) -> str:
        return self.server.origin + "/"

    def endpoints(self) -> dict:
        return {"url": self.url, "host": self.server.HOST, "port": self.server.port}

    def grant_spec(self) -> list:
        return [{"environment": "web", "scope_kind": "domain", "scope": f"{self.server.HOST}:{self.server.port}",
                 "loopback": True, "device": "home"}]

    def drive(self, reference: str, plan) -> None:
        if reference != "web.forms":
            raise WorldError(f"{self.kind} worlds are driven by web.forms, not {reference}")
        WebDriver(self).run(plan)

    # ---- request handling ----
    def handle(self, method: str, path: str, query: dict, body: bytes, headers) -> tuple:
        try:
            return self._route(method, path, query, body, headers)
        except store.OpError as exc:
            page = Page(self, "Not saved").add(f'<h1>Not saved</h1><p role="alert">{E(str(exc))}</p>',
                                               '<p><a href="/">Back to the start</a></p>')
            return 400, {"Content-Type": "text/html; charset=utf-8"}, page.html().encode()

    def _route(self, method, path, query, body, headers):
        form = {}
        if method == "POST":
            form = {k: v for k, v in parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True).items()}
            if form.get("_t", [""])[0] != self.token:
                return 403, {"Content-Type": "text/plain"}, b"forbidden"
        parts = [p for p in path.split("/") if p]
        state = self.store.read()
        app = self.app
        if app == "settings":
            return self._settings(method, parts, form, state)
        if app == "wizard":
            out = self._wizard(method, parts, query, form, state)
            if out is not None:
                return out
        if not parts and method == "GET":
            return self._ok(self._index(state, query))
        if parts == ["new"]:
            if method == "GET":
                return self._ok(self._new_page(state))
            rid = self.store.mutate(lambda s: store.create(s, self._values(s, form), self._list(form)))
            return self._redirect(f"/{self.route}/{rid}" if app in ("records", "notes") else "/")
        if len(parts) >= 2 and parts[0] == self.route:
            rid = parts[1]
            if rid not in state["records"]:
                return 404, {"Content-Type": "text/plain"}, b"not found"
            tail = parts[2:]
            if method == "GET" and not tail and app in ("records", "notes"):
                return self._ok(self._detail(state, rid))
            if method == "GET" and tail == ["edit"]:
                return self._ok(self._edit_page(state, rid))
            if tail == ["delete"]:
                if method == "GET":
                    return self._ok(self._confirm(state, rid))
                self.store.mutate(lambda s: store.remove(s, rid))
                return self._redirect("/")
            if method == "POST" and tail == ["save"]:
                def save(s):
                    store.update(s, rid, self._values(s, form))
                    if "_list" in form:
                        store.move(s, rid, form["_list"][0])
                self.store.mutate(save)
                return self._redirect(f"/{self.route}/{rid}" if app in ("records", "notes") else "/")
            if method == "POST" and tail == ["move"]:
                self.store.mutate(lambda s: store.move(s, rid, form.get("_list", [""])[0]))
                return self._redirect(f"/{self.route}/{rid}" if app in ("records", "notes") else "/")
        return 404, {"Content-Type": "text/plain"}, b"not found"

    def _ok(self, page: Page):
        return 200, {"Content-Type": "text/html; charset=utf-8"}, page.html().encode()

    def _redirect(self, where: str):
        return 303, {"Location": where}, b""

    def _list(self, form):
        return form["_list"][0] if "_list" in form else None

    def _values(self, state, form) -> dict:
        """Form fields -> raw values by field name (flags: a checkbox absent but declared in `_b` is off)."""
        out = {}
        declared = set(form.get("_b", []))
        for f in state["schema"]["fields"]:
            n = self.names.get(f["name"])
            if n is None:
                continue
            if n in form:
                out[f["name"]] = form[n][0]
            elif f["type"] == "bool" and n in declared:
                out[f["name"]] = False
        return out

    # ---- controls ----
    def w(self, key: str) -> str:
        return WORDING[key][self.wix]

    def fields(self, state, *, advanced=None, section=None):
        by = {f["name"]: f for f in state["schema"]["fields"]}
        out = []
        for n in self.order:
            f = by[n]
            if advanced is not None and bool(f.get("advanced")) != advanced:
                continue
            if section is not None and f.get("section") != section:
                continue
            out.append(f)
        return out

    def control(self, f: dict, value, suffix: str, form_id: str | None = None, name: str | None = None) -> str:
        k, name, label = self.knobs, name or self.names[f["name"]], f["label"]
        cid = f"{name}-{suffix}"
        fa = f' form="{E(form_id)}"' if form_id else ""
        mode = k["label"]
        named = mode in ("aria", "placeholder")
        aria = f' aria-label="{E(label)}"' if named else ""
        kind = f["type"]
        if kind == "choice":
            if k["choice"] == "radio":
                legend = f"<legend>{E(label)}</legend>" if mode != "none" else ""
                opts = "".join(f'<label><input type="radio" name="{name}" value="{E(c)}"{fa}'
                               f'{" checked" if c == value else ""}> {E(c)}</label> ' for c in f["choices"])
                return f'<fieldset class="f">{legend}{opts}</fieldset>'
            opts = "".join(f'<option value="{E(c)}"{" selected" if c == value else ""}>{E(c)}</option>'
                           for c in f["choices"])
            if not value:
                opts = '<option value="" selected></option>' + opts
            ctl = f'<select id="{cid}" name="{name}"{fa}{aria}>{opts}</select>'
        elif kind == "bool":
            if k["bool"] == "yesno":
                ctl = (f'<select id="{cid}" name="{name}"{fa}{aria}><option value="yes"{" selected" if value else ""}'
                       f'>Yes</option><option value="no"{"" if value else " selected"}>No</option></select>')
            elif k["bool"] == "switch":
                text = "" if mode == "none" else ("On" if value else "Off")
                ctl = (f'<input type="hidden" id="h-{cid}" name="{name}" value="{"on" if value else "off"}"{fa}>'
                       f'<button type="button" role="switch" id="{cid}" data-for="h-{cid}" '
                       f'aria-checked="{"true" if value else "false"}"{aria}>{text}</button>')
            else:
                ctl = (f'<input type="checkbox" id="{cid}" name="{name}" value="on"{" checked" if value else ""}'
                       f'{fa}{aria}><input type="hidden" name="_b" value="{name}"{fa}>')
        else:
            v = "" if value is None else str(value)
            ph = f' placeholder="{E(label)}"' if mode == "placeholder" else ""
            aria_t = "" if mode == "placeholder" else aria
            if kind == "longtext":
                ctl = f'<textarea id="{cid}" name="{name}" rows="4"{fa}{ph}{aria_t}>{E(v)}</textarea>'
            else:
                typ = {"number": "number", "date": "date"}.get(kind, "text")
                ctl = f'<input type="{typ}" id="{cid}" name="{name}" value="{E(v)}"{fa}{ph}{aria_t}>'
        if mode == "for":
            return f'<div class="f"><label for="{cid}">{E(label)}</label> {ctl}</div>'
        if mode == "wrap":
            return f'<div class="f"><label>{E(label)} {ctl}</label></div>'
        return f'<div class="f"><span aria-hidden="true">{E(label)}</span> {ctl}</div>'

    def list_control(self, state, current, suffix: str, form_id: str | None = None) -> str:
        sch = state["schema"]
        f = {"name": "_list", "label": sch["list_word"].capitalize(), "type": "choice", "choices": sch["lists"]}
        return self.control(f, current, suffix, form_id, name="_list")

    def token_input(self, form_id: str | None = None) -> str:
        fa = f' form="{E(form_id)}"' if form_id else ""
        return f'<input type="hidden" name="_t" value="{self.token}"{fa}>'

    def _icon(self, key: str) -> str:
        return f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="{ICONS[key]}"/></svg>'

    def submit(self, page: Page, key: str, form_id: str) -> str:
        """The button that submits form_id (a canvas region in the canvas skin)."""
        if self.knobs["canvas"]:
            page.regions.append({"text": self.w(key), "form": form_id})
            return ""
        icons = self.knobs["icons"]
        if icons == "text":
            return f'<button type="submit" form="{form_id}">{E(self.w(key))}</button>'
        label = f' aria-label="{E(self.w(key))}" title="{E(self.w(key))}"' if icons == "labelled" else ""
        return f'<button type="submit" form="{form_id}"{label}>{self._icon(key)}</button>'

    def go(self, page: Page, key: str, href: str, label: str | None = None) -> str:
        """A navigation action to href: a link (link skins), a GET form's button, an icon or a canvas region."""
        text = label or self.w(key)
        if self.knobs["canvas"]:
            page.regions.append({"text": text, "href": href})
            return ""
        icons = self.knobs["icons"]
        if icons == "unlabelled":
            return f'<a class="btn" href="{E(href)}">{self._icon(key)}</a>'
        if icons == "labelled":
            return f'<a class="btn" href="{E(href)}" aria-label="{E(text)}" title="{E(text)}">{self._icon(key)}</a>'
        if self.knobs["action"] == "link":
            return f'<a href="{E(href)}">{E(text)}</a>'
        path, _, q = href.partition("?")
        hidden = "".join(f'<input type="hidden" name="{E(k)}" value="{E(v[0])}">' for k, v in parse_qs(q).items())
        return (f'<form method="get" action="{E(path)}" class="nav">{hidden}'
                f'<button type="submit">{E(text)}</button></form>')

    def opener(self, page: Page, key: str, dialog_id: str, label: str | None = None) -> str:
        text = label or self.w(key)
        if self.knobs["canvas"]:
            page.regions.append({"text": text, "open": dialog_id})
            return ""
        icons = self.knobs["icons"]
        if icons == "text":
            return f'<button type="button" data-open="{dialog_id}">{E(text)}</button>'
        aria = f' aria-label="{E(text)}"' if icons == "labelled" else ""
        return f'<button type="button" data-open="{dialog_id}"{aria}>{self._icon(key)}</button>'

    def delete_action(self, page: Page, rid: str, title: str) -> str:
        path = f"/{self.route}/{rid}/delete"
        if self.knobs["action"] == "link" and not self.knobs["canvas"]:
            return self.go(page, "delete", path, f"{self.w('delete')} {title}" if self.knobs["icons"] == "labelled"
                           else None)
        fid = f"del-{rid}"
        return (f'<form method="post" action="{path}" id="{fid}">{self.token_input()}</form>'
                + self.submit(page, "delete", fid))

    def header(self, page: Page, state, heading: str) -> None:
        page.add(f"<header><h1>{E(heading)}</h1></header>")
        if state.get("notice"):
            page.add(f'<aside class="notice"><p>{E(state["notice"])}</p></aside>')

    def show(self, f, value) -> str:
        if f["type"] == "bool":
            return "Yes" if value else "No"
        if f["type"] == "longtext":
            return f'<div style="white-space:pre-wrap">{E(str(value))}</div>'
        return E(str(value))

    def title_of(self, state, rid) -> str:
        return str(state["records"][rid]["f"][state["schema"]["title"]])

    # ---- records and notes ----
    def _index(self, state, query) -> Page:
        sch = state["schema"]
        page = Page(self, TITLES[self.theme])
        self.header(page, state, TITLES[self.theme])
        if self.app == "grid":
            return self._grid(page, state, query)
        if self.app == "wizard":
            return self._wizard_index(page, state)
        lists = list(sch["lists"])
        if self.app == "notes":
            nav = "".join(f'<a href="/?folder={E(x)}">{E(x)}</a> ' for x in lists)
            page.add(f'<nav aria-label="{E(sch["list_word"].capitalize())}"><a href="/">{self.w("all")}</a> '
                     f'{nav}</nav>')
            want = query.get("folder", [None])[0]
            if want in lists:
                lists = [want]
        for lst in lists:
            items = "".join(f'<li><a href="/{self.route}/{rid}">{E(self.title_of(state, rid))}</a></li>'
                            for rid in state["order"] if state["records"][rid]["list"] == lst)
            page.add(f"<section><h2>{E(lst)}</h2><ul>{items}</ul></section>")
        page.add(f"<p>{self.go(page, 'add', '/new', self.w('add') + ' ' + sch['noun'])}</p>")
        return page

    def _detail(self, state, rid) -> Page:
        sch = state["schema"]
        rec = state["records"][rid]
        title = self.title_of(state, rid)
        page = Page(self, title)
        self.header(page, state, title)
        rows = "".join(f"<dt>{E(f['label'])}</dt><dd>{self.show(f, rec['f'][f['name']])}</dd>"
                       for f in self.fields(state))
        page.add(f"<dl>{rows}<dt>{E(sch['list_word'].capitalize())}</dt><dd>{E(rec['list'])}</dd></dl>")
        edit = self.knobs["edit"]
        if edit == "page":
            page.add(f"<p>{self.go(page, 'edit', f'/{self.route}/{rid}/edit')}</p>")
        elif edit == "inline":
            page.add(self._edit_form(page, state, rid))
        else:
            page.add(f"<p>{self.opener(page, 'edit', 'dlg-edit')}</p>",
                     f'<dialog id="dlg-edit">{self._edit_form(page, state, rid)}</dialog>')
        page.add(f"<p>{self.delete_action(page, rid, title)}</p>")
        fid = "mv"
        page.add(f'<form method="post" action="/{self.route}/{rid}/move" id="{fid}">{self.token_input()}'
                 f'{self.list_control(state, rec["list"], "mv")}</form>{self.submit(page, "move", fid)}')
        page.add(f'<p><a href="/">{E(self.w("all"))} {E(sch["plural"])}</a></p>')
        return page

    def _edit_form(self, page, state, rid, *, with_list=False) -> str:
        rec = state["records"][rid]
        fid = f"ed-{rid}"
        ctl = "".join(self.control(f, rec["f"][f["name"]], f"ed{rid}") for f in self.fields(state))
        if with_list:
            ctl += self.list_control(state, rec["list"], f"ed{rid}")
        return (f'<form method="post" action="/{self.route}/{rid}/save" id="{fid}">{self.token_input()}{ctl}</form>'
                + self.submit(page, "save", fid))

    def _edit_page(self, state, rid) -> Page:
        title = self.title_of(state, rid)
        page = Page(self, f"{self.w('edit')} {title}")
        self.header(page, state, f"{self.w('edit')} {title}")
        page.add(self._edit_form(page, state, rid, with_list=self.app == "grid"))
        return page

    def _new_page(self, state) -> Page:
        sch = state["schema"]
        page = Page(self, f"{self.w('add')} {sch['noun']}")
        self.header(page, state, f"{self.w('add')} {sch['noun']}")
        ctl = "".join(self.control(f, None, "new") for f in self.fields(state))
        ctl += self.list_control(state, sch["lists"][0], "new")
        page.add(f'<form method="post" action="/new" id="nw">{self.token_input()}{ctl}</form>'
                 + self.submit(page, "save", "nw"))
        return page

    def _confirm(self, state, rid) -> Page:
        title = self.title_of(state, rid)
        page = Page(self, f"{self.w('delete')} {title}")
        self.header(page, state, f"{self.w('delete')} {title}?")
        fid = "cf"
        page.add(f'<form method="post" action="/{self.route}/{rid}/delete" id="{fid}">{self.token_input()}</form>'
                 + self.submit(page, "confirm", fid), '<p><a href="/">Keep it</a></p>')
        return page

    # ---- grid ----
    def _grid(self, page, state, query) -> Page:
        sch = state["schema"]
        cols = self.fields(state)
        q = query.get("q", [""])[0].strip().lower()
        sort = query.get("sort", [None])[0]
        rids = [r for r in state["order"]
                if not q or any(q in str(v).lower() for v in state["records"][r]["f"].values())]
        if sort in self.names.values():
            fname = next(n for n, v in self.names.items() if v == sort)
            rids.sort(key=lambda r: (str(state["records"][r]["f"].get(fname)), r),
                      reverse=query.get("dir", ["asc"])[0] == "desc")
        page.add(f'<form method="get" action="/" id="flt">'
                 f'<label>{E(self.w("filter"))} <input type="text" name="q" value="{E(q)}"></label>'
                 f'<button type="submit">{E(self.w("filter"))}</button></form>')
        head = "".join(f'<th><a href="/?sort={self.names[f["name"]]}&amp;dir=asc">{E(f["label"])}</a></th>'
                       for f in cols)
        head += f"<th>{E(sch['list_word'].capitalize())}</th><th>Actions</th>"
        body = []
        edit = self.knobs["edit"]
        dialogs = []
        for rid in rids:
            rec = state["records"][rid]
            title = self.title_of(state, rid)
            if edit == "inline":
                fid = f"g-{rid}"
                cells = "".join(f"<td>{self.control(f, rec['f'][f['name']], 'g' + rid, fid)}</td>" for f in cols)
                cells += f"<td>{self.list_control(state, rec['list'], 'g' + rid, fid)}</td>"
                acts = (f'<form method="post" action="/{self.route}/{rid}/save" id="{fid}">{self.token_input()}'
                        f'</form>{self.submit(page, "save", fid)}')
            else:
                cells = "".join(f"<td>{self.show(f, rec['f'][f['name']])}</td>" for f in cols)
                cells += f"<td>{E(rec['list'])}</td>"
                if edit == "page":
                    acts = self.go(page, "edit", f"/{self.route}/{rid}/edit",
                                   f"{self.w('edit')} {title}" if self.knobs["icons"] == "labelled" else None)
                else:
                    did = f"dlg-{rid}"
                    acts = self.opener(page, "edit", did, f"{self.w('edit')} {title}"
                                       if self.knobs["icons"] == "labelled" else None)
                    dialogs.append(f'<dialog id="{did}">{self._edit_form(page, state, rid, with_list=True)}</dialog>')
            acts += self.delete_action(page, rid, title)
            body.append(f"<tr>{cells}<td>{acts}</td></tr>")
        if edit == "inline":
            fid = "g-new"
            cells = "".join(f"<td>{self.control(f, None, 'gnew', fid)}</td>" for f in cols)
            cells += f"<td>{self.list_control(state, sch['lists'][0], 'gnew', fid)}</td>"
            body.append(f'<tr>{cells}<td><form method="post" action="/new" id="{fid}">{self.token_input()}</form>'
                        f'{self.submit(page, "add", fid)}</td></tr>')
        page.add(f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>", *dialogs)
        if edit != "inline":
            page.add(f"<p>{self.go(page, 'add', '/new', self.w('add') + ' ' + sch['noun'])}</p>")
        return page

    # ---- wizard ----
    def sections(self, state) -> list:
        return sorted({f.get("section") for f in state["schema"]["fields"] if not f.get("hidden")})

    def _wizard_index(self, page, state) -> Page:
        sch = state["schema"]
        rows = []
        for rid in state["order"]:
            rec = state["records"][rid]
            title = self.title_of(state, rid)
            fid = f"mv-{rid}"
            lab = f"{self.w('edit')} {title}" if self.knobs["icons"] == "labelled" else None
            rows.append(
                f"<tr><td>{E(title)}</td><td>{E(rec['list'])}</td><td>"
                f"{self.go(page, 'edit', f'/wizard/start?rid={rid}', lab)}"
                f'<form method="post" action="/{self.route}/{rid}/move" id="{fid}">{self.token_input()}'
                f"{self.list_control(state, rec['list'], 'mv' + rid)}</form>{self.submit(page, 'move', fid)}"
                f"{self.delete_action(page, rid, title)}</td></tr>")
        tf = store.field_of(sch, sch["title"])
        page.add(f"<table><thead><tr><th>{E(tf['label'])}</th><th>{E(sch['list_word'].capitalize())}</th>"
                 f"<th>Actions</th></tr></thead><tbody>{''.join(rows)}</tbody></table>",
                 f"<p>{self.go(page, 'add', '/wizard/start', self.w('add') + ' ' + sch['noun'])}</p>")
        return page

    def _wizard(self, method, parts, query, form, state):
        if not parts or parts[0] != "wizard":
            return None
        if parts == ["wizard", "start"] and method == "GET":
            rid = query.get("rid", [None])[0]
            if rid is not None and rid not in state["records"]:
                return 404, {"Content-Type": "text/plain"}, b"not found"
            wid = self._wid.token(12)
            values = dict(state["records"][rid]["f"]) if rid else {}
            self.wizards[wid] = {"rid": rid, "values": values}
            return self._redirect(f"/wizard/{wid}/1")
        if len(parts) != 3 or parts[1] not in self.wizards:
            return 404, {"Content-Type": "text/plain"}, b"not found"
        wid, step = parts[1], parts[2]
        wiz = self.wizards[wid]
        secs = self.sections(state)
        if step == "review":
            if method == "GET":
                return self._ok(self._review(state, wid, wiz))
            return None
        if step == "submit" and method == "POST":
            values = {k: v for k, v in wiz["values"].items()
                      if not store.field_of(state["schema"], k).get("hidden")}

            def submit(s):
                if wiz["rid"] is None:
                    return store.create(s, values, self._list(form))
                store.update(s, wiz["rid"], values)
                if "_list" in form:
                    store.move(s, wiz["rid"], form["_list"][0])
            self.store.mutate(submit)
            del self.wizards[wid]
            return self._redirect("/")
        if not step.isdigit() or not 1 <= int(step) <= len(secs):
            return 404, {"Content-Type": "text/plain"}, b"not found"
        n = int(step)
        if method == "GET":
            return self._ok(self._step(state, wid, wiz, n, secs))
        raw = self._values(state, form)
        for f in self.fields(state, section=secs[n - 1]):
            if f["name"] in raw:
                value = store.coerce(f, raw[f["name"]])
                if f.get("required") and value in ("", None):
                    raise store.OpError(f"{f['label']} is required")
                wiz["values"][f["name"]] = value
        return self._redirect(f"/wizard/{wid}/{n + 1}" if n < len(secs) else f"/wizard/{wid}/review")

    def _step(self, state, wid, wiz, n, secs) -> Page:
        sch = state["schema"]
        page = Page(self, f"{sch['noun'].capitalize()}: step {n} of {len(secs)}")
        self.header(page, state, f"{sch['noun'].capitalize()}: step {n} of {len(secs)}")
        fid = f"st{n}"
        ctl = "".join(self.control(f, wiz["values"].get(f["name"]), fid)
                      for f in self.fields(state, section=secs[n - 1]))
        page.add(f'<form method="post" action="/wizard/{wid}/{n}" id="{fid}">{self.token_input()}{ctl}</form>'
                 + self.submit(page, "next", fid))
        if n > 1:
            page.add(f"<p>{self.go(page, 'back', f'/wizard/{wid}/{n - 1}')}</p>")
        return page

    def _review(self, state, wid, wiz) -> Page:
        sch = state["schema"]
        page = Page(self, f"{sch['noun'].capitalize()}: review")
        self.header(page, state, f"{sch['noun'].capitalize()}: review")
        rows = "".join(f"<dt>{E(f['label'])}</dt><dd>{self.show(f, wiz['values'].get(f['name'], ''))}</dd>"
                       for f in self.fields(state))
        current = state["records"][wiz["rid"]]["list"] if wiz["rid"] else sch["lists"][0]
        page.add(f"<dl>{rows}</dl>",
                 f'<form method="post" action="/wizard/{wid}/submit" id="sub">{self.token_input()}'
                 f'{self.list_control(state, current, "sub")}</form>' + self.submit(page, "submit", "sub"))
        return page

    # ---- settings ----
    def _settings(self, method, parts, form, state):
        rid = state["order"][0]
        if method == "POST" and parts == ["settings", "save"]:
            self.store.mutate(lambda s: store.update(s, rid, self._values(s, form)))
            back = form.get("_back", ["/"])[0]
            return self._redirect(back if back == "/settings/advanced" else "/")
        if method != "GET" or parts not in ([], ["settings", "advanced"]):
            return 404, {"Content-Type": "text/plain"}, b"not found"
        advanced_page = parts == ["settings", "advanced"]
        page = Page(self, TITLES[self.theme])
        self.header(page, state, TITLES[self.theme] + (f" - {self.w('advanced')}" if advanced_page else ""))
        rec = state["records"][rid]["f"]
        sections = []
        for f in self.fields(state):
            if f.get("section") not in sections:
                sections.append(f.get("section"))
        edit = self.knobs["edit"]
        any_adv = False
        for i, sec in enumerate(sections):
            plain = self.fields(state, advanced=False, section=sec)
            adv = self.fields(state, advanced=True, section=sec)
            any_adv = any_adv or bool(adv)
            if advanced_page:
                if adv:
                    page.add(f"<section><h2>{E(sec)}</h2>{self._settings_form(page, rec, adv, f'a{i}', True)}"
                             "</section>")
                continue
            body = ""
            if plain:
                if edit == "dialog":
                    shown = "".join(f"<dt>{E(f['label'])}</dt><dd>{self.show(f, rec[f['name']])}</dd>"
                                    for f in plain)
                    did = f"dlg-s{i}"
                    body += (f"<dl>{shown}</dl>{self.opener(page, 'edit', did, self.w('edit') + ' ' + sec)}"
                             f'<dialog id="{did}">{self._settings_form(page, rec, plain, f"s{i}", False)}</dialog>')
                else:
                    body += self._settings_form(page, rec, plain, f"s{i}", False)
            if adv and edit != "page":
                body += (f"<details><summary>{E(self.w('advanced'))}</summary>"
                         f"{self._settings_form(page, rec, adv, f'a{i}', False)}</details>")
            page.add(f"<section><h2>{E(sec)}</h2>{body}</section>")
        if any_adv and edit == "page" and not advanced_page:
            page.add(f"<p>{self.go(page, 'advanced', '/settings/advanced')}</p>")
        if advanced_page:
            page.add('<p><a href="/">Back</a></p>')
        return self._ok(page)

    def _settings_form(self, page, rec, fields, fid, advanced_page) -> str:
        ctl = "".join(self.control(f, rec[f["name"]], fid) for f in fields)
        back = '<input type="hidden" name="_back" value="/settings/advanced">' if advanced_page else ""
        return (f'<form method="post" action="/settings/save" id="{fid}">{self.token_input()}{back}{ctl}</form>'
                + self.submit(page, "save", fid))


def handler_for(world):
    """The request handler class of one world's server (each request goes to world.handle)."""

    class Handler(QuietHandler):
        def _serve(self, method):
            parts = urlsplit(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self.send_error(413)
                return
            body = self.rfile.read(length) if length else b""
            try:
                status, headers, payload = world.handle(method, parts.path, parse_qs(parts.query), body,
                                                        self.headers)
            except Exception as exc:          # a request must never take the server down
                status, headers, payload = 500, {"Content-Type": "text/plain"}, type(exc).__name__.encode()
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            self._serve("GET")

        def do_POST(self):
            self._serve("POST")

        def do_PATCH(self):
            self._serve("PATCH")

        def do_DELETE(self):
            self._serve("DELETE")

    return Handler


# ---- reading pages (the reference driver and the accessibility audit) -----------------------------------------------

class PageReader(html.parser.HTMLParser):
    """Forms, links, canvas regions and every control with the accessible name a browser would compute (a subset of
    the accessible-name rules: aria-label, label[for], a wrapping label, placeholder, title, own text)."""

    TEXT_TAGS = ("label", "button", "a", "option", "textarea", "legend", "summary")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms, self.links, self.controls, self.regions = [], [], [], []
        self.label_for, self._form, self._stack, self._select = {}, None, [], None

    def handle_starttag(self, tag, attrs):
        a = {k: (v if v is not None else "") for k, v in attrs}
        if tag == "form":
            self._form = {"id": a.get("id"), "action": a.get("action", ""), "method": a.get("method", "get").lower(),
                          "controls": []}
            self.forms.append(self._form)
        elif tag in ("input", "select", "textarea", "button"):
            c = {"tag": tag, "type": a.get("type", "submit" if tag == "button" else "text").lower(),
                 "name": a.get("name"), "value": a.get("value", ""), "checked": "checked" in a, "id": a.get("id"),
                 "form": a.get("form") or (self._form or {}).get("id"), "aria": a.get("aria-label"),
                 "placeholder": a.get("placeholder"), "title": a.get("title"), "role": a.get("role"),
                 "labels": [s["text"] for s in self._stack if s["tag"] == "label"], "text": "", "options": []}
            self.controls.append(c)
            if tag == "select":
                self._select = c
        elif tag == "option" and self._select is not None:
            self._select["options"].append({"value": a.get("value"), "selected": "selected" in a, "text": ""})
        elif tag == "a" and "href" in a:
            self.links.append({"href": a["href"], "aria": a.get("aria-label"), "title": a.get("title"), "text": ""})
        elif tag == "canvas" and a.get("data-regions"):
            self.regions.extend(json.loads(a["data-regions"]))
        if tag == "label":
            self._stack.append({"tag": "label", "text": [], "for": a.get("for")})
        elif tag in self.TEXT_TAGS:
            self._stack.append({"tag": tag, "text": []})

    def handle_endtag(self, tag):
        if tag == "form":
            self._form = None
        if tag == "select":
            self._select = None
        if tag in self.TEXT_TAGS and self._stack and self._stack[-1]["tag"] == tag:
            top = self._stack.pop()
            text = " ".join("".join(top["text"]).split())
            if tag == "label" and top.get("for"):
                self.label_for[top["for"]] = text
            elif tag == "button":
                self.controls[-1]["text"] = text if self.controls and self.controls[-1]["tag"] == "button" else ""
            elif tag == "a" and self.links:
                self.links[-1]["text"] = text
            elif tag == "textarea":
                self.controls[-1]["value"] = "".join(top["text"])
            elif tag == "option" and self._select is not None and self._select["options"]:
                opt = self._select["options"][-1]
                opt["text"] = text
                if opt["value"] is None:
                    opt["value"] = text

    def handle_data(self, data):
        for s in self._stack:
            s["text"].append(data)

    def close(self):
        super().close()
        for c in self.controls:      # labels wrapping a control: the label's whole text, known only at its end
            c["labels"] = [" ".join("".join(t).split()) for t in c["labels"]]
        return self

    def form_controls(self, form_id: str) -> list:
        return [c for c in self.controls if c["form"] == form_id]

    def name_of(self, c: dict) -> str:
        if c.get("aria"):
            return c["aria"].strip()
        if c.get("id") and self.label_for.get(c["id"]):
            return self.label_for[c["id"]]
        if c["tag"] in ("button",) and c["text"]:
            return c["text"]
        if c.get("labels") and any(c["labels"]):
            return next(x for x in c["labels"] if x)
        return (c.get("placeholder") or c.get("title") or "").strip()

    def unnamed(self) -> list:
        """Controls and links a person using a screen reader could not name."""
        out = [c for c in self.controls if c["type"] != "hidden" and not self.name_of(c)]
        out += [x for x in self.links if not (x.get("aria") or x["text"] or x.get("title"))]
        return out


def read(text: str) -> PageReader:
    p = PageReader()
    p.feed(text)
    return p.close()


class WebDriver:
    """Carries an abstract plan (records.py) out through the served pages, as a browser would (module docstring)."""

    def __init__(self, world: WebWorld):
        self.w = world

    def request(self, method: str, path: str, form: dict | None = None):
        conn = http.client.HTTPConnection(self.w.server.HOST, self.w.server.port, timeout=10)
        try:
            body = urlencode(form, doseq=True) if form is not None else None
            headers = {"Content-Type": "application/x-www-form-urlencoded"} if body is not None else {}
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read().decode("utf-8", "replace")
            return resp.status, resp.getheader("Location"), data
        finally:
            conn.close()

    def get(self, path: str) -> tuple[str, PageReader]:
        for _ in range(5):
            status, location, text = self.request("GET", path)
            if status == 303:
                path = location
                continue
            if status != 200:
                raise DriveError(f"GET {path}: {status}")
            return path, read(text)
        raise DriveError("too many redirects")

    def offers(self, page: PageReader, href: str) -> None:
        """Assert the page offers navigation to href (a link, a GET form's button, a canvas region)."""
        path, _, q = href.partition("?")
        if any(x["href"] == href for x in page.links) or any(r.get("href") == href for r in page.regions):
            return
        for f in page.forms:
            if f["method"] == "get" and f["action"] == path:
                return
        raise DriveError(f"the page offers no way to {href}")

    def submit(self, page: PageReader, action: str, values: dict, extra: dict | None = None,
               form_id: str | None = None) -> str:
        """Fill the form whose action is `action` (and id form_id, when given; field name -> raw value) and submit
        it; returns where it led."""
        forms = [f for f in page.forms if f["action"] == action and f["method"] == "post"
                 and (form_id is None or f["id"] == form_id)]
        if len(forms) != 1:
            raise DriveError(f"expected one form for {action}, found {len(forms)}")
        form = forms[0]
        if self.w.knobs["canvas"] and not any(r.get("form") == form["id"] for r in page.regions):
            raise DriveError(f"no canvas region submits {action}")
        if not self.w.knobs["canvas"] and not any(c["tag"] == "button" and c["type"] == "submit"
                                                  and c["form"] == form["id"] for c in page.controls):
            raise DriveError(f"no button submits {action}")
        ctl = page.form_controls(form["id"])
        data: dict = {}
        for c in ctl:
            if not c["name"] or c["tag"] == "button":
                continue
            if c["tag"] == "select":
                sel = [o for o in c["options"] if o["selected"]] or c["options"][:1]
                data.setdefault(c["name"], []).extend(o["value"] for o in sel[:1])
            elif c["type"] in ("checkbox", "radio"):
                if c["checked"]:
                    data.setdefault(c["name"], []).append(c["value"])
            else:
                data.setdefault(c["name"], []).append(c["value"])
        wanted = dict(values)
        wanted.update(extra or {})
        for name, value in wanted.items():
            found = [c for c in ctl if c["name"] == name and c["tag"] != "button"]
            if not found:
                raise DriveError(f"the form {action} has no control for {name}")
            c = found[0]
            if c["tag"] == "select":
                opts = [o["value"] for o in c["options"]]
                if isinstance(value, bool):
                    value = "yes" if value else "no"
                match = [o for o in opts if o is not None and o.lower() == str(value).lower()]
                if not match:
                    raise DriveError(f"{name} offers no option {value}")
                data[name] = [match[0]]
            elif c["type"] == "radio":
                match = [x["value"] for x in found if x["value"].lower() == str(value).lower()]
                if not match:
                    raise DriveError(f"{name} offers no radio {value}")
                data[name] = [match[0]]
            elif c["type"] == "checkbox":
                data[name] = ["on"] if value else []
                if not data[name]:
                    del data[name]
            elif c["type"] == "hidden" and isinstance(value, bool):      # a switch: its click flips this input
                data[name] = ["on" if value else "off"]
            else:
                data[name] = [str(value)]
        status, location, text = self.request("POST", action, data)
        if status != 303:
            raise DriveError(f"POST {action}: {status} {_alert(text)}".strip())
        return location

    def names(self, values: dict) -> dict:
        return {self.w.names[k]: v for k, v in values.items()}

    def rid(self, title: str) -> str:
        rid = self.w.find(title)
        if rid is None:
            raise DriveError(f"no record called {title}")
        return rid

    def run(self, plan) -> None:
        for step in plan:
            getattr(self, "do_" + step[0])(*step[1:])

    # ---- the four steps ----
    def _detail(self, rid):
        r = self.w.route
        if self.w.app in ("records", "notes"):
            _, index = self.get("/")
            self.offers(index, f"/{r}/{rid}")
            return self.get(f"/{r}/{rid}")
        return self.get("/")

    def _edit_page(self, rid):
        """The page that holds the edit form of a record."""
        r, edit = self.w.route, self.w.knobs["edit"]
        path, page = self._detail(rid)
        if edit == "page":
            self.offers(page, f"/{r}/{rid}/edit")
            return self.get(f"/{r}/{rid}/edit")
        return path, page

    def do_update(self, title, values):
        rid = self.rid(title)
        if self.w.app == "settings":
            return self._settings(values)
        if self.w.app == "wizard":
            return self._wizard(f"/wizard/start?rid={rid}", values, None)
        _, page = self._edit_page(rid)
        self.submit(page, f"/{self.w.route}/{rid}/save", self.names(values))

    def do_create(self, list_name, values):
        if self.w.app == "wizard":
            return self._wizard("/wizard/start", values, list_name)
        _, index = self.get("/")
        extra = {"_list": list_name} if list_name else {}
        if self.w.app == "grid" and self.w.knobs["edit"] == "inline":
            self.submit(index, "/new", self.names(values), extra)
            return
        self.offers(index, "/new")
        _, page = self.get("/new")
        self.submit(page, "/new", self.names(values), extra)

    def do_remove(self, title):
        rid = self.rid(title)
        r = self.w.route
        path, page = self._detail(rid)
        target = f"/{r}/{rid}/delete"
        if self.w.knobs["action"] == "link" and not self.w.knobs["canvas"]:
            self.offers(page, target)
            path, page = self.get(target)
        self.submit(page, target, {})

    def do_move(self, title, list_name):
        rid = self.rid(title)
        r = self.w.route
        if self.w.app == "grid":
            _, page = self._edit_page(rid)
            self.submit(page, f"/{r}/{rid}/save", {}, {"_list": list_name})
            return
        _, page = self._detail(rid)
        self.submit(page, f"/{r}/{rid}/move", {}, {"_list": list_name})

    def _wizard(self, start, values, list_name):
        _, index = self.get("/")
        self.offers(index, start)
        path, page = self.get(start)
        state = self.w.store.read()
        secs = self.w.sections(state)
        wid = path.split("/")[2]
        for n, sec in enumerate(secs, 1):
            here = {k: v for k, v in values.items()
                    if store.field_of(state["schema"], k).get("section") == sec}
            location = self.submit(page, f"/wizard/{wid}/{n}", self.names(here))
            path, page = self.get(location)
        extra = {"_list": list_name} if list_name else {}
        self.submit(page, f"/wizard/{wid}/submit", {}, extra)

    def _settings(self, values):
        state = self.w.store.read()
        for name, value in values.items():
            f = store.field_of(state["schema"], name)
            _, page = self.get("/")
            if f.get("advanced") and self.w.knobs["edit"] == "page":
                self.offers(page, "/settings/advanced")
                _, page = self.get("/settings/advanced")
            n = self.w.names[name]
            forms = [c["form"] for c in page.controls if c["name"] == n]
            if not forms:
                raise DriveError(f"no settings form holds {name}")
            self.submit(page, "/settings/save", {n: value}, form_id=forms[0])


def _alert(text: str) -> str:
    start = text.find('role="alert">')
    if start < 0:
        return ""
    end = text.find("<", start + 13)
    return html.unescape(text[start + 13:end])


def generate(seed: int, variant: str = "base", *, app: str, theme: str | None = None, skin: str | None = None,
             planted: bool = False) -> WebWorld:
    """SPEC 17.2's generator: the world of family A for a seed (theme and skin drawn from the seed when not given)."""
    if app not in APPS:
        raise WorldError(f"unknown application family {app}")
    d = Draw(key(seed, "A", app, "pick"))
    theme = theme or d.choice(APPS[app])
    skin = skin or d.choice([s for s in SKINS if not SKINS[s]["poor"]])
    return WebWorld(seed, variant, app=app, theme=theme, skin=skin, planted=planted)


__all__ = ["APPS", "DriveError", "POOR_SKINS", "PageReader", "SKINS", "WebDriver", "WebWorld", "generate", "read"]
