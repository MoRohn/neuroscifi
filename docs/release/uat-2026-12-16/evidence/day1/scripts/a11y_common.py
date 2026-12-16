"""Shared helpers for the a11y_* drivers (UAT lane day1, accessibility sub-lane). Read only against the product."""
import json, re, time
from pathlib import Path

D = Path("/tmp/claude-1000/uat/day1")
URL = (D / "h/ind.console.url").read_text().strip()
BASE = URL.split("/#")[0]
POCKET = "https://127.0.0.1:28443/"
SETUP = "http://127.0.0.1:28080/"
AXE = Path("~/neuroscifi/.claude/worktrees/uat/node_modules/axe-core/axe.min.js").expanduser().read_text()
EV = Path("~/neuroscifi/.claude/worktrees/uat/docs/release/uat-2026-12-16/evidence/day1").expanduser()
SCR = D / "a11y"
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"]
FIELD = re.compile("Question")


def axe(pg):
    """axe-core on the whole document (wcag2a/aa, 21a/aa, 22aa, best-practice); violations and incomplete, compact."""
    if not pg.evaluate("() => !!window.axe"):
        pg.evaluate(AXE)
    r = pg.evaluate("""async (tags) => { const r = await axe.run(document, {runOnly: {type: 'tag', values: tags},
        resultTypes: ['violations', 'incomplete']});
      const f = (v) => ({id: v.id, impact: v.impact, n: v.nodes.length, help: v.help,
        nodes: v.nodes.slice(0, 4).map(n => ({t: n.target.join(' '), s: (n.failureSummary || '').slice(0, 220),
          html: n.html.slice(0, 140)}))});
      return {violations: r.violations.map(f), incomplete: r.incomplete.filter(v => ['serious','critical'].includes(v.impact)).map(v => ({id: v.id, impact: v.impact, n: v.nodes.length}))}; }""", TAGS)
    r["serious_critical"] = [(v["id"], v["impact"], v["n"]) for v in r["violations"] if v["impact"] in ("serious", "critical")]
    r["other"] = [(v["id"], v["impact"], v["n"]) for v in r["violations"] if v["impact"] not in ("serious", "critical")]
    return r


def reflow(pg):
    """WCAG 1.4.10: horizontal scrolling of the document, and the elements sticking out on the right."""
    return pg.evaluate("""() => { const vw = document.documentElement.clientWidth;
      const out = [...document.querySelectorAll('body *')].filter(e => { const r = e.getBoundingClientRect();
        const cs = getComputedStyle(e); return r.width && r.height && cs.visibility !== 'hidden' && r.right > vw + 1; })
        .slice(0, 6).map(e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + String(e.className).split(' ')[0]) + ' right=' + Math.round(e.getBoundingClientRect().right));
      return {vw, scrollW: document.documentElement.scrollWidth, hscroll: document.documentElement.scrollWidth > vw + 1,
        bodyScrollW: document.body.scrollWidth, scrollH: document.documentElement.scrollHeight,
        vh: document.documentElement.clientHeight, out}; }""")


def theme_probe(pg):
    return pg.evaluate("() => ({bg: getComputedStyle(document.body).backgroundColor, theme: document.documentElement.dataset.theme || null,"
                       " scheme: matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'})")


def targets(pg):
    """WCAG 2.5.8: every visible interactive element and its box in css px; small = under 24 in a dimension."""
    return pg.evaluate("""() => { const sel = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[tabindex]:not([tabindex="-1"])';
      return [...document.querySelectorAll(sel)].map(e => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
        const vis = r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none';
        const inText = cs.display === 'inline' && e.closest('p,li,dd');
        return {el: e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ')[0] : ''),
          name: (e.getAttribute('aria-label') || e.innerText || e.value || e.placeholder || '').trim().replace(/\\s+/g, ' ').slice(0, 40),
          w: Math.round(r.width * 10) / 10, h: Math.round(r.height * 10) / 10, x: Math.round(r.x), y: Math.round(r.y), vis, inline_text: !!inText,
          small: vis && (r.width < 24 || r.height < 24)}; }).filter(t => t.vis); }""")


def focus_info(pg):
    return pg.evaluate("""() => { const e = document.activeElement; if (!e || e === document.body) return {el: 'body'};
      const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
      const name = (e.getAttribute('aria-label') || e.labels?.[0]?.innerText || e.innerText || e.placeholder || '').trim().replace(/\\s+/g, ' ').slice(0, 50);
      return {el: e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (typeof e.className === 'string' && e.className ? '.' + e.className.split(' ')[0] : ''),
        role: e.getAttribute('role'), name, x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
        inView: r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth,
        outline: cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0 ? cs.outlineStyle + ' ' + cs.outlineWidth + ' ' + cs.outlineColor : 'none',
        shadow: cs.boxShadow === 'none' ? 'none' : cs.boxShadow.slice(0, 80), focusVisible: e.matches(':focus-visible'),
        inDialog: !!e.closest('dialog[open],[role=dialog]')}; }""")


def live_regions(pg):
    return pg.evaluate("""() => [...document.querySelectorAll('[aria-live],[role=status],[role=alert],[role=log]')].map(e => ({
      id: e.id || e.className || e.tagName, live: e.getAttribute('aria-live') || e.getAttribute('role'),
      text: e.textContent.trim().replace(/\\s+/g, ' ').slice(0, 200)})).filter(x => x.text)""")


def save(name, obj):
    p = EV / "raw" / f"a11y_{name}.json"
    p.write_text(json.dumps(obj, indent=1, ensure_ascii=False))
    return p


def wait_field(pg, timeout=20000):
    pg.get_by_role("textbox", name=FIELD).wait_for(timeout=timeout)
