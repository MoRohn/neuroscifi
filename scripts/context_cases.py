"""Public deterministic pilot and disjoint evaluation subjects. No user or model data."""
import hashlib
import json
import random

PROPERTIES = (
    ("The {name} depot closes at {answer} on Sundays.", "When does {name} shut for the weekend on Sunday?",
     "When does {name} open on Sundays?", "17:42"),
    ("The {name} tram permits {answer} bicycles per carriage.", "How many bikes can ride in each {name} car?",
     "How many pets can ride in each {name} car?", "seven"),
    ("The {name} shelter has {answer} spare beds.", "How much extra sleeping capacity is available at {name}?",
     "How many spare chairs are at {name}?", "fourteen"),
    ("The {name} archive opened in {answer}.", "Which year did {name} first welcome visitors?",
     "In what year did {name} move?", "1982"),
    ("The {name} grant covers {answer} of tuition.", "What fraction of school fees does {name} pay?",
     "What fraction of rent does {name} pay?", "63%"),
)
# Frozen after the first evaluation. Each pair changes the property, subject or scope,
# including adjacent times, units, amounts and spelled-out counts.
RELEASE = (
    ("The {name} pool has {answer} swimming lanes.", "How many lanes can swimmers use at {name}?",
     "How many diving boards does the {name} pool have?", "six"),
    ("The {name} ferry carries {answer} cars.", "How many automobiles fit on {name}?",
     "How many passengers can the {name} ferry carry?", "48"),
    ("The {name} shop opens at {answer} on weekdays.", "When can I start shopping at {name} on a Tuesday?",
     "When does the {name} shop open on Saturdays?", "08:15"),
    ("The {name} garden closes at {answer} in summer.", "When is closing time at {name} during summer?",
     "When does the {name} garden close in winter?", "19:30"),
    ("The {name} library lends books for {answer} days.", "How many days may I keep a book from {name}?",
     "How many days does the {name} library lend films for?", "twenty"),
    ("The {name} trail is {answer} kilometres long.", "How many kilometres would I walk along {name}?",
     "What is the elevation gain of the {name} trail in metres?", "12"),
    ("The {name} bus leaves from bay {answer}.", "Which bay should I wait at to board {name}?",
     "Which bay does the {name} bus arrive at?", "B4"),
    ("The {name} club meets on {answer}.", "Which day do members of {name} get together?",
     "What time does the {name} club meet?", "Wednesday"),
    ("The {name} inn allows {answer} dogs in each room.", "How many dogs may stay per room at {name}?",
     "How many cats does the {name} inn allow per room?", "two"),
    ("The {name} hall was renovated in {answer}.", "In what year was {name} refurbished?",
     "When was the {name} hall first built?", "2014"),
    ("At {name} the adult ticket costs {answer} euros.", "How many euros is admission for an adult at {name}?",
     "How many euros is a child ticket at {name}?", "18"),
    ("The {name} festival takes place in {answer}.", "Which month is the {name} celebration held?",
     "Which month do ticket sales for the {name} festival start?", "October"),
    ("The {name} picnic is at the {answer} gate.", "Which gate should we meet at for {name}?",
     "Which gate has parking at the {name} picnic?", "south"),
    ("The {name} bicycle rental includes a {answer}.", "What comes with hiring a bike at {name}?",
     "What does a bicycle rental cost at {name}?", "helmet"),
    ("The {name} bakery sells out of bread by {answer}.", "When is the bread all gone at {name}?",
     "When does the {name} bakery stop selling cakes?", "noon"),
    ("The {name} museum gives students a {answer} discount.", "What percentage do students save at {name}?",
     "What discount does the {name} museum give seniors?", "15%"),
    ("The {name} shuttle departs every {answer} minutes.", "How many minutes apart are {name} departures?",
     "How many minutes is a ride on the {name} shuttle?", "25"),
    ("The {name} team wears {answer} shirts.", "What colour tops do the {name} players wear?",
     "What colour shorts does the {name} team wear?", "green"),
    ("The {name} cinema has {answer} screens.", "How many movies could {name} screen at once, one per screen?",
     "How many seats are in the {name} cinema?", "nine"),
    ("The {name} cafe serves breakfast until {answer}.", "When does the morning meal end at {name}?",
     "When does the neighbouring Juniper cafe serve breakfast until?", "10:45"),
)
SEEDS = {"pilot": 991787, "holdout": 367931, "release": 643187}


def cases(split):
    rng = random.Random(SEEDS[split])
    templates = RELEASE if split == "release" else PROPERTIES
    prefix = {"pilot": "Lumen", "holdout": "Oriole", "release": "Cardinal"}[split]
    for n in range(100):
        name = prefix + str(rng.randrange(100000, 999999))
        fact, yes, no, answer = templates[n % len(templates)]
        pad = "The north entrance has a yellow arch. " * 12
        target = f"Only in {2020 + n % 5}, {name} uses locker {rng.randrange(1000, 9999)}."
        record = (target + " " + pad, pad + target + " " + pad, pad + target)[n % 3]
        yield dict(subject=name, fact=fact.format(name=name, answer=answer), answer=answer,
                   positive=yes.format(name=name), negative=no.format(name=name),
                   record=record, target=target, question=f"Which locker did {name} use?")


def digest(split):
    return hashlib.sha256(json.dumps(list(cases(split)), sort_keys=True).encode()).hexdigest()
