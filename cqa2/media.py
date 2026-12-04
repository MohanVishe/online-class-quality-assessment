"""Recording helpers. For now only the length, used to check how much of the class the transcript covers."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


def duration_s(path: str | Path) -> float | None:
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json",
                              str(path)], capture_output=True, text=True, timeout=60, check=True).stdout
        return float(json.loads(out)["format"]["duration"])
    except (OSError, subprocess.SubprocessError, KeyError, ValueError):
        return None
