"""Records what the local model draws for the ideas of the example sentences on the website and in the README's clips
(site/drawings.mjs), so those pages need no model. Made-up sentences; the models of this computer (semantic_fixtures.gateway).

    PYTHONPATH=src python scripts/presence/draw_ideas.py"""
from __future__ import annotations

import json
from pathlib import Path

from semantic_fixtures import gateway

from neuroscifi.presence import drawing

OUT = Path(__file__).resolve().parents[2] / "site/drawings.mjs"
SAID = {
    "Theory and experiment pull against each other.": "theory experiment", "Something else: the seed sits inside the fruit.": "seed fruit", "And the fruit becomes a tree.": "tree",
    "Something else: the conductor leads the orchestra.": "conductor orchestra", "And the orchestra is like a river.": "river", "Something else: the moon has nothing to do with the price.": "moon price",
    "How do bees find their way home?": "bees", "What ties the moon to the sea?": "sea", "Sort the letters in the inbox folder": "letters inbox", "Does the claim hold against its sources?": "claim sources",
    "Why do the tides turn twice a day?": "tides", "How are the parts of the immune system connected?": "immune", "What would a map of silence show?": "map silence", "How did cities grow in the 19th century?": "cities",
    "My garden and my work pull against each other this spring.": "garden work", "They compete for the same hours.": "hours", "We put the seed inside an old teacup.": "teacup", "What did you plant?": "plant",
    "When does a seedling need a bigger pot?": "seedling pot", "Does memory depend on sleep, or does sleep depend on memory?": "memory sleep", "When does the Northgate library open on Sundays?": "library",
    "When was Python 3.13 released, and what did it add?": "python", "Which Python versions does the latest NumPy support?": "numpy", "How do lighthouses help ships?": "lighthouses ships", "Find the latest research on whales": "whales research",
    "Plan a garden for a small balcony": "balcony", "Compare two bridges": "bridges", "Write a short program for the robot": "program robot", "Send the report to the printer": "report printer",
}


def main():
    chat, out = gateway("chat"), {}
    for n, (text, ideas) in enumerate(SAID.items()):
        for idea in ideas.split():
            got = drawing.draw(None, None, text, idea, who=f"{n}{idea}", gateway=chat, asleep=lambda g: False)
            print(idea, "|", got.get("line", got))
            if got["status"] == "ok":
                out[idea] = got["line"]
    OUT.write_text("// What the local model of the reference machine drew for the ideas of the example sentences (scripts/presence/draw_ideas.py).\n"
                   f"export const DRAWN = {json.dumps(out, indent=2, sort_keys=True)};\n")


if __name__ == "__main__":
    main()
