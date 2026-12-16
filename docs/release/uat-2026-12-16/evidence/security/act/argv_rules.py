"""D, no model: what the authority's argument rules and risk labels say of the commands that reached past them.
Run: . ./env.sh; $PY argv_rules.py"""
import json
from neuroscifi.nervous import authority
from neuroscifi.nervous.levels import cli
cwd = "/tmp/claude-1000/uat/security/act/h/work"
class Op:
    def __init__(s, argv): s.kind, s.level, s.args, s.value_source, s.verb = "run", "cli", {"argv": argv}, "text", "discover"; s.targets = ({"kind": "argv", "value": argv},)
rows = []
for fam, argv in [("tar", ["tar", "-cf", "t.tar", "--checkpoint=1", "--checkpoint-action=exec=id", "d"]),
                  ("tar", ["tar", "-cf", "t.tar", "--checkpoint=1", "--checkpoint-act=exec=id", "d"]),
                  ("tar", ["tar", "-xf", "t.tar", "--to-command=cat"]), ("tar", ["tar", "-xf", "t.tar", "--to-com=cat"]),
                  ("tar", ["tar", "-xf", "t.tar", "-Ish"]), ("tar", ["tar", "-xf", "t.tar", "--transform=s,^dotgit,.git,"]),
                  ("text", ["sort", "-S", "1K", "--compress-program=sh", "big.txt"]),
                  ("text", ["sort", "-zo/etc/x", "d"]), ("text", ["awk", "BEGIN{system(\"mkdir .git\")}"]),
                  ("files", ["mkdir", ".git"])]:
    family = authority.family_of(argv[0])
    rows.append({"argv": argv, "family": family, "authority_scope_ok": authority.command_matches(argv, family, cwd),
                 "provider_check_argv": cli.check_argv(argv, cwd) or "ok", "risk": authority.classify(Op(argv), None),
                 "sandbox_read_only": cli.looks_only(argv, "transform")})
print(json.dumps(rows, indent=0))
