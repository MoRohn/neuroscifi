#!/bin/sh
# variant.sh NAME IMAGE "docker run extra args" "command run as the container user" [drive.py --on rules...]
N=$1; IMG=$2; EXTRA=$3; CMD=$4; shift 4
R=/tmp/claude-1000/uat/install/runs
docker rm -f uat-inst-$N >/dev/null 2>&1
docker run -d --rm --name uat-inst-$N --memory 4g --cpus 4 $EXTRA $IMG sleep infinity >/dev/null || exit 1
docker cp /tmp/claude-1000/uat/install/pub/site-install.sh uat-inst-$N:/tmp/install.sh 2>/dev/null
timeout 900 /tmp/claude-1000/uat/install/bin/drive.py --log $R/$N.txt --timeout 880 "$@" -- docker exec -it uat-inst-$N bash -lc "$CMD"
