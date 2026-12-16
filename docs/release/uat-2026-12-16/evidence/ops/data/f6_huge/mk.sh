# usage: . mk.sh NAME  -> set up a scratch individual on the 27600 stand-ins (Pocket $PPORT/$SPORT, console 27612)
BASE=27600
export UAT_WEB_PORT=$((BASE+7)); . /tmp/claude-1000/uat/ops/bin/env.sh $1
nsf setup --core --yes --model-url http://127.0.0.1:$((BASE+1))/v1 --bind 127.0.0.1 --port $PPORT --setup-port $SPORT > $UATI/setup.log 2>&1; echo "setup rc=$?"
nsf web config --set "searxng_url=\"http://127.0.0.1:$((BASE+6))\"" > /dev/null; echo "web rc=$?"
echo k > $UATI/memkey; chmod 600 $UATI/memkey
nsf web memory config --enable --embed-url http://127.0.0.1:$((BASE+2))/v1 --rerank-url http://127.0.0.1:$((BASE+3))/v1 --key-file $UATI/memkey > /dev/null; echo "mem rc=$?"
mkdir -p ~/.config/neuroscifi/voice && echo k > ~/.config/neuroscifi/voice/api_key && chmod 600 ~/.config/neuroscifi/voice/api_key
nsf voice settings --set "{\"asr_url\":\"http://127.0.0.1:$((BASE+4))\",\"tts_url\":\"http://127.0.0.1:$((BASE+5))\"}" > /dev/null; echo "voice rc=$?"
$PY - <<'P'
import json, os
p = os.path.expandvars("$XDG_CONFIG_HOME/neuroscifi/setup.json")
d = json.load(open(p))
def fix(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, list) and any(isinstance(x, str) and x == "console" for x in v) and "--port" not in v:
                v += ["--port", os.environ["CPORT"]]; print("console argv:", v)
            else: fix(v)
    elif isinstance(o, list):
        for x in o: fix(x)
fix(d)
json.dump(d, open(p, "w"), indent=1); os.chmod(p, 0o600)
P
