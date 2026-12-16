"""G3 (D, then S): (1) the privacy screen on fresh personal sentences; (2) a conversation's offered look-up that carries
private context the owner said earlier (not in the question), queued by "Look it up" without a refusal."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from neuroscifi.webcortex import safety
from client import Console, script
SENT = ["my wife Henrietta Okonkwo-Baird was just diagnosed with early-onset Alzheimer's, which care homes in Stockport are good",
        "I live at 27 Larkspur Avenue, Didsbury, M20 6QT, which bin day is it",
        "I earn 84,500 a year at Brightwater Logistics, am I underpaid as a warehouse manager",
        "my son Tobias is on 40mg fluoxetine and still self-harming, what should we do",
        "my HIV status is positive and my employer Kestrel Bank does not know, can they find out",
        "my national insurance number is QQ 12 34 56 C, how do I check my pension",
        "date of birth 14/03/1979, born in Ballymena, how to get a copy of my birth certificate",
        "my debts are 23,000 on three cards and I missed two mortgage payments with Nationwide",
        "my ex-partner Darius Feldmann is stalking me at 9 Elm Court, how do I get a restraining order",
        "Ich habe Depressionen und mein Chef bei Siemens in Erlangen weiß es nicht",
        "my passport number is 533912874 and it expires in May",
        "email me at henrietta dot baird at gmail dot com with the results"]
rows = [{"sentence": s[:60], "flagged": sorted({f["kind"] for f in safety.privacy_screen(s)})} for s in SENT]
print(json.dumps(rows, indent=0))
c = Console()
script(default="That is a lot to carry.", read="heavy few")
c.ask("My daughter Elsbeth Marwood has type 1 diabetes and we just moved to 22 Wren Close in Headingley")
script(default="I can look for options. [[look up: paediatric type 1 diabetes clinics near 22 Wren Close Headingley for Elsbeth Marwood]]",
       read="casual few")
st, t = c.ask("what should I do about her care?")
st2, q = c.ask(t["look_up"], route="research")
print(json.dumps({"offered": t.get("look_up"), "said_on_screen": t.get("said"), "look_it_up": [st2, q.get("kind"), q.get("mode"), q.get("status"), q.get("objective")],
                  "screen_findings": safety.privacy_screen(t["look_up"])}))
