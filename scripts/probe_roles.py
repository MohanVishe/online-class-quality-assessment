"""Role diagnostics: per speaker (pseudonymised) words, teacher-move hits, questions. Numbers only."""
import sys
from collections import Counter
from pathlib import Path

from cqa2 import ingest, roles

for vtt in sorted(Path(sys.argv[1]).rglob("*.vtt")):
    cues = ingest.parse_vtt(vtt.read_text(encoding="utf-8", errors="ignore"))
    r = roles.assign(cues)
    alias = {r.teacher: "T", **{k: f"S{i:02d}" for i, k in enumerate(r.children, 1)},
             **{k: f"M{i:02d}" for i, k in enumerate(r.media, 1)}}
    w, mv, q, n = Counter(), Counter(), Counter(), Counter()
    for c in cues:
        a = alias.get(c.speaker, "?")
        w[a] += len(c.text.split())
        mv[a] += len(roles.TEACHER_MOVES.findall(c.text))
        q[a] += c.text.count("?")
        n[a] += 1
    tot = sum(w.values())
    top = sorted(w, key=lambda s: -w[s])[:4]
    print(vtt.parent.name[:12].ljust(13), " | ".join(
        f"{s}: {w[s] / tot:.0%} w, {mv[s]} mv, {q[s]} q, {w[s] / n[s]:.0f} w/cue" for s in top))
