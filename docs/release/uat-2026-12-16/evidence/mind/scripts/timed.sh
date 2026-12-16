# timed run with vLLM queue state recorded at start, every 5 s during, and at the end (read-only GET /metrics)
. /tmp/claude-1000/uat/mind/env.sh; S=$(cd "$(dirname "$0")" && pwd); R=$S/../raw
m(){ echo "{\"t\":$(date +%s),\"when\":\"$1\",\"run\":\"$2\",\"metrics\":\"$(curl -s -m5 http://127.0.0.1:8811/metrics | grep -E '^vllm:num_requests_(running|waiting)\{' | sed 's/{.*}//' | tr '\n' ';')\"}" >> $R/perf_metrics.jsonl; }
m start $1
( while true; do sleep 5; m during $1; done ) & SAMP=$!
$PY $S/run_perf.py $1; m end $1; kill $SAMP
pkill -f "ind_p.sqlite"; pkill -f "pocket_p.db"; true
