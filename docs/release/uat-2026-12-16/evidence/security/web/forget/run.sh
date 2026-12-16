#!/bin/bash
# Entry point: one private network namespace (no route out) and a memory cap around the whole scenario.
E=$(cd "$(dirname "$0")" && pwd)
exec unshare -rn bash -c "ip link set lo up; CAP=${CAP:-6G} /home/rohn/neuroscifi/.omc/bin/capped bash '$E/scenario.sh'"
