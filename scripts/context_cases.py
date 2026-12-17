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
SEEDS = {"pilot": 991787, "holdout": 367931}


def cases(split):
    rng = random.Random(SEEDS[split])
    for n in range(100):
        name = ("Lumen" if split == "pilot" else "Oriole") + str(rng.randrange(100000, 999999))
        fact, yes, no, answer = PROPERTIES[n % len(PROPERTIES)]
        pad = "The north entrance has a yellow arch. " * 12
        target = f"Only in {2020 + n % 5}, {name} uses locker {rng.randrange(1000, 9999)}."
        record = (target + " " + pad, pad + target + " " + pad, pad + target)[n % 3]
        yield dict(subject=name, fact=fact.format(name=name, answer=answer), answer=answer,
                   positive=yes.format(name=name), negative=no.format(name=name),
                   record=record, target=target, question=f"Which locker did {name} use?")


def digest(split):
    return hashlib.sha256(json.dumps(list(cases(split)), sort_keys=True).encode()).hexdigest()
