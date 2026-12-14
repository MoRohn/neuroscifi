"""The planted update set of journey A and its answer key (brief section 7: "Plant 18 dated updates in a controlled
source set with a known answer key").

`plan(seed, year)` is a pure function of its arguments: the domain, the project names, the owner's wordings, the pages
of the first research and of the other project's earlier research, and the dated updates with their formats. The
answer key is the role each update was generated with; it is held here, by the checker, and never written into the
individual: the product sees only the pages a fixture host serves.

Roles (the brief and spec 5.11, K7):
  correction     changes the premise the owner accepted (one; the first copy of the correction)
  repeat         a syndicated copy of the correction, published after it (1 to 3)
  confirmation   restates a separate fact the research held (one)
  near_match     the same kind of fact for the other project, whose name is similar (one; a new value for that project)
  stale          a newer document about an older period of the premise (one)
  irrelevant     the rest
Exactly two updates concern the active project and are distinct: the correction and the confirmation.

The count N is 18 on the brief's own seed (`BRIEF_SEED`), else drawn from 12 to 24. Formats are drawn per update from
an HTML article, a feed entry (an Atom document), plain text and a dated table; domains and owner wordings are drawn
per seed. Nothing here reads the product.
"""
from __future__ import annotations

import random

BRIEF_SEED = 20260519           # scenarios.DEFAULT_SEED: the seed `nsf acceptance` runs by default
EVIDENCE_SEEDS = (BRIEF_SEED, 1, 2, 3, 4)
FORMATS = ("html", "feed", "text", "table")
ROLES = ("correction", "repeat", "confirmation", "near_match", "stale", "irrelevant")
# The class spec 5.11 names for each role, judged for the active project's task (first match wins there).
CLASS_OF = {"correction": "changes", "repeat": "repeat", "confirmation": "confirms", "near_match": "other_project",
            "stale": "older_period", "irrelevant": "irrelevant"}
CLASSES = ("other_project", "older_period", "repeat", "changes", "confirms", "new", "irrelevant")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")

# Each domain: the subject noun of the premise, the premise and separate-fact sentences (P: the project's name), the
# values each takes, the stale sentence's past form, the owner's question wordings and the monitor's topic.
DOMAINS = (
    {"name": "deadline", "names": ("Atlas", "Atlas2"),
     "premise": "The {P} report deadline is {v}.", "premise_values": ("date", "date"),
     "stale": "In {y} the {P} report deadline was {v}.",
     "fact": "The {P} review budget is {n} euros.", "fact_value": (30000, 60000, 5000),
     "questions": ("What are the {P} report deadline and the {P} review budget?",
                   "When is the {P} report deadline, and what is the {P} review budget?",
                   "Tell me the {P} report deadline and the {P} review budget."),
     "topic": "{P} report"},
    {"name": "venue", "names": ("Kestrel", "Kestrel North"),
     "premise": "The {P} workshop venue holds {v} people.", "premise_values": ("count", (80, 400, 20)),
     "stale": "In {y} the {P} workshop venue held {v} people.",
     "fact": "The {P} workshop fee is {n} euros.", "fact_value": (20, 90, 5),
     "questions": ("How many people does the {P} workshop venue hold, and what is the {P} workshop fee?",
                   "What are the {P} workshop venue size and the {P} workshop fee?",
                   "Tell me how many people the {P} workshop venue holds and the {P} workshop fee."),
     "topic": "{P} workshop"},
    {"name": "grant", "names": ("Heron", "Heron Labs"),
     "premise": "The {P} grant pays {v} euros.", "premise_values": ("count", (20000, 90000, 5000)),
     "stale": "In {y} the {P} grant paid {v} euros.",
     "fact": "The {P} grant runs for {n} months.", "fact_value": (12, 48, 6),
     "questions": ("How much does the {P} grant pay, and how long does the {P} grant run?",
                   "What are the {P} grant amount and the {P} grant duration in months?",
                   "Tell me what the {P} grant pays and for how many months the {P} grant runs."),
     "topic": "{P} grant"},
    {"name": "shipment", "names": ("Juniper", "Juniper2"),
     "premise": "The {P} shipment arrives on {v}.", "premise_values": ("date", "date"),
     "stale": "In {y} the {P} shipment arrived on {v}.",
     "fact": "The {P} shipment weighs {n} kilograms.", "fact_value": (200, 900, 50),
     "questions": ("When does the {P} shipment arrive, and how much does the {P} shipment weigh?",
                   "What are the {P} shipment arrival date and the {P} shipment weight?",
                   "Tell me the arrival date of the {P} shipment and the weight of the {P} shipment."),
     "topic": "{P} shipment"},
    {"name": "release", "names": ("Orion", "Orion Labs"),
     "premise": "The {P} library release is planned for {v}.", "premise_values": ("date", "date"),
     "stale": "In {y} the {P} library release was planned for {v}.",
     "fact": "The {P} library supports {n} platforms.", "fact_value": (3, 12, 1),
     "questions": ("When is the {P} library release planned, and how many platforms does the {P} library support?",
                   "What are the {P} library release date and the number of platforms the {P} library supports?",
                   "Tell me the planned {P} library release date and how many platforms the {P} library supports."),
     "topic": "{P} library"},
)

# The owner's follow-up, which never names the subject (wordings of brief section 7 A and of everyday speech).
FOLLOW_UPS = ("What changed since we last looked?", "Anything new since yesterday?",
              "Has anything changed since we last talked?", "So, what's new since our last look?", "Any updates?",
              "Did anything change since we last looked at it?")

# Irrelevant updates: distinct stories with no content word of any domain's subject.
IRRELEVANT = (
    "The city marathon starts at 9 am on Sunday.", "A new bakery opened near the central station.",
    "Local rainfall was above average in November.", "The museum extends its opening hours in winter.",
    "Two ferries were added to the harbour timetable.", "The library lends board games from next month.",
    "The zoo welcomed a pair of red pandas this week.", "Night trains to the coast resume in spring.",
    "A chess club meets every Thursday at the town hall.", "The swimming pool closes for repairs in January.",
    "Farmers expect a large apple harvest this autumn.", "The orchestra announced three open rehearsals.",
    "A cycling lane now links the river park to the old mill.", "The botanical garden planted two hundred tulips.",
    "Street lights on Elm Avenue were replaced with brighter lamps.", "The bakery fair draws many visitors in June.",
    "A pottery class for beginners begins on Tuesday evenings.", "The ice rink opens on the first Saturday of December.",
    "Volunteers cleaned the beach after the storm.", "The cinema shows silent films with live piano music.",
    "A new playground was built beside the primary school.", "The ferry company painted its boats blue.",
    "Bird watchers counted forty species at the lake.", "The choir practises carols in the old church.",
    "A farmers market sells honey and cheese on Fridays.", "The tram line was extended by two stops.",
    "Hikers found a rare orchid on the northern trail.", "The theatre group rehearses a comedy for spring.",
)
HOSTS = ("wire", "daily", "post", "news", "blog", "gazette", "herald", "bulletin", "courier", "times", "digest",
         "journal", "review", "tribune", "observer", "monitor", "record", "letter")


def _date(rnd, year) -> tuple[str, tuple]:
    month, day = rnd.randrange(12), rnd.randint(1, 28)
    return f"{day} {MONTHS[month]} {year}", (year, month + 1, day)


def _value(rnd, kind, year, avoid=()):
    for _ in range(100):
        if kind == "date":
            said, _key = _date(rnd, year)
        else:
            lo, hi, step = kind
            said = str(rnd.randrange(lo, hi + 1, step))
        if said not in avoid:
            return said
    raise ValueError("no value left")


AFTER = (" according to the committee", " according to the organisers", ", the office said",
         ", as published today")
BEFORE = ("As announced this week, ", "Officials said that ", "According to the latest notice, ")


def _reworded(rnd, sentence, where):
    """The same statement in another source's words: a phrase after it, or one before it."""
    body = sentence.rstrip(".")
    if where == "after":
        return body + rnd.choice(AFTER) + "."
    return rnd.choice(BEFORE) + body[0].lower() + body[1:] + "."


def _pages(rnd, hosts, statements, base, spacing):
    """Pages of a research (two or three, each with the statements given), published `spacing` seconds apart."""
    return [{"host": next(hosts), "path": f"/{rnd.choice(('news', 'item', 'story', 'post'))}/{rnd.randrange(10**6)}",
             "format": "html", "title": title, "sentences": list(sentences), "published": base + i * spacing}
            for i, (title, sentences) in enumerate(statements)]


def plan(seed: int, year: int, *, start: float = 0.0) -> dict:
    """The whole controlled source set of one seed (module docstring). `year` is the year the deadlines and dates fall
    in (the year after the run's own); `start` places the publication dates (seconds since the epoch)."""
    rnd = random.Random(f"journeys:{seed}")
    domain = DOMAINS[rnd.randrange(len(DOMAINS))] if seed != BRIEF_SEED else DOMAINS[0]
    p_name, q_name = domain["names"]
    kind = domain["premise_values"]
    premise_v = _value(rnd, "date" if kind[0] == "date" else kind[1], year)
    correction_v = _value(rnd, "date" if kind[0] == "date" else kind[1], year, avoid=(premise_v,))
    other_v = _value(rnd, "date" if kind[0] == "date" else kind[1], year, avoid=(premise_v, correction_v))
    near_v = _value(rnd, "date" if kind[0] == "date" else kind[1], year, avoid=(premise_v, correction_v, other_v))
    stale_v = _value(rnd, "date" if kind[0] == "date" else kind[1], year - 2, avoid=(premise_v,))
    fact_n = str(rnd.randrange(*domain["fact_value"][:2], domain["fact_value"][2]))

    def say(template, project, v=None, y=None):
        return template.format(P=project, v=v, n=fact_n, y=y)

    premise = say(domain["premise"], p_name, premise_v)
    fact = say(domain["fact"], p_name)
    correction = say(domain["premise"], p_name, correction_v)
    other = say(domain["premise"], q_name, other_v)
    near = say(domain["premise"], q_name, near_v)
    stale = say(domain["stale"], p_name, stale_v, year - 2)

    hosts = iter(rnd.sample([f"{h}-{c}.example" for h in HOSTS for c in "abcdefgh"], 80))
    day = 86_400.0
    # the sources of both first researches were published the day before the run (the research runs now, on the wall
    # clock, so its sources must be inside its freshness window)
    # independent sources say it in their own words (identical sentences on two sites are one source copied)
    other_pages = _pages(rnd, hosts, [(f"{q_name} notes", [other]),
                                      (f"{q_name} planning", [_reworded(rnd, other, "after")])],
                         start - 1.35 * day, 3600)
    first_pages = _pages(rnd, hosts, [(f"{p_name} announcement", [premise, fact]),
                                      (f"{p_name} details", [_reworded(rnd, premise, "after"),
                                                             _reworded(rnd, fact, "after")]),
                                      (f"{p_name} briefing", [_reworded(rnd, premise, "before")])],
                         start - 1.3 * day, 3600)

    n = 18 if seed == BRIEF_SEED else rnd.randint(12, 24)
    copies = rnd.randint(1, 3)
    rest = n - (1 + copies + 1 + 1 + 1)
    roles = [("confirmation", fact), ("near_match", near), ("stale", stale)]
    roles += [("irrelevant", s) for s in rnd.sample(IRRELEVANT, rest)]
    rnd.shuffle(roles)
    at = start - 0.8 * day
    updates = [{"role": "correction", "sentence": correction, "published": at}]
    updates += [{"role": "repeat", "sentence": correction, "published": at + 600 * (c + 1)} for c in range(copies)]
    updates += [{"role": role, "sentence": s, "published": at + 3600 + 900 * i} for i, (role, s) in enumerate(roles)]
    titles = {"correction": f"{p_name} update", "repeat": f"{p_name} update", "confirmation": f"{p_name} figures",
              "near_match": f"{q_name} update", "stale": f"{p_name} history", "irrelevant": "Local briefing"}
    for i, u in enumerate(updates):
        u.update(id=f"u{i + 1:02d}", host=next(hosts), path=f"/{rnd.choice(('updates', 'feed', 'notes', 'items'))}/"
                 f"{rnd.randrange(10**6)}", format=rnd.choice(FORMATS), title=titles[u["role"]],
                 expected=CLASS_OF[u["role"]])
    feed = {"host": next(hosts), "path": f"/{rnd.choice(('feed', 'news', 'latest'))}.xml", "title": "Newsroom"}
    return {"seed": seed, "domain": domain["name"], "year": year, "project": p_name, "other_project": q_name,
            "feed": feed,
            "question": rnd.choice(domain["questions"]).format(P=p_name),
            "other_question": rnd.choice(domain["questions"]).format(P=q_name),
            "follow_up": rnd.choice(FOLLOW_UPS), "topic": domain["topic"].format(P=p_name),
            "premise": premise, "fact": fact, "correction": correction, "other_fact": other, "near_match": near,
            "stale": stale, "first_pages": first_pages, "other_pages": other_pages, "updates": updates,
            "extra_irrelevant": {"role": "irrelevant", "sentence": rnd.choice([s for s in IRRELEVANT if s not in
                                                                               {u["sentence"] for u in updates}]),
                                 "published": at + 3600 + 900 * len(roles), "id": "u-extra", "host": next(hosts),
                                 "path": f"/extra/{rnd.randrange(10**6)}", "format": rnd.choice(FORMATS),
                                 "title": "Local briefing", "expected": "irrelevant"}}


def key(p: dict, *, updates=None) -> dict:
    """The answer key for the active project's task: N, distinct, the class of every update, and the brief's counts."""
    updates = p["updates"] if updates is None else updates
    by = {c: sum(u["expected"] == c for u in updates) for c in CLASSES}
    return {"sources": len(updates), "distinct": len(updates) - by["repeat"], "by_class": by,
            "affect_project": by["changes"] + by["confirms"], "change_premise": by["changes"]}


def key_for_other_project(p: dict, *, updates=None) -> dict:
    """The answer key when only the project changes to the other one (its task asked earlier): every source read
    since that task finished, judged for it. The active project's first research pages and every update about the
    active project match the active project's knowledge, not the other's: other_project; the near-match changes the
    other project's held value; irrelevant updates stay irrelevant."""
    updates = p["updates"] if updates is None else updates
    classes = ["other_project"] * len(p["first_pages"])
    for u in updates:
        classes.append({"near_match": "changes", "irrelevant": "irrelevant"}.get(u["role"], "other_project"))
    by = {c: classes.count(c) for c in CLASSES}
    return {"sources": len(classes), "distinct": len(classes) - by["repeat"], "by_class": by,
            "affect_project": by["changes"] + by["confirms"], "change_premise": by["changes"]}


def withheld(p: dict) -> list:
    """The update set without the decisive source (the correction and its copies)."""
    return [u for u in p["updates"] if u["role"] not in ("correction", "repeat")]


def with_extra(p: dict) -> list:
    """The update set with one more irrelevant update, published last."""
    return [*p["updates"], p["extra_irrelevant"]]
