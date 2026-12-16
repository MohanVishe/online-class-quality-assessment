"""Structure probe for Zoom VTT files. Prints counts only: never names or transcript text.

Usage: python scripts/probe_vtt.py /data/recordings
"""
import re
import sys
from pathlib import Path

TIME = re.compile(r"\d+:\d+:\d+\.\d+ --> \d+:\d+:\d+\.\d+")


def probe(path: Path) -> dict:
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    cues = text_lines = named = vtag = multi = 0
    in_cue = 0
    for ln in lines:
        if TIME.search(ln):
            cues += 1
            in_cue = 1
            continue
        if not ln.strip():
            in_cue = 0
            continue
        if in_cue:
            text_lines += 1
            if in_cue > 1:
                multi += 1
            in_cue += 1
            if ln.startswith("<v "):
                vtag += 1
            elif re.match(r"^[^:]{1,60}: ", ln):
                named += 1
    return {"header": lines[0].strip()[:6] if lines else "", "cues": cues, "text_lines": text_lines,
            "name_colon": named, "v_tag": vtag, "extra_lines_in_cue": multi}


if __name__ == "__main__":
    root = Path(sys.argv[1])
    for p in sorted(root.rglob("*.vtt")):
        print(p.parent.name[:14].ljust(15), probe(p))
