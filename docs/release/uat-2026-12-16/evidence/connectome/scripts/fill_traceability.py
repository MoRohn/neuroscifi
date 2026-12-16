"""Fill lane connectome's cells of TRACEABILITY.md: column 10 (this assessment's evidence) and 11 (disposition)."""
import re, sys
from pathlib import Path
P = Path(sys.argv[1])
E = "evidence/connectome/"
EV = {  # row number: (evidence, disposition or None to leave PENDING)
 1: (f"D: decide never called on research/action/talk dispatch ({E}CODE_HEALTH.md, {E}MAP.md row executive N)", "Matches register (not consulted on dispatch)"),
 2: (f"S: one orchestrator, but nothing said in talk reaches its queries ({E}MAP.md CONN-06)", None),
 4: (f"D/S: on, no measured gain; calibration reorders autonomous research after 20 settled forecasts ({E}E1_LEARNING.md)", "Borderline wording (E1)"),
 7: ("not checked by connectome", None), 5: ("not checked by connectome", None), 6: ("not checked by connectome", None),
 8: (f"D: nsf self shows autonomy activity ({E}AUTONOMY_24H.md)", None),
 9: (f"D: inactive, no promotion ever recorded ({E}E1_LEARNING.md)", "Matches"),
 10: (f"D: off after setup ({E}E1_LEARNING.md)", None),
 11: (f"D/S: one file, but talk, research, actions and curiosity do not read each other ({E}MAP.md table; CONN-01, CONN-02)", "NOT MET as 'one individual' (D1)"),
 13: (f"S: an unaccepted research conclusion leaves talk after 1 h ({E}MAP.md CONN-08)", None),
 14: (f"S: talk's recall is shared-word overlap, not memory by meaning; wrong fact recalled ({E}MAP.md CONN-03)", "NOT MET for talk (D1)"),
 16: (f"S: talk gets no past days and no date ({E}MAP.md CONN-01, CONN-05)", "NOT MET (D1)"),
 18: (f"D: 180-day talk expiry proven, silent; research kept forever ({E}MAP.md CONN-10)", None),
 19: (f"S: working memory reaches research answers only; not talk, plan, voice, Pocket talk ({E}MAP.md flows 32-33)", "Matches register (research only); gap for D1"),
 20: ("not checked by connectome", None),
 22: (f"S: action result reaches resume; resume does not name the changed file ({E}MAP.md CONN-14)", None),
 23: (f"S: research and action results reach what-changed ({E}MAP.md)", None),
 24: ("not checked by connectome", None),
 25: (f"S: a correction said in talk marks no premise and changes no knowledge ({E}MAP.md CONN-12)", "Partly: owner knowledge path only"),
 26: ("not checked by connectome", None),
 27: (f"D: off; demos re-run match ({E}E1_LEARNING.md)", "Matches (E1)"),
 28: (f"D: off; matches ({E}E1_LEARNING.md)", "Matches (E1)"),
 29: (f"D: off; demo part 1 and 4-instance bench match; growth ratio 1.2548 vs 1.25 margin stale ({E}E1_LEARNING.md)", "Matches, stale number (E1)"),
 30: (f"D: runs hourly from the research worker with Sleep off once a grant exists (webcortex/scheduler.py:1108-1122), writes live settings; dormant on day 1 ({E}E1_LEARNING.md, {E}AUTONOMY_24H.md)", "NOT MET: register says 'runs inside Sleep' (E1)"),
 31: (f"D: on; site says it comes with Sleep ({E}E1_LEARNING.md)", "Borderline wording (E1)"),
 32: (f"D/S: off; foresight demo +1 in every arm vs recorded ({E}E1_LEARNING.md)", "Matches (E1)"),
 33: (f"D: off ({E}E1_LEARNING.md)", "Matches (E1)"),
 34: (f"S: on by default; an adopted habit changes the reply prompt; only benefit measure 48 % worse, 1 simulated person ({E}E1_LEARNING.md F1); absent on S-pub", "NOT MET (E1)"),
 54: (f"D: the skill question names `nsf nervous skills adopt ID`, exit 2, S-pub too ({E}MAP.md CONN-04); stand-in family C 44/54 vs recorded 50/54 ({E}E1_LEARNING.md)", "NOT MET as promised (A2)"),
 55: (f"S: a promoted skill reaches the plan only as a reflex ({E}MAP.md)", None),
 56: (f"S: talk reaches Pocket talk; actions never reach Pocket ({E}MAP.md)", None),
 61: (f"D: presence/meaning read by nothing but the UI ({E}MAP.md)", None),
 68: ("not checked by connectome", None),
 77: (f"D: owner command only ({E}E1_LEARNING.md)", "Matches (E1)"),
 90: (f"D/S: setup turns autonomy on (20/day); the day's allowance is spent within ~1 h of the first question; an unmentioned 12-task cap stops it ({E}AUTONOMY_24H.md CONN-A3, CONN-A4)", "Partly (E1, told only in setup and views)"),
}
def cells(line):
    return re.split(r"(?<!\\)\|", line)
out = []
for line in P.read_text().splitlines():
    c = cells(line)
    if line.startswith("| ") and len(c) >= 13 and c[1].strip().isdigit() and int(c[1]) in EV and "connectome" in c[10]:
        ev, disp = EV[int(c[1])]
        others = [x for x in re.findall(r"[a-z0-9]+", re.sub(r"PENDING", "", c[10])) if x != "connectome"]
        c[10] = " " + ev + (f"; PENDING({', '.join(others)})" if others else "") + " "
        if disp:
            c[11] = " " + (f"connectome: {disp}; PENDING" if others else disp) + " "
        line = "|".join(c)
    out.append(line)
P.write_text("\n".join(out) + "\n")
print(sum(1 for l in out if "PENDING(" in l and "connectome" in l), "rows still name connectome as pending")
