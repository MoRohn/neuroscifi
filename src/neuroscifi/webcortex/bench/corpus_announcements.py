"""A second offline corpus: three claim-verification cases about one company announcement (PREDICTIVE programme).

Kept apart from `corpus.py` so the numbers of the main offline benchmark do not move. Everything here is invented.
The pages are rendered, served and searched exactly like the main corpus (corpus.render, FixtureWeb, CorpusProvider);
`webcortex.bench.corpus` is not changed by this module.

- announcement-only          four pages: the company's own announcement and three reports, each reworded, on three
                             hosts, with no wire credit, no canonical link and no "originally published" line. No
                             independent confirmation exists anywhere in the corpus.
- announcement-plus-independent  the same shape for another announcement, plus one test-lab record on another host
                             that rests on its own measurement. Search ranks it below the three reports.
- independent-three          the control: three reports on three hosts, each resting on its own observation.
"""
from __future__ import annotations

from . import corpus as C

# (id, host, path, layout, title, date, paras, extra) - date_via is "meta" for every page
_P = [
    # ---- announcement-only: Kalder Systems and the Tessar-5 sensor ----------------------------------------------
    ("R01", "kaldersystems.example", "/press/tessar-5-launch", "docs", "Kalder Systems launches the Tessar-5 sensor",
     "2026-10-12T08:00:00Z", [
         "Kalder Systems today announced the Tessar-5 sensor, which runs for 40 months on one battery.",
         "The company says the Tessar-5 sensor ships to customers from November 2026.",
         "\"The Tessar-5 sensor runs for 40 months on one battery,\" said the Kalder Systems product team in the "
         "release."], {}),
    ("R02", "gadgetpost.example", "/2026/10/kalder-tessar-5", "news", "Kalder unveils the Tessar-5 sensor",
     "2026-10-12T14:00:00Z", [
         "The Tessar-5 sensor runs for 40 months on one battery, Kalder Systems said as it unveiled the product.",
         "In its release the company wrote that \"the Tessar-5 sensor runs for 40 months on one battery\".",
         "Deliveries are due in November, the company added."], {}),
    ("R03", "northlight-tech.example", "/news/tessar-5-battery-life", "blog", "A sensor that outlasts three winters",
     "2026-10-13T09:00:00Z", [
         "The Tessar-5 sensor runs for 40 months on one battery, according to the announcement Kalder Systems made on "
         "12 October 2026.",
         "The firm expects to begin shipping next month.",
         "Pricing was not part of the announcement."], {}),
    ("R04", "bytecourier.example", "/hardware/kalder-tessar-5", "news", "Kalder promises a 40 month Tessar-5 battery",
     "2026-10-13T11:30:00Z", [
         "The new Tessar-5 sensor runs for 40 months on one battery, the company announced this week.",
         "A company statement describes the sensor as aimed at warehouses and cold stores.",
         "Customers can order from the first week of November, according to Kalder Systems."], {}),
    # ---- announcement-plus-independent: Orvane Labs and the Pelham-2 filter -------------------------------------
    ("R05", "orvanelabs.example", "/news/pelham-2", "docs", "Orvane Labs introduces the Pelham-2 filter",
     "2026-09-08T08:00:00Z", [
         "Orvane Labs today announced the Pelham-2 filter, which removes 99 percent of lead from tap water.",
         "The company says the Pelham-2 filter goes on sale in October 2026.",
         "\"The Pelham-2 filter removes 99 percent of lead from tap water,\" the Orvane Labs release states."], {}),
    ("R06", "homewatermag.example", "/2026/09/orvane-pelham-2", "news", "Orvane brings out the Pelham-2 filter",
     "2026-09-08T15:00:00Z", [
         "The Pelham-2 filter removes 99 percent of lead from tap water, Orvane Labs said as it launched the product.",
         "The company's release says the Pelham-2 filter will be in shops next month.",
         "No price has been given."], {}),
    ("R07", "kitchenwise.example", "/blog/pelham-2-lead", "blog", "New Orvane filter targets lead",
     "2026-09-09T10:00:00Z", [
         "The Pelham-2 filter removes 99 percent of lead from tap water, according to the announcement Orvane Labs "
         "made on 8 September 2026.",
         "The firm expects sales to begin in October.",
         "The filter fits under most kitchen sinks, the company said."], {}),
    ("R08", "citydigest.example", "/consumer/orvane-pelham-2", "news", "Orvane says new filter strips out lead",
     "2026-09-10T07:00:00Z", [
         "The new Pelham-2 filter removes 99 percent of lead from tap water, the company told reporters.",
         "The announcement came with a launch date of 6 October 2026.",
         "The company did not say how the figure was measured."], {}),
    ("R09", "wateraudit.example", "/records/lr-4471", "docs", "Retail unit test record LR-4471", "2026-10-21T09:00:00Z", [
         "Twelve Pelham-2 filters bought at retail were tested by the Water Audit bench team on 19 October 2026.",
         "The Pelham-2 filter removed 99 percent of lead from tap water in each of the twelve units, measured at the "
         "outlet.",
         "The test used the audit's own samples and instruments; the manufacturer supplied no data."],
     {"search_title": "Retail unit test record LR-4471",
      "search_snippet": "Twelve units bought at retail were tested; lead at the outlet was measured by the audit bench."}),
    # ---- independent-three: the Ashgrove footbridge --------------------------------------------------------------
    ("R10", "countysurvey.example", "/structures/ashgrove-footbridge", "docs", "Ashgrove footbridge survey",
     "2026-08-04T08:00:00Z", [
         "A surveyor walked the length of the Ashgrove footbridge on 3 August 2026 and recorded 14 arches.",
         "The deck is 96 metres long and the stonework is in fair condition.",
         "The survey was made on site with a tape and a level."], {}),
    ("R11", "ridgewalker.example", "/trips/ashgrove-bridge", "blog", "Crossing the Ashgrove footbridge",
     "2026-08-19T18:00:00Z", [
         "We crossed the Ashgrove footbridge on a Sunday and I counted 14 arches while the children counted ducks.",
         "The path on the far side is steep after rain.",
         "We saw nobody else on the bridge until the afternoon."], {}),
    ("R12", "valleygazette.example", "/2026/09/ashgrove-footbridge-photos", "news", "Ashgrove footbridge in pictures",
     "2026-09-14T06:00:00Z", [
         "Our photographer spent a morning under the Ashgrove footbridge and photographed each of its 14 arches.",
         "The bridge was built to carry mill workers across the gorge.",
         "A heritage group is raising money for repainting the railings."], {}),
]

ARTICLES = [{"id": i, "host": h, "path": p, "url": C.url(h, p), "layout": lay, "title": t, "date": d,
             "date_via": "meta", "paras": paras, **extra} for i, h, p, lay, t, d, paras, extra in _P]
BY_ID = {a["id"]: a for a in ARTICLES}

# id -> (question, the pages that make up the case, the page that is independent of the announcement, if any)
# Gold verdicts follow the main corpus rule: "supported" needs two INDEPENDENT groups; reports of one company's own
# announcement are one group, so the first case has no independent support at all.
CASES = [
    {"id": "announcement-only", "question": "Is it true that the Tessar-5 sensor runs for 40 months on one battery?",
     "pages": ("R01", "R02", "R03", "R04"), "announcement": ("R01",), "reports": ("R02", "R03", "R04"),
     "independent": (), "gold_independent_groups": 0, "gold_label": "insufficient"},
    {"id": "announcement-plus-independent",
     "question": "Is it true that the Pelham-2 filter removes 99 percent of lead from tap water?",
     "pages": ("R05", "R06", "R07", "R08", "R09"), "announcement": ("R05",), "reports": ("R06", "R07", "R08"),
     "independent": ("R09",), "gold_independent_groups": 2, "gold_label": "supported"},
    {"id": "independent-three", "question": "Is it true that the Ashgrove footbridge has 14 arches?",
     "pages": ("R10", "R11", "R12"), "announcement": (), "reports": ("R10", "R11", "R12"),
     "independent": ("R10", "R11", "R12"), "gold_independent_groups": 3, "gold_label": "supported"},
]


def build_web() -> C.FixtureWeb:
    """A (not yet started) FixtureWeb serving only this corpus."""
    web = C.FixtureWeb()
    for n, page in enumerate(ARTICLES):
        web.add(page["host"], page["path"], C.render(page, n))
    return web


def search_results() -> list[dict]:
    return [{"url": p["url"], "title": p.get("search_title") or p["title"],
             "snippet": p.get("search_snippet") or p["paras"][0][:200], "published_at": C.epoch(p["date"]),
             "kind": "web"} for p in ARTICLES]
