"""Prepare a local review against visible public field labels. No values are ever entered on a site."""
import re

from . import extract, safety

START = re.compile(r"^(?:please |can you |help me )?(?:fill (?:in |out )?|draft |prepare )"
                   r"(?:the |this |a )?(?:[\w-]+ ){0,3}form\b", re.I)
PAIR = re.compile(r"(?:\bwith |[,;] )([\w -]{1,48}?)\s*=\s*([^,;\n]{1,120}?)(?=[,;]| and stop|\.$|$)", re.I)
SENSITIVE = re.compile(r"\b(?:password|pin|passcode|otp|credit|payment|secret|signature|submit|agree|consent)\b", re.I)


def requested(words):
    return bool(START.search(words))


def prepare(body, url, question):
    from lxml import html, etree
    extract._refuse_hostile_markup(body.decode("utf8", "replace"), url)
    try:
        page = html.fromstring(body, parser=html.HTMLParser(no_network=True, encoding="utf-8"))
    except (ValueError, etree.ParserError):
        return None
    fields = {}
    for control in page.xpath("//form//input | //form//textarea | //form//select")[:150]:
        if (control.get("type", "text").casefold() not in ("text", "search", "number") or
                any(k in control.attrib for k in ("disabled", "readonly", "form")) or
                any(extract._is_hidden(a, a.tag) for a in [control, *control.iterancestors()])):
            continue
        name = control.get("aria-label")
        if not name:
            labels = (page.xpath("//label[@for=$key]", key=control.get("id")) if control.get("id")
                      else control.xpath("ancestor::label"))
            if len(labels) == 1:
                name = " ".join(labels[0].text_content().split())
        if name and not SENSITIVE.search(name) and not safety.scan_injection(name):
            fields.setdefault(name.strip(" :").casefold(), []).append(control)
    result, forms = {}, set()
    for label, value in PAIR.findall(question):
        key = label.strip().casefold()
        matches = fields.get(key, [])
        if key in result or len(matches) != 1 or SENSITIVE.search(value):
            return None
        field = matches[0]
        forms.add(field.xpath("ancestor::form")[0])
        if field.tag == "select" and len([o for o in field.xpath(".//option[not(@disabled)]")
                                           if o.text_content().strip() == value]) != 1:
            return None
        if field.get("type") == "number" and not re.fullmatch(r"-?\d+(?:\.\d+)?", value):
            return None
        result[key] = value
    if len(forms) != 1 or len(result) != question.count("="):
        return None
    return " · ".join(f"{key} = {value}" for key, value in result.items())
