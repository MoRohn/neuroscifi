#!/bin/bash
# The standard install's settings with no service probed: as e1_setup.sh (setup step 12 turns autonomy on).
source "$(dirname "$0")/auto_env.sh"
cd "$AU" && $PY -m neuroscifi.cli setup --without search --without model --without memory --without voice \
  --without vision --json > "$AU/setup.json"; echo "setup exit $?"
