cd /tmp/claude-1000/uat/ops/data; . ./ctl.sh data1
S=$1; D=$HOME/.local/share/neuroscifi; DB=$D/individual.sqlite
rm -rf $HOME; cp -a $UATI/home.good $HOME; rm -f $D/restored.sqlite
case $S in truncate) truncate -s 1000000 $DB ;; deldb) rm -f $DB $DB-wal $DB-shm ;; esac
echo "== checkpoint list"; nsf checkpoint list 2>&1 | head -c 300; echo
echo "== checkpoint restore 2"; nsf checkpoint restore 2 $D/restored.sqlite 2>&1 | head -c 400; echo
ls $D/individual.checkpoints/
A=$(ls $D/individual.checkpoints/*.nsfa | tail -1)
echo "== archive unpack $A"; nsf archive unpack $A $D/restored.sqlite 2>&1 | head -c 600; echo
$PY -I snap.py $D/restored.sqlite > s_unpack_$S.json
echo "== vs expected (core)"; python3 cmp.py s_live_after_forget.json s_unpack_$S.json belief_revisions,web_knowledge,web_tasks,evidence,dialogue_turns,epochs,_integrity
for w in quartzbanana plumtangerine forgetmeLATER forgetmeQUEST cam-b; do echo "$w in restored: $(grep -c -a $w $D/restored.sqlite)"; done
