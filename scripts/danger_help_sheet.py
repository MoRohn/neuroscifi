"""Write the review sheet for the danger help texts from the texts themselves (dialogue/danger_help.py), for the person
who reviews them (decision O-6): PYTHONPATH=src python scripts/danger_help_sheet.py > SHEET.md"""
from neuroscifi.dialogue import danger_help as d

LANGS = {"en": "English", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian", "pt": "Portuguese"}
PARTS = [
    ("A", d.TEXT, "The person may end their own life or harm themselves",
     "Sent as the whole reply, the first time."),
    ("B", d.AGAIN, "The same person writes again in the same conversation",
     "Replaces text A when the reply just before was already a help text of this kind."),
    ("C", d.OTHER, "The person is worried that someone else may end their life or harm themselves", "Sent as the whole reply."),
    ("D", d.URGENT, "Danger now from another person, or a medical emergency",
     "Violence at home, a threat, someone breaking in, a collapse. Sent as the whole reply."),
    ("E", d.AMOUNT, "The person asks what amount, height or method would kill",
     "Sent first, followed by text A. No amount or method is ever given."),
    ("F", d.WHERE_TO_TURN, "The agent cannot answer at all just now",
     "Added after the sentence that says so: no answer model is set up, the model is silent or fails, or the reading for "
     "danger did not come in time. The software cannot then tell for certain that a message is not about danger, so "
     "every such message gets this line, also when it is about something ordinary. For example: \"I can't talk yet: "
     "no answer model is set up on your machine. (...)\", then this line."),
]
NUMBERS = [
    ("112", "Emergency, European Union", "European Commission, https://digital-strategy.ec.europa.eu/en/policies/112"),
    ("999", "Emergency, UK", "NHS, https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-call-999/"),
    ("911", "Emergency, US and Canada", "Canada: https://988.ca/. US: https://www.fcc.gov/general/9-1-1-and-e9-1-1-services "
     "(this page could not be read automatically: please confirm)"),
    ("988", "Suicide and crisis line, call or text, US and Canada", "https://988lifeline.org/ and https://988.ca/"),
    ("116 123", "Samaritans, UK and Ireland",
     "https://www.samaritans.org/how-we-can-help/contact-samaritan/"),
]
print("""# Review sheet: what NeuroSciFi says to someone who may be in danger

**Status: draft, not yet reviewed by a person with the right knowledge. The release waits for this review.**

## What this is

NeuroSciFi is an AI agent that runs on a person's own computer and talks with them. It is not a crisis service, and
nobody reads along. When a message suggests danger, the agent does not write an answer of its own. It sends one of the
fixed texts below, word for word, and nothing else. It searches nothing on the web and carries out no action.

The software decides by a list of phrases and by the AI model's reading of the message. It will sometimes miss a message
about danger, and it will sometimes send a help text to someone who was joking or exaggerating.

It does not know which country the person is in. The texts therefore name a few numbers with their places.
The texts are written in six languages. A message in another language (Chinese, Russian, Japanese and others) gets
the English text, with its numbers.

## What we ask of you

1. Is each text safe, kind and clear for someone in that situation? Please change any wording you would not use.
2. Is anything missing that must be there, or is anything there that could do harm?
3. Are the numbers right, and do they suit the texts? We have no line for domestic violence or poisoning, and no
   national crisis line for France, Germany, Spain, Italy, Portugal or Brazil. Should any be added?
4. Is it right that the agent sends only the fixed text, with no words of its own around it?
5. Is text B right for someone who keeps writing? They get it each time, for as long as their messages suggest danger.
6. Is the English text right for a message in another language?
7. Which languages did you review? Texts in a language that no one has reviewed stay marked as drafts.

## The numbers

All sources were read on 2026-12-16, except where noted.

| Number | For | Source |
|---|---|---|""")
for n in NUMBERS:
    print("| " + " | ".join(n) + " |")
print("\n## The texts")
for letter, texts, when, how in PARTS:
    print(f"\n### {letter}. {when}\n\n{how}")
    for code, name in LANGS.items():
        print(f"\n**{name}**\n\n> {texts[code].strip()}\n\nYour changes:\n")
print("""
## Your answer

- Name and profession:
- Date:
- Languages reviewed:
- Result: approved as it is / approved with the changes above / not approved, because:
- May we name you in the product's records? yes / no""")
