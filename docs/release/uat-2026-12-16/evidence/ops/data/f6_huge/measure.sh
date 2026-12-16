# usage: bash measure.sh NAME   (individual on Pocket 27650 / setup 27651 / console 27652; one at a time)
E=$(dirname $(readlink -f $0)); export CPORT=27652; . $E/ctl.sh $1
D=$HOME/.local/share/neuroscifi; O=$E/m_$1; mkdir -p $O; rm -f $D/individual.console.url
echo "db bytes: $(stat -c %s $D/individual.sqlite)" > $O/summary.txt
t0=$(date +%s.%N)
(CAP=2G setsid /home/rohn/neuroscifi/.omc/bin/capped $PY -m neuroscifi.cli start --no-browser > $UATI/start.log 2>&1 &)
for i in $(seq 1200); do sleep 0.1; [ -s $D/individual.console.url ] && curl -s -o /dev/null -m 2 127.0.0.1:$CPORT/ && break; done
t1=$(date +%s.%N); echo "start_to_console_answering_s: $(awk "BEGIN{print $t1 - $t0}")" >> $O/summary.txt
for i in $(seq 600); do curl -s -k -o /dev/null -m 2 https://127.0.0.1:27650/ && break; sleep 0.1; done
t2=$(date +%s.%N); echo "start_to_pocket_answering_s: $(awk "BEGIN{print $t2 - $t0}")" >> $O/summary.txt
npids > $O/pids.txt
CP=$(awk '/ console /{print $1}' $O/pids.txt | head -1)
cd /tmp/claude-1000/s/310668694944/scratchpad
CAP=2G /home/rohn/neuroscifi/.omc/bin/capped $PY -I $E/measure.py $CPORT $D $CP $O/latency.json 20 > $O/measure.log 2>&1
for p in $(awk '{print $1}' $O/pids.txt); do echo "$p $(grep VmRSS /proc/$p/status 2>/dev/null | awk '{print $2/1024 " MB"}') $(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | cut -c1-70)"; done > $O/rss_end.txt
grep -E -i "error|traceback" $UATI/start.log | head -5 > $O/start_errors.txt
t3=$(date +%s.%N); nstop; t4=$(date +%s.%N); echo "stop_s: $(awk "BEGIN{print $t4 - $t3}")" >> $O/summary.txt
t5=$(date +%s.%N); CAP=2G /home/rohn/neuroscifi/.omc/bin/capped $PY -m neuroscifi.cli doctor --db $D/individual.sqlite > $O/doctor.txt 2>&1; rc=$?
t6=$(date +%s.%N); echo "doctor_db_s: $(awk "BEGIN{print $t6 - $t5}") rc=$rc" >> $O/summary.txt
CAP=2G /home/rohn/neuroscifi/.omc/bin/capped $PY -m neuroscifi.cli checkpoint create --db $D/individual.sqlite --policy fast > $O/checkpoint.txt 2>&1; rc=$?
t7=$(date +%s.%N); echo "checkpoint_fast_s: $(awk "BEGIN{print $t7 - $t6}") rc=$rc" >> $O/summary.txt
du -sh $D/individual.checkpoints 2>/dev/null >> $O/summary.txt
cat $O/summary.txt
