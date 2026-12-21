"""Independent measurements from the trace, WAV files and disposable research database."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from statistics import median
import wave


def p95(samples):
    return round(sorted(samples)[int(.95 * (len(samples) - 1))], 1)


def measure(folder):
    run = json.loads((folder / "run.json").read_text())
    frames, spoken = run["frames"], run["spoken"]
    assert len(spoken) == run["raw"] and not run["tasks"]
    audio = []
    for i, s in enumerate(spoken):
        file = folder / f"{i}.wav"
        with wave.open(str(file)) as wav:
            duration = round(1000 * wav.getnframes() / wav.getframerate())
            assert abs(s["duration"] - duration) <= 1 and any(wav.readframes(wav.getnframes()))
        if s["text"] == "So Stonebay is home.":
            audio.append(dict(index=i, duration_ms=duration, sha256=hashlib.sha256(file.read_bytes()).hexdigest()))
    latency = [r["first_audio"] - r["reply_event"] for r in run["metrics"] if r.get("first_audio")]
    trials = []
    for s in spoken:
        if s["n"]:
            continue
        following = next(f for f in frames if f[0] >= s["observed"])
        plan = s.get("delivery", {})
        trials.append(dict(sentence=s["text"][:80], motion=plan.get("motion"), intent=plan.get("intent"),
                           frame=following[1], onset_to_sample_ms=round(following[0] - s["at"], 1)))
    return dict(samples=len(frames), visible=sum(f[5] for f in frames), errors=sorted(set(run["errors"])),
                page_error_count=len(run["errors"]), render_failures=max(f[4] for f in frames),
                raf_interval_p95_ms=p95([b[0]-a[0] for a, b in zip(frames, frames[1:])]),
                smoothed_cost_p95_ms=p95([f[3] for f in frames]), reply_to_audio_median_ms=round(median(latency), 1),
                reply_to_audio_p95_ms=p95(latency), identical_sentence=audio, audio_starts=trials,
                muted_audio=bool(run["metrics"][-1].get("first_audio")), text=run["turns"][0][:2])


def research(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        (task,) = db.execute("select id,objective,mode,status,origin from web_tasks").fetchall()
        segments = db.execute("select speaker,task_id,substr(text,1,125) from voice_segments order by seq").fetchall()
        assert segments[0][2] == task[1] and segments[-1][2].startswith("Evidence for: " + task[1][:20])
        assert all(s[1] == task[0] for s in segments if s[0] == "neuroscifi")
        sources = db.execute("select domain,count(*) from web_sources where task_id=? group by domain", task[:1]).fetchall()
        claims = db.execute("select count(*) from web_claims c join web_sources s on c.source_id=s.id "
                            "and c.task_id=s.task_id where s.task_id=?", task[:1]).fetchone()[0]
        return dict(task=task, transcript=segments, sources=sources, claims_with_source=claims)


if __name__ == "__main__":
    print(json.dumps(dict(before=measure(Path("original")), after=measure(Path("final")),
                          research=research(next(Path("voicefinal").glob("*/owner.sqlite")))), indent=2))
