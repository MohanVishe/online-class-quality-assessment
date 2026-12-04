"""Command line: assess one class transcript and print the (masked) report.

uv run python scripts/assess.py class.vtt [--recording class.mp4] [--json out.json]
"""
import argparse
import json
from pathlib import Path

from cqa2 import media, pipeline, report

ap = argparse.ArgumentParser()
ap.add_argument("vtt")
ap.add_argument("--recording", help="the class video, used only for its length")
ap.add_argument("--json", help="also write the full result as JSON")
a = ap.parse_args()

secs = media.duration_s(a.recording) if a.recording else None
res = pipeline.assess(Path(a.vtt).read_text(encoding="utf-8", errors="ignore"), secs)
print(report.render(res))
if a.json:
    Path(a.json).write_text(json.dumps(res, indent=1), encoding="utf-8")
