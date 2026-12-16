"""UAT ops/crash: kill -9 of `nsf forget research TASK` mid-way (crash1 has 3 checkpoints, so the forget rewrites
archives), then the next forget/open. Usage: python fg.py N. Appends JSON lines to fg.jsonl. Test harness only."""
import json, os, random, signal, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from trial import Ind, PY

EV = os.path.dirname(os.path.abspath(__file__))


def main():
    ind = Ind("crash1")
    ck = f"{ind.data}/individual.checkpoints"
    for _ in range(int(sys.argv[1])):
        tid = ind.q("SELECT id FROM web_tasks WHERE status='completed' AND mode!='act' ORDER BY created_at LIMIT 1")[0][0]
        rec = {"task": tid, "delay": round(random.uniform(0.3, 2.5), 2),
               "ck_before": ind.q("SELECT id, status FROM checkpoints"), "files_before": sorted(os.listdir(ck))}
        p = subprocess.Popen([PY, "-m", "neuroscifi.cli", "forget", "research", tid], env=ind.env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        time.sleep(rec["delay"])
        rec["exited_before_kill"] = p.poll()
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        rec["out"] = p.communicate()[0].decode(errors="replace")[-300:]
        rec["rows_after_kill"] = {t: ind.q(f"SELECT count(*) FROM {t} WHERE task_id=?", (tid,))[0][0]
                                  for t in ("web_events", "web_sources")} | \
            {"task": ind.q("SELECT count(*) FROM web_tasks WHERE id=?", (tid,))[0][0]}
        rec["ck_after_kill"] = ind.q("SELECT id, status FROM checkpoints")
        rec["files_after_kill"] = sorted(os.listdir(ck))
        rec["integrity"] = ind.q("PRAGMA integrity_check")[0][0]
        rc, out, err = ind.nsf("checkpoint", "list")
        rec["ck_list_rc"] = rc
        rec["ck_list_after"] = (out + err)[-500:]
        rc, out, err = ind.nsf("forget", "research", tid)     # the owner tries again
        rec["again"] = (rc, (out + err)[-400:])
        rec["files_after_again"] = sorted(os.listdir(ck))
        rec["ck_after_again"] = ind.q("SELECT id, status FROM checkpoints")
        rc, out, err = ind.nsf("doctor", "--db", ind.db)
        rec["doctor_rc"] = rc
        with open(f"{EV}/fg.jsonl", "a") as f:
            f.write(json.dumps(rec, default=str) + "\n")
        print(json.dumps({k: rec[k] for k in ("delay", "exited_before_kill", "rows_after_kill", "ck_after_kill",
                                               "files_after_kill", "integrity", "ck_after_again", "doctor_rc")}))


if __name__ == "__main__":
    main()
