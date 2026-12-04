"""Recording helpers (ffmpeg): length, and 16 kHz mono audio for speech-to-text."""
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


def extract_audio(path: str | Path, out_wav: str | Path) -> Path:
    p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000",
                        "-c:a", "pcm_s16le", str(out_wav)], capture_output=True, text=True)
    if p.returncode != 0:
        raise ValueError(f"Could not read audio from the recording: {p.stderr.strip()[-300:]}")
    return Path(out_wav)
