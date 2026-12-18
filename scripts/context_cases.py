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

VERIFICATION = (
    ("The {name} campsite has {answer} tent pitches.", "How many tents can be pitched at {name}, one per site?",
     "How many camper vans fit at the {name} campsite?", "32"),
    ("The {name} class meets at {answer} on Mondays.", "At what time is the Monday lesson at {name}?",
     "At what time does the {name} class meet on Thursdays?", "15:30"),
    ("The {name} train stops at platform {answer}.", "Which platform should I use to catch {name}?",
     "What is the {name} train number?", "11"),
    ("The {name} recipe needs {answer} eggs.", "How many eggs go into a batch of {name}?",
     "How many portions does the {name} recipe make?", "three"),
    ("The {name} parcel weighs {answer} grams.", "How many grams does the {name} package weigh?",
     "How many centimetres wide is the {name} parcel?", "575"),
    ("The {name} store offers {answer} days for returns.", "How many days do I have to bring a purchase back to {name}?",
     "How many days does shipping from the {name} store take?", "21"),
    ("The {name} workshop fee includes {answer}.", "What does the price of the {name} class cover?",
     "How much is the {name} workshop fee?", "lunch"),
    ("The {name} book club reads a new title every {answer} weeks.", "How many weeks do members of {name} spend on each book?",
     "How many weeks does the {name} book club take off for holidays?", "four"),
    ("The {name} bridge is {answer} metres wide.", "How many metres across is the width of {name}?",
     "How many metres long is the {name} bridge?", "17"),
    ("The {name} choir rehearses on {answer}.", "Which day do the singers in {name} practise?",
     "What day does the {name} choir perform?", "Tuesday"),
    ("The {name} flight lands at {answer}.", "When is {name} due to touch down?",
     "When does the {name} flight take off?", "21:25"),
    ("The {name} hotel requires a {answer} deposit.", "What percentage must be paid up front to reserve at {name}?",
     "What percentage is the tax at the {name} hotel?", "30%"),
    ("The {name} puzzle has {answer} pieces.", "How many parts make up the {name} jigsaw?",
     "How many pieces are in the Pinecrest puzzle?", "750"),
    ("The {name} bike rack is beside the {answer}.", "What is next to the cycle stand at {name}?",
     "How many bikes can the {name} bike rack hold?", "fountain"),
    ("The {name} bakery was founded in {answer}.", "Which year did {name} start its business?",
     "In which year did the {name} bakery change owners?", "1996"),
    ("The {name} tournament accepts {answer} teams.", "How many teams can enter the {name} competition?",
     "How many players are on each team in the {name} tournament?", "eight"),
    ("The {name} tree produces fruit in {answer}.", "In which month does {name} bear fruit?",
     "When does the {name} tree flower?", "September"),
    ("The {name} theatre admits children aged {answer} and older.", "What is the minimum age to enter {name}?",
     "What age qualifies for a senior ticket at the {name} theatre?", "12"),
    ("The {name} dress code requires a {answer} jacket.", "What colour jacket should I wear for {name}?",
     "What colour shoes does the {name} dress code require?", "blue"),
    ("The {name} cabin has {answer} single beds.", "How many beds for one person are in {name}?",
     "How many double beds does the {name} cabin have?", "four"),
)
SEEDS = {"pilot": 991787, "holdout": 367931, "release": 643187, "verification": 764129}


def cases(split):
    rng = random.Random(SEEDS[split])
    templates = {"release": RELEASE, "verification": VERIFICATION}.get(split, PROPERTIES)
    prefix = {"pilot": "Lumen", "holdout": "Oriole", "release": "Cardinal", "verification": "Wren"}[split]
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
