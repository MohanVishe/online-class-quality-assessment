"""Command line: assess one class and print the (masked) report.

uv run python scripts/assess.py --vtt class.vtt [--recording class.mp4] [--json out.json]
uv run python scripts/assess.py --recording class.mp4            # no transcript: local speech-to-text
"""
import argparse
import json
import sys
from pathlib import Path

from cqa2 import media, pipeline, report

ap = argparse.ArgumentParser()
ap.add_argument("--vtt", help="Zoom transcript")
ap.add_argument("--recording", help="class video or audio")
ap.add_argument("--json", help="also write the full result as JSON")
a = ap.parse_args()
if not a.vtt and not a.recording:
    sys.exit("Give --vtt, --recording, or both.")

if a.vtt:
    secs = media.duration_s(a.recording) if a.recording else None
    res = pipeline.assess(Path(a.vtt).read_text(encoding="utf-8", errors="ignore"), secs, recording=a.recording,
                          log=lambda m: print(f"... {m}", file=sys.stderr))
else:
    res = pipeline.assess_recording(a.recording, log=lambda m: print(f"... {m}", file=sys.stderr))
print(report.render(res))
if a.json:
    Path(a.json).write_text(json.dumps(res, indent=1), encoding="utf-8")
