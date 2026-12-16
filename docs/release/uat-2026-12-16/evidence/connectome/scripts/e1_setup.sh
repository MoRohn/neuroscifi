#!/bin/bash
# E1 (D): what a fresh `nsf setup` writes, with no service started or probed (no model server contacted).
source "$(dirname "$0")/e1_env.sh"
cd "$E1" && $PY -m neuroscifi.cli setup --without search --without model --without memory --without voice \
  --without vision --json > "$E1/setup.json"
DB=$XDG_DATA_HOME/neuroscifi/individual.sqlite
$PY - "$DB" > "$(dirname "$0")/../raw/e1_setup_meta.json" <<'PY'
import sqlite3, json, sys
db = sqlite3.connect(sys.argv[1])
print(json.dumps({k: json.loads(v) for k, v in db.execute("select key,value from meta")}, indent=1, sort_keys=True))
PY
