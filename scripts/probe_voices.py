"""Per-voice counts for a cached recording run (numbers only). uv run python scripts/probe_voices.py weak_B558"""
import json
import sys
from collections import Counter
from pathlib import Path

from cqa2 import roles
from cqa2.ingest import Cue

d = json.loads((Path("/data/runs/asr_cache") / f"{sys.argv[1]}.json").read_text())
cues = [Cue(**c) for c in d["cues"]]
r = roles.assign(cues)
w, q, mv, n, first = Counter(), Counter(), Counter(), Counter(), {}
for c in cues:
    w[c.speaker] += len(c.text.split())
    q[c.speaker] += c.text.count("?")
    mv[c.speaker] += len(roles.TEACHER_MOVES.findall(c.text))
    n[c.speaker] += 1
    first.setdefault(c.speaker, c.start)
tot = sum(w.values())
for s in sorted(w, key=lambda s: -w[s]):
    tag = "TEACHER" if s == r.teacher else "media" if s in r.media else "child"
    print(f"{s:16s} {tag:7s} {w[s] / tot:5.0%} words {n[s]:4d} segs {q[s]:4d} q {mv[s]:3d} moves "
          f"{w[s] / n[s]:5.1f} w/seg  first at {first[s] / 60:5.1f} min")
