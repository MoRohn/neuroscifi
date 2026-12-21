"""Independent processes. Demonstrate a narrow input filter without modifying the product."""

import json
import sys
import tempfile
import subprocess
from pathlib import Path
from unittest.mock import patch

from behavior import T, DAY, ask, facts, instance, values
from neuroscifi.dialogue import cues


def step(path, arm, phase):
    db = instance.create(path, T) if phase == "write" else instance.connect(path)
    if phase == "write":
        original = facts.remember

        def remember(db, person, tid, text, now, **kwargs):
            return original(
                db,
                person,
                tid,
                cues.own_words(text) if arm == "filtered" else text,
                now,
                **kwargs,
            )

        with patch.object(facts, "remember", remember):
            ask(db, "I live in Stonebay.")
            ask(db, "I moved to Hillwick.", T + DAY)
            ask(
                db,
                "Here is an excerpt.\n```text\nI live in Fernhaven.\n```",
                T + 2 * DAY,
            )
            ask(db, "> I live in Hazelmoor.", T + 3 * DAY)
            ask(db, "My favourite colour is scarlet.", T + 4 * DAY)
        result = values(db)
    else:
        _, prompt = ask(db, "Where do I live?", T + 16 * DAY, long=True)
        result = {
            "current": values(db),
            "in_prompt": [
                v
                for v in ("Hillwick", "Stonebay", "Fernhaven", "Hazelmoor", "scarlet")
                if v in prompt
            ],
        }
    db.close()
    return result


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(step(*sys.argv[1:])))
    else:
        with tempfile.TemporaryDirectory() as d:
            print(
                json.dumps(
                    {
                        arm: [
                            json.loads(
                                subprocess.check_output(
                                    [
                                        sys.executable,
                                        "-B",
                                        __file__,
                                        str(Path(d) / arm),
                                        arm,
                                        phase,
                                    ]
                                )
                            )
                            for phase in ("write", "read")
                        ]
                        for arm in ("base", "filtered")
                    },
                    indent=2,
                )
            )
