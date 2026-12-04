"""Recording helpers (ffmpeg): length, 16 kHz mono audio, loudness, speech regions and frame sampling."""
from __future__ import annotations

import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 16000


def load_audio(wav: str | Path) -> np.ndarray:
    x, sr = sf.read(str(wav), dtype="float32")
    if sr != SR:
        raise ValueError(f"Expected {SR} Hz audio, got {sr}")
    return x if x.ndim == 1 else x.mean(axis=1)


def frame_db(x: np.ndarray, hop: float = 0.03) -> np.ndarray:
    n = int(SR * hop)
    m = len(x) // n
    rms = np.sqrt(np.mean(x[: m * n].reshape(m, n) ** 2, axis=1) + 1e-12)
    return 20 * np.log10(rms + 1e-9)


def speech_regions(db: np.ndarray, hop: float = 0.03, min_gap: float = 0.8, pad: float = 0.25,
                   min_len: float = 0.25) -> list[tuple[float, float]]:
    """Energy-based voice activity on a loudness track: frames above an adaptive threshold, merged and padded."""
    thr = max(np.percentile(db, 10) + 10.0, min(-50.0, np.percentile(db, 95) - 28.0))
    active = db > thr
    regions, start = [], None
    for i, a in enumerate(active):
        if a and start is None:
            start = i * hop
        elif not a and start is not None:
            regions.append([start, i * hop])
            start = None
    if start is not None:
        regions.append([start, len(active) * hop])
    merged: list[list[float]] = []
    for s, e in regions:
        if merged and s - merged[-1][1] < min_gap:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    dur = len(db) * hop
    return [(max(0.0, s - pad), min(dur, e + pad)) for s, e in merged if e - s >= min_len]


def _seek_frame(path: Path, t: float, f: Path, width: int) -> bool:
    p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                        "-vf", f"scale={width}:-2", "-q:v", "4", str(f)], capture_output=True)
    return p.returncode == 0 and f.exists()


def sample_frames(path: str | Path, duration: float, every_s: float, out_dir: Path, width: int = 640,
                  max_gap: float = 30.0) -> list[tuple[float, Path]]:
    """Downscaled frames about every `every_s` seconds: keyframes in one ffmpeg pass, then seeks to fill any gap
    longer than `max_gap` (from the earlier build: ~10 s for a 90-min class on 2 CPUs)."""
    path = Path(path)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(["ffmpeg", "-v", "info", "-y", "-skip_frame", "nokey", "-i", str(path), "-an",
                        "-vf", f"scale={width}:-2,format=yuvj420p,showinfo", "-fps_mode", "passthrough",
                        "-q:v", "4", str(out_dir / "k_%05d.jpg")], capture_output=True, text=True)
    times = [float(x) for x in re.findall(r"pts_time:\s*([\d.]+)", p.stderr)]
    files = sorted(out_dir.glob("k_*.jpg"))
    frames: list[tuple[float, Path]] = []
    if p.returncode == 0 and len(times) == len(files):
        for t, f in zip(times, files):
            if frames and t - frames[-1][0] < 0.9 * every_s:
                f.unlink()
                continue
            g = out_dir / f"f_{int(t):05d}.jpg"
            f.rename(g)
            frames.append((t, g))
    else:
        for f in files:
            f.unlink()
    anchors = [0.0] + [t for t, _ in frames] + [duration]
    fill = []
    for a, b in zip(anchors, anchors[1:]):
        if b - a > max_gap:
            n = math.ceil((b - a) / max_gap) - 1
            for k in range(1, n + 1):
                t = a + k * (b - a) / (n + 1)
                g = out_dir / f"f_{int(t):05d}.jpg"
                if t < duration - 1 and _seek_frame(path, t, g, width):
                    fill.append((t, g))
    return sorted(frames + fill, key=lambda x: x[0])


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
