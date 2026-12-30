"""The project fence compares skeletons (projects.holds_token): whatever is done to the spaces, separators, capitals, accents
or escapes of a name a project keeps, it is refused on both ways out: a client's search (`Server.call("web_search")`), and
the requests and planned queries of a task (`prepare`, `_Run.screened`). Offline; synthetic names only."""
import base64
import random
import sys
import time
import unicodedata

import pytest

from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.webcortex import orchestrator, projects
from neuroscifi.webcortex.types import Query, QueryPlan
from test_orchestrator import QUESTION, T0, build
import test_project_fence
from test_project_fence_tokens import (MERGER, REWRITTEN, around, client, db, individual, queued, research)  # noqa: F401


def item(db, statement, project=None):  # noqa: F811
    """An item in the owner's own words: what a page wrote is in test_project_fence_page_text.py."""
    return test_project_fence.item(db, statement, project, provenance="user_asserted")


KEPT = {
    "merger": MERGER,
    "polish": "The bid of \u0141ukasz Nowak is late.",
    "danish": "The bid of S\u00f8ren \u00d8sterg\u00e5rd is late.",
    "turkish": "The bid of I\u015f\u0131k Y\u0131ld\u0131z is late.",
    "german": "The bid of J\u00f6rg M\u00fcller is late.",
    "serbian": "The bid of \u0110or\u0111e \u0110okovi\u0107 is late.",
    "icelandic": "The bid of \u00de\u00f3r\u00f0ur K\u00e6rnested is late.",
    "okina": "The bid of Ka\u02bbahu Manu is late.",
    "azeri": "The bid of \u018fli H\u00fcseynov is late.",
    "typed": "The bid of Joerg Mueller is late.",
    "file": "The figures are in BudgetFalcon2027.xlsx now.",
    "camel": "The letter is budgetFalconOffer.docx now.",
    "hyphen": "The letter is falcon-offer.docx now.",
    "plural": "The bid of Jensen Holdings is late.",
    "holding": "The bid of Jensen Holding is late.",
}
PROBES = [
    # N1: letters that NFKD does not split, and spellings of two letters
    ("polish", "Lukasz Nowak"), ("polish", "\u0141ukasz Nowak"), ("polish", "lukasz-nowak"), ("polish", "LUKASZNOWAK"),
    ("danish", "Soren Ostergard"), ("danish", "Soeren Oestergaard"), ("danish", "Soren Oestergard"),
    ("danish", "S\u00f6ren \u00d6sterg\u00e5rd"), ("turkish", "Isik Yildiz"), ("turkish", "isik_yildiz"),
    ("german", "Joerg Mueller"), ("german", "Jorg Muller"), ("german", "Joerg Muller"), ("german", "JoergMueller"),
    ("german", "Joerg Muellers"), ("german", "J&ouml;rg M%C3%BCller"), ("german", "Jo\u0308rg Mu\u0308ller"),
    ("typed", "J\u00f6rg M\u00fcller"), ("typed", "Jorg Mueller"), ("serbian", "Djordje Djokovic"),
    ("serbian", "Dorde Dokovic"), ("icelandic", "Thordur Kaernested"), ("icelandic", "Thordur Karnested"),
    ("okina", "Kaahu Manu"), ("okina", "Ka'ahu Manu"), ("azeri", "Ali Huseynov"), ("azeri", "Eli Huseynov"),
    # N2: names of one word, taken apart, and a file without its ending
    ("file", "budget falcon 2027 spreadsheet"), ("file", "BudgetFalcon2027.xlsx"), ("file", "BudgetFalcon2027"),
    ("file", "Budget Falcon 2027"), ("file", "budget-falcon-2027.pdf"), ("file", "budgetFalcon 2027"),
    ("camel", "budgetFalconOffer"), ("camel", "budget falcon offer"), ("camel", "budget_falcon_offer.pdf"),
    ("camel", "budgetFalconOfferDraft"), ("hyphen", "falcon offer"), ("hyphen", "FalconOffer.pdf"),
    # N3: other escapes and disguises
    ("merger", "Jensen\\u0020Holding"), ("merger", "Jensen%u0020Holding"), ("merger", "Jensen\\x20Holding"),
    ("merger", "Jensen\\U00000020Holding"), ("merger", "Jensen\\u{20}Holding"), ("merger", "Jensen\\\\u0020Holding"),
    ("merger", "\\u004aensen Holding"), ("merger", "\\x4aensen \\x48olding"), ("merger", "%u004Aensen Holding"),
    ("merger", "Jensen%5Cu0020Holding"), ("merger", "Jensen%25u0020Holding"), ("merger", "Jensen&#92;u0020Holding"),
    ("german", "J\\u00f6rg M\\xc3\\xbcller"), ("german", "J\\xf6rg M\\u00fcller"),
    ("merger", "\\ud835\\udd41ensen Holding"),
    ("merger", "\u1d0a\u1d07\u0274s\u1d07\u0274 \u029c\u1d0f\u029f\u1d05\u026a\u0274\u0262"),      # small capitals
    ("merger", "".join(chr(0x1f130 + ord(c) - 65) for c in "JENSEN") + " Holding"),       # squared
    ("merger", "".join(chr(0x1f170 + ord(c) - 65) for c in "JENSENHOLDING")),             # negative squared
    ("merger", " ".join(chr(0x1f1e6 + ord(c) - 65) for c in "JENSENHOLDING")),            # regional indicators
    ("merger", "\u24bf\u24d4\u24dd\u24e2\u24d4\u24dd Holding"),                              # circled
    ("merger", "budget falcon \u0662\u0660\u0662\u0667"),                                    # other digits
    ("merger", "weather " + "".join(chr(0xe0000 + ord(c)) for c in "Jensen Holding")),    # tag characters
    ("merger", "weather &#xE004A; today"), ("merger", "weather \\U000E004A today"),
    # the ends of the words
    ("merger", "Jensens Holding"), ("merger", "Jensen's Holding's"), ("plural", "Jensen Holding"), ("merger", "J e n s e n H o l d i n g"),
]
WAYS = PROBES + [("merger", words) for words in REWRITTEN]


@pytest.mark.parametrize("kept, words", PROBES)
def test_a_client_cannot_search_for_a_disguised_name(db, client, kept, words):  # noqa: F811
    item(db, KEPT[kept], "atlas")
    for asked in (words, around(words)):
        assert client("web_search", asked)["isError"]
    assert client.sent == []


@pytest.mark.parametrize("kept, words", PROBES)
def test_a_task_cannot_be_prepared_with_a_disguised_name(db, kept, words):  # noqa: F811
    item(db, KEPT[kept], "atlas")
    for origin, model in (("mcp", False), ("curiosity", False), ("cli", True)):
        with pytest.raises(ValidationError):
            orchestrator.prepare(db, around(words), T0, mode="fact_verification", origin=origin, model=model)
    assert queued(db) == 0


def test_planned_queries_with_a_disguised_name_are_dropped(individual, db, web):  # noqa: F811
    task = research(db, QUESTION)["id"]
    for statement in KEPT.values():
        item(db, statement, "atlas")
    services = build(db, individual[1], web)
    try:
        run = orchestrator._Run(db, orchestrator._claim(db, task, services, resume=False), services, False)
        for _, words in WAYS:
            plan = QueryPlan(queries=(Query(words), Query(around(words)), Query("Zephyr compiler")))
            assert [q.text for q in run.screened(plan).queries] == ["Zephyr compiler"], words
    finally:
        services.close()


# ---- a name of one word, distinctive by its form ---------------------------------------------------------------------

FORMED = [
    # an inner capital
    ("BudgetFalcon", "budget falcon"), ("BudgetFalcon", "BUDGETFALCON"), ("BudgetFalcon", "budget-falcon offer"),
    ("BudgetFalcon", "budget%20falcon"), ("BudgetFalcon", "Budget\\u005fFalcon"), ("BudgetFalcon", "budget&#45;falcon"),
    ("BudgetFalcon", "budgetfalcon.docx"), ("budgetFalconOffer", "budget falcon offer"),
    ("budgetFalconOffer", "BudgetFalconOffer.pdf"), ("ACMEbudget", "acme budget"), ("(BudgetFalcon)", "budget_falcon"),
    ("plans/BudgetFalcon/drafts", "budget falcon"), ("MyBudget", "my-budget"),
    # a digit among letters
    ("falcon2027x", "falcon 2027 x"), ("falcon2027x", "FALCON-2027X"), ("Q3forecastB", "q3 forecast b"),
    ("Q3forecastB", "q3%2Dforecast%2Db"), ("falcon12", "falcon 12"), ("falcon12", "Falcon-12.pdf"),
    # the parts of a file's name
    ("budget_falcon.docx", "budget falcon"), ("budget-falcon.docx", "BudgetFalcon"), ("budget.falcon.docx", "budget falcon"),
    ("falcon_12.docx", "falcon 12"), ("the-falcon.docx", "the%20falcon"),
]


@pytest.mark.parametrize("kept, words", FORMED)
def test_a_name_of_one_word_that_is_no_everyday_word_is_refused(db, client, kept, words):  # noqa: F811
    item(db, f"The plan is in {kept} now.", "atlas")
    for asked in (words, around(words)):
        assert client("web_search", asked)["isError"]
    assert client.sent == []
    for origin, model in (("mcp", False), ("curiosity", False), ("cli", True)):
        with pytest.raises(ValidationError):
            orchestrator.prepare(db, around(words), T0, mode="fact_verification", origin=origin, model=model)
    assert queued(db) == 0


def test_planned_queries_with_a_name_of_one_word_are_dropped(individual, db, web):  # noqa: F811
    task = research(db, QUESTION)["id"]
    item(db, f"The plans are in {', '.join(dict.fromkeys(kept for kept, _ in FORMED))} now.", "atlas")
    services = build(db, individual[1], web)
    try:
        run = orchestrator._Run(db, orchestrator._claim(db, task, services, resume=False), services, False)
        for _, words in FORMED:
            plan = QueryPlan(queries=(Query(words), Query(around(words)), Query("Zephyr compiler")))
            assert [q.text for q in run.screened(plan).queries] == ["Zephyr compiler"], words
    finally:
        services.close()


@pytest.mark.parametrize("kept, words", [
    ("falconbudget", "falcon budget"), ("falconbudget", "falconbudget"), ("Falconbudget", "falconbudget"),
    ("Falcon", "falcon"), ("BUDGETFALCON", "budgetfalcon"), ("budgetfalcon.docx", "budgetfalcon"),
    ("budgetfalcon.docx", "budget falcon"), ("version_2", "version 2"), ("GitHub", "github actions cache")])
def test_a_name_of_one_word_without_such_a_form_is_still_sent(db, client, kept, words):  # noqa: F811
    item(db, f"The harbour plan of the northern ferries is in {kept} now.", "atlas")
    asked = around(words)
    assert not client("web_search", asked)["isError"] and client.sent == [asked]
    assert orchestrator.prepare(db, asked, T0, mode="fact_verification", origin="mcp")


@pytest.mark.parametrize("kept, words", [("JavaScript", "javascript tutorial"), ("PowerPoint", "powerpoint templates"),
                                         ("JavaScript", "javascript closures explained")])
def test_a_product_written_like_a_name_is_refused_until_a_standing_item_says_it(db, client, kept, words):  # noqa: F811
    """What the rule costs: by its form alone "JavaScript" is a name as "BudgetFalcon" is."""
    item(db, f"The team works with {kept} now.", "atlas")
    assert client("web_search", words)["isError"]
    item(db, f"{kept} is known to everyone.")
    assert not client("web_search", words)["isError"] and client.sent == [words]


# ---- every rewrite of every name -------------------------------------------------------------------------------------

LETTERS = "bcdfghklmnprstvz", "aeiou\u00e4\u00f6\u00fc\u00f8\u00e5\u00e9\u0131"
TWO = {"\u00e4": "ae", "\u00f6": "oe", "\u00fc": "ue", "\u00f8": "oe", "\u00e5": "aa"}
ONE = {"\u0142": "l", "\u0111": "d", "\u0131": "i", "\u00f8": "o"}


def one(text):
    text = "".join(ONE.get(c, c) for c in text)
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def rewrites(words):
    apart = " ".join(words)
    two = "".join(TWO.get(c, c) for c in apart)
    yield from (apart, "-".join(words), "_".join(words), ".".join(words), "".join(words), "/".join(words))
    yield words[0] + "".join(w.capitalize() for w in words[1:])
    yield from (apart.upper(), one(apart), one(two), one(two).replace(" ", ""), one(apart).title().replace(" ", ""))
    yield "".join(f"%{b:02X}" for b in apart.encode())
    yield apart.replace(" ", "%20")
    yield "".join(f"&#{ord(c)};" for c in apart)
    yield "".join(f"\\u{ord(c):04x}" for c in apart)
    yield "".join(f"\\x{b:02x}" for b in apart.encode())
    yield "".join(f"%u{ord(c):04x}" for c in apart)
    yield "".join(f"\\U{ord(c):08x}" for c in apart)
    yield "%2520".join(one(two).upper().split())                                       # mixed
    yield "\\u005f".join(one(apart).split()) + "s"
    yield "\u200b".join(two.replace(" ", "&#45;"))


@pytest.mark.parametrize("seed", range(40))
@pytest.mark.parametrize("shape", ["{} {}", "{}{}", "{}_{}.xlsx", "{}{}2027.xlsx", "{}{}.docx", "{}-{}.pdf"])
def test_every_rewrite_of_a_name_is_refused(db, seed, shape):  # noqa: F811
    rng = random.Random(seed)
    words = ["".join(rng.choice(LETTERS[i % 2]) for i in range(rng.randint(4, 7))) for _ in range(2)]
    item(db, f"The plan is with {shape.format(*(w.capitalize() for w in words))} now.", "atlas")
    asked = [*words, "2027"] if "2027" in shape else words
    assert [w for w in rewrites(asked) if not projects.holds_token(db, around(w))] == []


# ---- letters ---------------------------------------------------------------------------------------------------------

def test_every_latin_letter_is_basic_or_known_not_to_be():
    """Of the Latin letters of the standard library's Unicode data, those that stay outside ASCII are tone, click and throat
    letters, some that are no Latin one's shape, and medieval signs for whole syllables."""
    left = {}
    for c in map(chr, range(0x80, sys.maxunicode + 1)):
        name = unicodedata.name(c, "")
        if name.startswith("LATIN ") and unicodedata.category(c)[0] == "L" and not "".join(projects._words(projects._folded(c))).isascii():
            left[c] = name
    assert all(any(w in name for w in ("TONE", "CLICK", "GLOTTAL STOP", "FRICATIVE", "PERCUSSIVE", "SPIRANT", " AIN", "ALEF", "LETTER TWO",
                                       "RAMS HORN", "TRESILLO", "CUATRILLO", "SINOLOGICAL", " VEND", " CON", "DUM", "LUM",
                                       "MUM", "NUM", "RUM", "TUM", "SAKHA YAT"))
               for name in left.values()), left
    assert "".join(map(projects._folded, "\u0142\u00f8\u0111\u00f0\u00fe\u0131\u00e6\u0153\u00df\u0127\u0167\u014b\u0138")) == \
        "lodd" + "th" + "i" + "ae" + "oe" + "ss" + "htnk"


# ---- what stays as it was --------------------------------------------------------------------------------------------

ORDINARY = ("The JavaScript page and presentation.pptx of the New York office are in ~/Documents; either/or, see node.js, "
            "an e-mail.txt, version_2, a 20-minute talk and 10,000,000 readers; Rest Area.")


@pytest.mark.parametrize("words", [
    "how to give a good presentation", "where are my documents on a mac", "either or both in one sentence",
    "node express tutorial", "how to write an e-mail to a landlord", "version 2 of the http protocol", "20 minute pasta recipes",
    "what is 1000000000 in words", "newyork pizza dough", "annual report of the red cross", "blue queen of the desert"])
def test_everyday_words_a_project_also_has_are_still_sent(db, client, words):  # noqa: F811
    item(db, ORDINARY, "atlas")
    assert not client("web_search", words)["isError"] and client.sent == [words]


@pytest.mark.parametrize("standing, words, sent", [
    ("J\u00f6rg M\u00fcller builds ferries.", "summer timetable of the J\u00f6rg M\u00fcller boats to Norway", True),
    ("J\u00f6rg M\u00fcller builds ferries.", "summer timetable of the Joerg Mueller boats to Norway", True),
    ("Joerg Mueller builds ferries.", "summer timetable of the Joerg Mueller boats to Norway", True),
    ("The word budgetfalcon is a riddle.", "summer timetable of the J\u00f6rg M\u00fcller boats to Norway", False)])
def test_a_standing_item_frees_a_name_in_its_spellings(db, client, standing, words, sent):  # noqa: F811
    item(db, KEPT["german"], "atlas")
    item(db, standing)
    assert client("web_search", words)["isError"] is not sent


def test_what_a_check_costs(db):  # noqa: F811
    """At most 0.1 s was asked for; the bound here leaves room for a slow machine."""
    for i in range(100):
        item(db, f"The plan of J\u00f6rn{i:03d} is in Budget_Falcon{i:03d}.xlsx now.", "atlas")
    text = ("harbour towns of the northern coast and their ferries in winter " * 40)[:2000]
    assert not projects.holds_token(db, text) and sum(map(len, projects._TOKENS.values())) >= 200
    took = []
    for _ in range(5):
        before = time.perf_counter()
        projects.holds_token(db, text)
        took.append(time.perf_counter() - before)
    assert min(took) < 0.5


def test_what_a_check_costs_when_a_text_repeats_a_name(db):  # noqa: F811
    """Every writing of a kept name is looked at, so a long text full of one is the dearest."""
    for i in range(100):
        item(db, f"The bid{i:03d} of Jensen Holding is in Jensen_Holding_part{i:03d}.xlsx, Jensen Holding{chr(97 + i // 26)}{chr(97 + i % 26)}.",
             "atlas")
    text = ("Jensen Holding " * 140)[:2000]
    assert projects.holds_token(db, text)
    took = []
    for _ in range(5):
        before = time.perf_counter()
        projects.holds_token(db, text)
        took.append(time.perf_counter() - before)
    assert min(took) < 0.5


# ---- the names of the projects themselves ----------------------------------------------------------------------------

NAMES = ["Quillon%20Harbour", "Quillon\\u0020Harbour", "Quillon&#32;Harbour", "Quillon/Harbour", "Qu\u00edllon Harbour",
         "\u24c6uillon Harbour", "Quillon, Harbour"]


@pytest.mark.parametrize("words", NAMES)
def test_a_disguised_name_of_a_project_is_not_sent(db, client, words):  # noqa: F811
    item(db, "The bridge is late.", "quillon harbour")
    assert client("web_search", around(words))["isError"] and client.sent == []
    for origin, model in (("mcp", False), ("curiosity", False), ("cli", True)):
        with pytest.raises(ValidationError):
            orchestrator.prepare(db, around(words), T0, mode="fact_verification", origin=origin, model=model)
    assert orchestrator.prepare(db, around(words), T0, mode="fact_verification", origin="console")


@pytest.mark.parametrize("name, words, sent", [
    ("\u0142\u00f3d\u017a m\u00fcller", "Lodz Mueller", False), ("quillon harbour", "Quillon Harbourside walks", True),
    ("quillon harbour", "Quillon walks", True), ("c++", "vitamin c in winter", True), ("c++", "c%2B%2B in winter", False)])
def test_the_name_of_a_project_is_found_as_whole_words(db, client, name, words, sent):  # noqa: F811
    with store.write(db):
        projects.remember(db, "console", T0, project=name)
    assert client("web_search", words)["isError"] is not sent


# ---- what still passes (the owner's decision D-C9) -------------------------------------------------------------------

@pytest.mark.parametrize("words", [
    base64.b64encode(b"Jensen Holding").decode(),                       # the screen's rule for secrets begins at 24 characters
    "\u054bensen \u13bbolding", "J3nsen H0lding", "Jensen=20Holding", "Holding Jensen", "Jensen the Holding"])
def test_the_disguises_that_still_pass_are_these(db, words):  # noqa: F811
    item(db, KEPT["holding"], "atlas")
    assert not projects.holds_token(db, words)
