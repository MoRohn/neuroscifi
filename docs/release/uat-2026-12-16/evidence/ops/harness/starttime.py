"""H3 (ops lane): time from launching `nsf start` to the banner "NeuroSciFi is running." and to the console URL answering.
usage (inside `. env.sh idle`): python -I starttime.py LOGFILE OUT.json  -- starts `nsf start --no-browser` detached (capped)."""
import json, os, subprocess, sys, time, urllib.request
LOG, OUT = sys.argv[1], sys.argv[2]
DATA = os.path.expanduser("~/.local/share/neuroscifi")
urlf = f"{DATA}/individual.console.url"
t0 = time.time()
subprocess.Popen(["setsid", "/home/rohn/neuroscifi/.omc/bin/capped", os.environ["PY"], "-m", "neuroscifi.cli", "start",
                  "--no-browser"], stdout=open(LOG, "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                 env={**os.environ, "CAP": "2G"})
res, banner, answered = {}, None, None
while time.time() - t0 < 60 and (banner is None or answered is None):
    if banner is None and "NeuroSciFi is running." in open(LOG, errors="replace").read():
        banner = time.time() - t0
    if answered is None and os.path.exists(urlf) and os.path.getmtime(urlf) >= t0:
        url = open(urlf).read().strip()
        try:
            with urllib.request.urlopen(url.split("#")[0], timeout=2) as r:
                if r.status == 200:
                    answered = time.time() - t0
        except Exception:
            pass
    time.sleep(0.05)
res = {"banner_s": round(banner, 2) if banner else None, "console_page_200_s": round(answered, 2) if answered else None,
       "note": "launch via setsid + capped (systemd-run scope) included; this host (aarch64), stand-in services"}
json.dump(res, open(OUT, "w"))
print(res)
