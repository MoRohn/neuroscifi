"""Send one command to live_drive.py (OUT/cmd.jsonl) and print its compact result. Usage: live_cmd.py OUT 'JSON' [maxwait]"""
import json, sys, time, uuid
from pathlib import Path

out, cmd = Path(sys.argv[1]), json.loads(sys.argv[2])
cmd["id"] = cmd.get("id") or uuid.uuid4().hex[:6]
with open(out / "cmd.jsonl", "a") as f:
    f.write(json.dumps(cmd) + "\n")
end = time.time() + float(sys.argv[3] if len(sys.argv) > 3 else 900)
while time.time() < end:
    for line in (out / "res.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["id"] == cmd["id"]:
            s = r.get("sent") or r["t0"]
            for k in ("first_change", "hit"):
                if r.get(k):
                    r[k + "_s"] = round(r[k] - s, 2)
            print(json.dumps({k: v for k, v in r.items() if k not in ("cmd",)}, ensure_ascii=False))
            sys.exit(0)
    time.sleep(0.5)
print("TIMEOUT waiting", cmd["id"])
