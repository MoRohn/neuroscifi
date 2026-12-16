"""Query OSV (api.osv.dev/v1/querybatch) for every package@version in an npm package-lock.json; sends name+version only.
Prints JSON: {"lock": path, "packages": N, "vulnerable": [{"name","version","ids":[...]}]}."""
import json, sys, urllib.request

lock = json.load(open(sys.argv[1]))
pkgs = sorted({(p.split("node_modules/")[-1], v["version"]) for p, v in lock.get("packages", {}).items()
               if p and "version" in v})
vuln = []
for i in range(0, len(pkgs), 500):
    chunk = pkgs[i:i + 500]
    body = json.dumps({"queries": [{"package": {"name": n, "ecosystem": "npm"}, "version": ver} for n, ver in chunk]})
    req = urllib.request.Request("https://api.osv.dev/v1/querybatch", body.encode(), {"Content-Type": "application/json"})
    res = json.load(urllib.request.urlopen(req, timeout=60))["results"]
    for (n, ver), r in zip(chunk, res):
        if r.get("vulns"):
            vuln.append({"name": n, "version": ver, "ids": [x["id"] for x in r["vulns"]]})
print(json.dumps({"lock": sys.argv[1].split("/uat/")[-1], "packages": len(pkgs),
                  "all": [f"{n}@{v}" for n, v in pkgs], "vulnerable": vuln}, indent=1))
