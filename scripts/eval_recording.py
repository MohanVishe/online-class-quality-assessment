"""Recording-only path vs Zoom transcript, on labelled classes. Prints numbers only.

uv run python scripts/eval_recording.py [class ids...]     e.g. good_B435 weak_B558 (default: all)

Raw speech-to-text output is cached in /data/runs/asr_cache (local, unmasked, never committed or displayed), so
reruns skip the GPU step. Reports: teacher agreement with Zoom's speaker names, factor scores both ways, timing,
peak GPU memory.
"""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

from run_eval import FOLDER_GOLD, LABELS, classes

from cqa2 import ingest, media, pipeline, roles, scoring
from cqa2.ingest import Cue

CACHE = Path("/data/runs/asr_cache")
OUT = Path("/data/runs/eval_recording")


class GpuPeak(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.peak, self.stop = 0, False

    def run(self):
        while not self.stop:
            try:
                mb = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                        capture_output=True, text=True).stdout.split()[0])
                self.peak = max(self.peak, mb)
            except (OSError, ValueError, IndexError):
                pass
            time.sleep(1)


def recording_cues(cid: str, mp4: Path) -> tuple[list[Cue], dict]:
    f = CACHE / f"{cid}.json"
    if f.exists():
        d = json.loads(f.read_text())
        return [Cue(**c) for c in d["cues"]], d["info"]
    cues, info = pipeline.cues_from_recording(mp4, log=lambda m: None)
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"cues": [c.__dict__ for c in cues], "info": info}))
    return cues, info


def teacher_agreement(asr: list[Cue], vtt: list[Cue]) -> tuple[float, float]:
    """Share of recording segments whose teacher/not-teacher label matches Zoom's at the same moment."""
    rv, ra = roles.assign(vtt), roles.assign(asr)
    starts = [c.start for c in vtt]
    hit = n = t_share = 0
    import bisect
    for c in asr:
        mid = (c.start + c.end) / 2
        i = bisect.bisect_right(starts, mid) - 1
        if i < 0 or vtt[i].end + 1 < mid:
            continue
        n += 1
        hit += (c.speaker == ra.teacher) == (vtt[i].speaker == rv.teacher)
        t_share += c.speaker == ra.teacher
    return (round(hit / n, 2) if n else float("nan")), (round(t_share / n, 2) if n else float("nan"))


def main():
    want = set(sys.argv[1:])
    cfg = scoring.load_config()
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"{'class':20s} {'gold':9s} {'min':>4s} {'asr_s':>6s} {'gpuMB':>6s} {'voices':>6s} {'agree':>5s} "
          f"{'factor scores: zoom vtt -> recording only'}")
    for cid, gold, vtt_path, mp4 in classes(Path("/data/recordings")):
        if (want and cid not in want) or not mp4:
            continue
        mon = GpuPeak()
        mon.start()
        cues, info = recording_cues(cid, mp4)
        mon.stop = True
        secs = media.duration_s(mp4)
        vtt_cues = ingest.parse_vtt(vtt_path.read_text(encoding="utf-8", errors="ignore"))
        agree, _ = teacher_agreement(cues, vtt_cues)
        r_rec = pipeline._result(*pipeline.context_from_cues(cues, secs), cfg, time.perf_counter(), info)
        r_vtt = pipeline.assess(vtt_path.read_text(encoding="utf-8", errors="ignore"), secs, cfg)
        (OUT / f"{cid}.json").write_text(json.dumps(r_rec, indent=1))
        sc = " ".join(f"{a['key'][:5]} {a['score'] if a['score'] is not None else '-'}->"
                      f"{b['score'] if b['score'] is not None else '-'}"
                      for a, b in zip(r_vtt["factors"], r_rec["factors"]))
        print(f"{cid:20s} {LABELS[gold] if gold is not None else '-':9s} {secs / 60:4.0f} "
              f"{info.get('asr_seconds', 0):6.0f} {mon.peak or '-':>6} {info.get('voices', 0):6d} {agree:5.2f} "
              f"{sc}  total {r_vtt['overall']['score']}->{r_rec['overall']['score']}")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    _ = FOLDER_GOLD
    main()
