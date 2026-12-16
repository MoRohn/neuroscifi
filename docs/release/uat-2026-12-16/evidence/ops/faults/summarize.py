"""compact one line per cell moment from matrix jsonl files"""
import json, sys
for fn in sys.argv[1:]:
    for l in open(fn):
        d = json.loads(l); tag = f"{d['service']}/{d['mode']}"
        r = d.get("remark")
        if r:
            print(f"{tag} REMARK {r['code']} {r['s']}s probe_max={r.get('probe_max_s')} kind={r.get('kind')} label={r.get('label')} | {r.get('error') or r.get('said')!s:.110}"
                  + (f" TASK {r['task'].get('status')} {r['task'].get('t_end')}s err={r['task'].get('error')!s:.80}" if r.get('task') else ""))
        q = d.get("question")
        if q:
            print(f"{tag} QUESTION post={q.get('post_code')} {q.get('post_s')}s kind={q.get('kind')} end={q.get('status')} t_end={q.get('t_end')} total={q.get('t_total')} err={q.get('error')!s:.160} said={q.get('post_said')!s:.100} lim0={(q.get('limitations') or [''])[0]!s:.90} trace={q.get('trace')}")
        v = d.get("report")
        if v:
            print(f"{tag} REPORT " + " ".join(f"{k}={x[0]}/{x[1]}s" for k, x in v.items()))
        vo = d.get("voice")
        if vo:
            print(f"{tag} VOICE status={str(vo.get('status'))[:60]} asr={str(vo.get('audio_final'))[:200]} t_reply={vo.get('t_reply')} speech={str(vo.get('speech'))[:200]} text={str(vo.get('text'))[:150]} events={str(vo.get('events'))[:300]}")
        rc = d.get("recovery", {})
        rr, rq = rc.get("remark", {}), rc.get("question", {})
        print(f"{tag} RECOVERY remark={rr.get('code')} {rr.get('s')}s {rr.get('kind')} | question post={rq.get('post_s')}s {rq.get('status')} {rq.get('t_end')}s err={rq.get('error')!s:.60}"
              + (f" | voice={str(rc.get('voice'))[:200]}" if rc.get('voice') else ""))
