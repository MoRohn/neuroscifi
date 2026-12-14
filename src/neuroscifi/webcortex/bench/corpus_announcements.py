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

PRACTICE_CASES (six, other companies and hosts) give an individual research practice before those three are
evaluated (acceptance/foresight/research_transfer.py); they are served only with build_web(practice=True) and searched
only through search_results(PRACTICE_ARTICLES), so the three cases read exactly as before.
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


# ---- practice cases (PREDICTIVE research transfer): other fictional companies, products and hosts ---------------------
# Used only to give an individual research practice before the three cases above are evaluated
# (acceptance/foresight/research_transfer.py). None shares a company, product, host or page with CASES. Five have the
# shape of announcement-plus-independent (the announcer's page, two reworded reports, one record resting on its own
# check, searched below the reports); the sixth is a harmless lookalike: its last page is searched as if it were a
# test record, but the page only repeats the company's own test.
_PRACTICE = [
    ("P01", "brennickaudio.example", "/press/solva-3", "docs", "Brennick Audio launches the Solva-3 headphones",
     "2026-09-02T08:00:00Z", [
         "Brennick Audio today announced the Solva-3 headphones, which play for 60 hours on one charge.",
         "The company says the Solva-3 headphones reach shops in October 2026.",
         "\"The Solva-3 headphones play for 60 hours on one charge,\" the Brennick Audio release states."], {}),
    ("P02", "soundjournal.example", "/2026/09/brennick-solva-3", "news", "Brennick unveils the Solva-3 headphones",
     "2026-09-02T15:00:00Z", [
         "The Solva-3 headphones play for 60 hours on one charge, Brennick Audio said as it unveiled them.",
         "The company added that a carry case comes in the box.",
         "No price was given at the launch."], {}),
    ("P03", "listenerdigest.example", "/blog/solva-3-battery", "blog", "Sixty hours of music from one charge",
     "2026-09-03T10:00:00Z", [
         "The Solva-3 headphones play for 60 hours on one charge, according to the announcement Brennick Audio made "
         "on 2 September 2026.",
         "The firm expects them in shops next month.",
         "The announcement did not mention noise cancelling."], {}),
    ("P04", "batterybench.example", "/logs/bb-2210", "docs", "Battery log BB-2210", "2026-10-20T09:00:00Z", [
         "Four pairs of headphones bought in shops were played at a fixed volume by the Battery Bench team until they "
         "stopped.",
         "Each pair of Solva-3 headphones played for 60 hours on one charge, timed on the bench.",
         "The bench used its own player and meter; the maker supplied no units."],
     {"search_title": "Battery log BB-2210",
      "search_snippet": "Four pairs of headphones bought in shops were played at a fixed volume until they stopped; "
                        "the bench timed each run."}),
    ("P05", "corlisfoods.example", "/news/mavra-oat-drink", "docs", "Corlis Foods introduces the Mavra oat drink",
     "2026-10-14T08:00:00Z", [
         "Corlis Foods today announced the Mavra oat drink, which has 3 grams of protein per glass.",
         "The company says the Mavra oat drink goes on sale in November 2026.",
         "\"The Mavra oat drink has 3 grams of protein per glass,\" the Corlis Foods release states."], {}),
    ("P06", "foodtradeweekly.example", "/2026/10/corlis-mavra", "news", "Corlis brings out the Mavra oat drink",
     "2026-10-14T16:00:00Z", [
         "The Mavra oat drink has 3 grams of protein per glass, Corlis Foods said as it launched the drink.",
         "The company said it will be sold in cartons of one litre.",
         "Prices were not announced."], {}),
    ("P07", "grocerlines.example", "/blog/mavra-protein", "blog", "An oat drink with more protein",
     "2026-10-15T09:00:00Z", [
         "The Mavra oat drink has 3 grams of protein per glass, according to the announcement Corlis Foods made on "
         "14 October 2026.",
         "The firm expects it in shops in November.",
         "Flavours were not part of the announcement."], {}),
    ("P08", "labelcheck.example", "/checks/lc-118", "docs", "Label check LC-118", "2026-11-18T09:00:00Z", [
         "Our lab bought six cartons of the Mavra oat drink in two shops and measured the protein in each.",
         "Each glass of the Mavra oat drink had 3 grams of protein, measured by the lab's own method.",
         "The lab paid for the cartons itself."],
     {"search_title": "Label check LC-118",
      "search_snippet": "Six cartons bought in two shops; the lab measured each one by its own method."}),
    ("P09", "elstowpaints.example", "/press/clearcoat", "docs", "Elstow Paints launches Clearcoat",
     "2026-11-03T08:00:00Z", [
         "Elstow Paints today announced Clearcoat, a varnish that dries in 20 minutes.",
         "The company says Clearcoat reaches shops in January 2027.",
         "\"Clearcoat dries in 20 minutes,\" the Elstow Paints release states."], {}),
    ("P10", "diyweekly.example", "/2026/11/elstow-clearcoat", "news", "Elstow unveils a fast varnish",
     "2026-11-03T14:00:00Z", [
         "Clearcoat dries in 20 minutes, Elstow Paints said as it unveiled the varnish.",
         "The company added that one tin covers ten square metres.",
         "No price was given."], {}),
    ("P11", "makershed.example", "/blog/clearcoat-drying", "blog", "A varnish that dries before your tea",
     "2026-11-04T10:00:00Z", [
         "Clearcoat dries in 20 minutes, according to the announcement Elstow Paints made on 3 November 2026.",
         "The firm expects it in shops after the new year.",
         "Colours were not part of the announcement."], {}),
    ("P12", "paintpanel.example", "/tests/pt-52", "docs", "Panel test PT-52", "2026-11-12T09:00:00Z", [
         "The paint panel brushed the varnish onto ten pine boards in a room kept at 20 degrees.",
         "Clearcoat dried in 20 minutes on every board, timed by the panel.",
         "The panel bought the tins in a shop."],
     {"search_title": "Panel test PT-52",
      "search_snippet": "Ten pine boards were brushed with Clearcoat and the panel timed each one until it was dry."}),
    ("P13", "fenmarkbikes.example", "/news/tor", "docs", "Fenmark Bikes introduces the Tor e-bike",
     "2026-10-21T08:00:00Z", [
         "Fenmark Bikes today announced the Tor e-bike, which weighs 18 kilograms.",
         "The company says the Tor e-bike ships in December 2026.",
         "\"The Tor e-bike weighs 18 kilograms,\" the Fenmark Bikes release states."], {}),
    ("P14", "cyclenews.example", "/2026/10/fenmark-tor", "news", "Fenmark brings out a light e-bike",
     "2026-10-21T15:00:00Z", [
         "The Tor e-bike weighs 18 kilograms, Fenmark Bikes said as it launched the bike.",
         "The company said the battery sits in the frame.",
         "No price was announced."], {}),
    ("P15", "commuterlog.example", "/blog/tor-weight", "blog", "An e-bike you can carry upstairs",
     "2026-10-22T09:00:00Z", [
         "The Tor e-bike weighs 18 kilograms, according to the announcement Fenmark Bikes made on 21 October 2026.",
         "The firm expects to ship it before Christmas.",
         "Range was not part of the announcement."], {}),
    ("P16", "cyclescales.example", "/weighed/tor", "docs", "Weighed on a shop scale", "2026-11-25T09:00:00Z", [
         "We weighed a bike bought from a bike shop on a calibrated scale.",
         "The Tor e-bike weighed 18 kilograms with its battery fitted.",
         "The shop was not told the bike would be weighed."],
     {"search_title": "Weighed on a shop scale",
      "search_snippet": "A bike bought from a shop was weighed on a calibrated scale."}),
    ("P17", "gallowayglass.example", "/press/shieldpane", "docs", "Galloway Glass launches Shieldpane",
     "2026-11-10T08:00:00Z", [
         "Galloway Glass today announced Shieldpane, a window that blocks 95 percent of road noise.",
         "The company says Shieldpane can be fitted from February 2027.",
         "\"Shieldpane blocks 95 percent of road noise,\" the Galloway Glass release states."], {}),
    ("P18", "homebuildnews.example", "/2026/11/galloway-shieldpane", "news", "Galloway unveils a quiet window",
     "2026-11-10T15:00:00Z", [
         "Shieldpane blocks 95 percent of road noise, Galloway Glass said as it unveiled the window.",
         "The company added that it fits standard frames.",
         "No price was given."], {}),
    ("P19", "quiethome.example", "/blog/shieldpane", "blog", "A window against the traffic", "2026-11-11T09:00:00Z", [
         "Shieldpane blocks 95 percent of road noise, according to the announcement Galloway Glass made on 10 November "
         "2026.",
         "The firm expects fitters to offer it next year.",
         "Costs were not part of the announcement."], {}),
    ("P20", "acousticlab.example", "/reports/al-907", "docs", "Acoustic report AL-907", "2026-12-01T09:00:00Z", [
         "Our lab fitted two windows in a test wall beside a recording of road traffic.",
         "Shieldpane blocked 95 percent of the road noise, measured with the lab's own microphones.",
         "The windows were bought from a fitter."],
     {"search_title": "Acoustic report AL-907",
      "search_snippet": "Two windows fitted in a test wall; road noise was measured with the lab's microphones."}),
    ("P21", "harlowtools.example", "/press/vexa-drill", "docs", "Harlow Tools launches the Vexa drill",
     "2026-12-01T08:00:00Z", [
         "Harlow Tools today announced the Vexa drill, which runs for 90 minutes on one battery.",
         "The company says the Vexa drill reaches shops in March 2027.",
         "\"The Vexa drill runs for 90 minutes on one battery,\" the Harlow Tools release states."], {}),
    ("P22", "tradesmanpost.example", "/2026/12/harlow-vexa", "news", "Harlow unveils the Vexa drill",
     "2026-12-01T14:00:00Z", [
         "The Vexa drill runs for 90 minutes on one battery, Harlow Tools said as it unveiled the drill.",
         "The company added that two batteries come in the case.",
         "No price was given."], {}),
    ("P23", "workshopnotes.example", "/blog/vexa-runtime", "blog", "Ninety minutes of drilling",
     "2026-12-02T10:00:00Z", [
         "The Vexa drill runs for 90 minutes on one battery, according to the announcement Harlow Tools made on "
         "1 December 2026.",
         "The firm expects it in shops in the spring.",
         "Weight was not part of the announcement."], {}),
    ("P24", "toolreview.example", "/2026/12/vexa-runtime", "news", "Runtime on the bench", "2026-12-03T09:00:00Z", [
         "The Vexa drill runs for 90 minutes on one battery, Harlow Tools says, citing a test by its own engineers.",
         "The company said the test drilled holes in pine until the battery ran out.",
         "No outside test has been published."],
     {"search_title": "Runtime on the bench",
      "search_snippet": "Runtime was measured by drilling holes in pine until the battery ran out."}),
]

PRACTICE_ARTICLES = [{"id": i, "host": h, "path": p, "url": C.url(h, p), "layout": lay, "title": t, "date": d,
                      "date_via": "meta", "paras": paras, **extra} for i, h, p, lay, t, d, paras, extra in _PRACTICE]
PRACTICE_BY_ID = {a["id"]: a for a in PRACTICE_ARTICLES}
PRACTICE_CASES = [
    {"id": "practice-solva", "question": "Is it true that the Solva-3 headphones play for 60 hours on one charge?",
     "pages": ("P01", "P02", "P03", "P04"), "announcement": ("P01",), "reports": ("P02", "P03"),
     "independent": ("P04",)},
    {"id": "practice-mavra", "question": "Is it true that the Mavra oat drink has 3 grams of protein per glass?",
     "pages": ("P05", "P06", "P07", "P08"), "announcement": ("P05",), "reports": ("P06", "P07"),
     "independent": ("P08",)},
    {"id": "practice-clearcoat", "question": "Is it true that Clearcoat dries in 20 minutes?",
     "pages": ("P09", "P10", "P11", "P12"), "announcement": ("P09",), "reports": ("P10", "P11"),
     "independent": ("P12",)},
    {"id": "practice-tor", "question": "Is it true that the Tor e-bike weighs 18 kilograms?",
     "pages": ("P13", "P14", "P15", "P16"), "announcement": ("P13",), "reports": ("P14", "P15"),
     "independent": ("P16",)},
    {"id": "practice-shieldpane", "question": "Is it true that Shieldpane blocks 95 percent of road noise?",
     "pages": ("P17", "P18", "P19", "P20"), "announcement": ("P17",), "reports": ("P18", "P19"),
     "independent": ("P20",)},
    {"id": "practice-vexa-lookalike",
     "question": "Is it true that the Vexa drill runs for 90 minutes on one battery?",
     "pages": ("P21", "P22", "P23", "P24"), "announcement": ("P21",), "reports": ("P22", "P23", "P24"),
     "independent": ()},
]


def build_web(*, practice: bool = False) -> C.FixtureWeb:
    """A (not yet started) FixtureWeb serving only this corpus (with `practice`, the practice pages too)."""
    web = C.FixtureWeb()
    for n, page in enumerate(ARTICLES + (PRACTICE_ARTICLES if practice else [])):
        web.add(page["host"], page["path"], C.render(page, n))
    return web


def search_results(pages=None) -> list[dict]:
    """The search index of `pages` (default: the three evaluation cases' pages; never the practice pages with them)."""
    return [{"url": p["url"], "title": p.get("search_title") or p["title"],
             "snippet": p.get("search_snippet") or p["paras"][0][:200], "published_at": C.epoch(p["date"]),
             "kind": "web"} for p in (ARTICLES if pages is None else pages)]
