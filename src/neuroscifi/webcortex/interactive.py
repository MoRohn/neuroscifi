"""Read bounded public page controls. Never enter question text into a page, submit a form or click arbitrary links."""
import html
import re

from .types import FetchError

_VALUE = re.compile(r"(?<![\w.])(?:[12]\d{3}(?:-\d\d-\d\d)?|v?\d{1,4}(?:\.\d{1,5}){1,3}|"
                    r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)(?!\w|\.\d)", re.I)
_CONTROL = re.compile(rb"<select\b|<input\b[^>]{0,256}type=['\"]date|\brole\s*=\s*['\"]combobox", re.I)
_DYNAMIC = re.compile(rb"\baria-busy=['\"]true|\bdata-reactroot|<noscript[^>]*>[^<]{0,100}javascript|"
                      rb"\b(?:loading (?:results|data|content)|please enable javascript)\b", re.I)
_LABEL = re.compile(r"\b(year|date|day|season|version|release|period|filter)\b", re.I)


def selection(question):
    text = re.sub(r"https?://\S+", "", question)
    values = set(_VALUE.findall(text))
    pages = re.findall(r"\bpage +([1-9]\d{0,2})\b", text, re.I)
    if len(pages) == 1 and not values:
        return "page:" + pages[0]
    return values.pop() if len(values) == 1 else None


def reason(question, result):
    if result.content_type not in ("text/html", "application/xhtml+xml"):
        return None
    body = result.body or b""
    target = selection(question)
    if target and target.startswith("page:") and re.search(rb"aria-current|rel=.next", body, re.I):
        return "selection"
    if target and _CONTROL.search(body) and (target.encode().lower() in body.lower() or
                                             _LABEL.search(body[:65536].decode("utf-8", "ignore"))):
        return "selection"
    if re.search(rb"<script\b", body, re.I) and (_DYNAMIC.search(body) or b"<details" in body.lower()):
        return "dynamic_content"
    return None


def matching_control(page, target):
    if target.startswith("page:"):
        return page.locator('[aria-current="page"]:visible').count() > 0
    return _filters(page, target).count() > 0


def _filters(page, target):
    controls = page.get_by_role("combobox", name=_LABEL)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", target):
        dates = page.get_by_label(_LABEL).and_(page.locator('input[type=date]:visible'))
        controls = controls.or_(dates)
    return controls


def filtered(page, target, remaining_ms):
    """Require an unambiguous labelled control, the selected option, and a visible result for the same value.
    Retain only the matching output/rows so another year's default data cannot become the answer."""
    def refuse():
        raise FetchError("decode_error", page.url.split("?")[0], "Could not verify the requested filter and result")

    controls = _filters(page, target)
    controls.first.wait_for(state="visible", timeout=min(1300, remaining_ms()))
    if controls.count() != 1:
        refuse()
    control = controls.first
    date_input = control.evaluate("e => e instanceof HTMLInputElement && e.type === 'date' && !e.form")
    if date_input:
        before, index = control.input_value(), target
    else:
        if not control.evaluate("e => e instanceof HTMLSelectElement && !e.multiple && !e.form"):
            refuse()
        options = control.get_by_role("option", name=re.compile(r"^" + re.escape(target) + "$", re.I),
                                      include_hidden=True)
        if options.count() != 1:
            refuse()
        index = options.first.evaluate("e => e.index")
        before = control.evaluate("e => e.selectedIndex")
    url = page.url
    results = "output,[role=status],[data-result],table tbody tr,main article p,main p"
    read = """selector => Array.from(document.querySelectorAll(selector)).slice(0,500)
        .filter(e => e.getClientRects().length && !e.closest('[hidden],[aria-busy=true]'))
        .map(e => e.innerText.trim().slice(0,4096))"""
    original = page.evaluate(read, results)
    if index != before:
        if date_input:
            control.fill(target, timeout=min(1500, remaining_ms()))
        else:
            control.select_option(index=index, timeout=min(1500, remaining_ms()))
    pattern = re.compile(r"(?<![\w.])" + re.escape(target) + r"(?!\w|\.\d)", re.I)
    # Observe changes using the page's state, never by assuming a network-idle event means the data changed.
    page.wait_for_function("""([readBefore, changed, selector, target]) => {
      const texts = (""" + read + """)(selector);
      return texts.some(t => t.toLowerCase().includes(target.toLowerCase()) && (!changed || !readBefore.includes(t)));
    }""", arg=[original, index != before, results, target], timeout=min(3000, remaining_ms()))
    rows = [row for row in page.evaluate(read, results) if pattern.search(row) and
            (index == before or row not in original)]
    if (not rows or page.url != url or controls.count() != 1 or
            not control.evaluate("e => e.form ? '' : e.type === 'date' ? e.value : e.selectedOptions[0]?.label.trim() || ''",
                                 timeout=remaining_ms()).casefold()
            == target.casefold()):
        refuse()
    return "<html><body><article>" + "".join(f"<p>{html.escape(r)}</p>" for r in dict.fromkeys(rows)) + \
        "</article></body></html>"


def paginate(page, target, remaining_ms):
    """Follow at most three same-list rel=next links. The only mutable URL field is a numeric page."""
    from urllib.parse import parse_qsl, urljoin, urlsplit

    def refuse():
        raise FetchError("decode_error", page.url.split("?")[0], "Could not verify requested results page")

    def current():
        marker = page.locator('[aria-current="page"]:visible')
        if marker.count() != 1:
            refuse()
        label = marker.first.inner_text(timeout=remaining_ms()).strip()
        if not re.fullmatch(r"[1-9][0-9]{0,2}", label):
            refuse()
        return int(label)

    def rows():
        return page.locator("table tbody tr:visible,main article:visible,[data-result]:visible").evaluate_all(
            "els => els.slice(0,200).map(e => e.innerText.trim().slice(0,4096)).filter(Boolean)")

    start = current()
    if not 0 <= target - start <= 3:
        refuse()
    values = rows()
    for number in range(start + 1, target + 1):
        link = page.locator('a[rel~="next"]:visible')
        if link.count() != 1:
            refuse()
        old = urlsplit(page.url)
        url = urljoin(page.url, link.first.get_attribute("href", timeout=remaining_ms()) or "")
        new = urlsplit(url)
        if (new[:3] != old[:3] or new.fragment or new.username or
                not re.fullmatch(rf"page={number}", new.query) or
                (old.query and parse_qsl(old.query, keep_blank_values=True) != [("page", str(number-1))])):
            refuse()
        response = page.goto(url, wait_until="load", timeout=remaining_ms())
        if not response or not response.ok or page.url != url or current() != number:
            refuse()
        updated = rows()
        if not updated or updated == values:
            refuse()
        values = updated
    if not values:
        refuse()
    return "<article>" + "".join(f"<p>{html.escape(row)}</p>" for row in values) + "</article>"


def disclose(page, remaining_ms):
    """Reveal linked documents in an anonymous context. No navigation, text entry or form submission."""
    seen = set()
    location = page.url
    labels = re.compile(r"\b(?:meetings?|agendas?|documents?|downloads?|attachments?|resources?|reports?|"
                        r"more results|show more|menu|publications?)\b", re.I)
    for _ in range(4):
        if page.url != location or remaining_ms() < 400 or page.locator(
                'dialog[open], [role=dialog]:visible, input[type=password]:visible').count():
            return
        state = page.locator('main, [role=main], body').first.evaluate("""root => [
            document.title, location.origin,
            Array.from(root.querySelectorAll('h1,h2,[role=tab][aria-selected=true],nav,summary'))
              .slice(0,24).map(x=>x.innerText.slice(0,100)), root.querySelectorAll('a[href]').length,
            root.querySelectorAll('[aria-busy=true]').length
        ]""")
        if state[-1]:
            page.locator('[aria-busy=true]:visible').first.wait_for(state="hidden", timeout=min(1200, remaining_ms()))
            continue
        controls = page.get_by_role("button", name=labels).or_(page.get_by_role("tab", name=labels))
        changed = False
        for i in range(min(12, controls.count())):
            control = controls.nth(i)
            # Re-resolve by accessible name and associated panel. Refuse submit buttons and duplicate names.
            panel = control.evaluate("""el => {
              if (el.form || el.closest('form,a') || el.disabled || el.hasAttribute('formaction')) return null;
              const id = el.getAttribute('aria-controls');
              if (!id || !el.getRootNode().getElementById(id)) return null;
              if (!(el.getAttribute('aria-expanded')==='false' ||
                     (el.role==='tab' && el.getAttribute('aria-selected')==='false'))) return null;
              return [id,el.getAttribute('aria-label') || el.innerText, el.role==='tab'?'tab':'button'];
            }""", timeout=min(500, remaining_ms()))
            if not panel or not panel[1] or panel[0] in seen:
                continue
            seen.add(panel[0])
            current = page.get_by_role(panel[2], name=panel[1].strip(), exact=True)
            if current.count() != 1 or current.get_attribute("aria-controls") != panel[0]:
                continue
            current.click(timeout=min(800, remaining_ms()))
            if page.url != location or current.count() != 1:
                return
            verified = current.evaluate("""el => {
              const p = el.getRootNode().getElementById(el.getAttribute('aria-controls'));
              return !!(p && p.getClientRects().length && !p.hidden &&
                (el.getAttribute('aria-expanded')==='true'||el.getAttribute('aria-selected')==='true'));
            }""", timeout=min(500, remaining_ms()))
            if verified:
                changed = True
                break
        if not changed or page.locator("a[href]:visible").count() > state[3]:
            return
