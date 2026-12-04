"""What the video and voice factors measure from a recording, computed once per recording, locally, on the CPU.

- frames: every ~20 s, classified as camera / screen share / camera-off card (see vision.py), with face, face
  brightness and branded-background checks. Zoom speaker view shows whoever is talking, so a frame taken while
  the teacher speaks shows the teacher.
- pitch track (Praat, via parselmouth) and loudness track over the whole recording.
- speech regions (energy-based), for long silences.

Only numbers are kept (optionally cached on disk, never in git): no images, no audio, no words.
"""
from __future__ import annotations

import json
import shutil
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import media

PITCH_STEP = 0.02
DB_HOP = 0.03


@dataclass
class AV:
    duration_s: float
    frames: list[dict]                 # vision.FrameInfo as dicts, "t" in seconds
    regions: list[tuple[float, float]]  # speech regions in seconds
    pitch: np.ndarray = field(repr=False)  # Hz per PITCH_STEP, 0 = unvoiced
    db: np.ndarray = field(repr=False)     # loudness per DB_HOP
    seconds: float = 0.0

    def spans_mask(self, spans: list[tuple[float, float]], step: float, n: int) -> np.ndarray:
        m = np.zeros(n, dtype=bool)
        for s, e in spans:
            m[int(s / step): int(e / step) + 1] = True
        return m


def _pitch_track(x: np.ndarray, chunk_s: float = 60.0) -> np.ndarray:
    import parselmouth

    out = []
    n = int(chunk_s * media.SR)
    for i in range(0, len(x), n):
        piece = x[i: i + n].astype(np.float64)
        steps = int(round(len(piece) / media.SR / PITCH_STEP))
        if piece.size < media.SR // 2:
            out.append(np.zeros(steps))
            continue
        p = parselmouth.Sound(piece, sampling_frequency=media.SR).to_pitch(time_step=PITCH_STEP, pitch_floor=75,
                                                                          pitch_ceiling=500)
        f = p.selected_array["frequency"]
        t0 = int(round(p.xs()[0] / PITCH_STEP)) if len(f) else 0   # Praat starts its frames half a window in
        track = np.zeros(steps)
        track[t0: t0 + len(f)] = f[: max(0, steps - t0)]
        out.append(track)
    return np.concatenate(out) if out else np.zeros(0)


def _key(path: Path) -> str:
    st = path.stat()
    return f"v2_{path.stem[:40].replace(' ', '_')}_{st.st_size}"   # v2: thumbnail face brightness


def analyse(path: str | Path, cache_dir: str | Path | None = None, every_s: float = 20.0, log=print) -> AV:
    from . import vision

    path = Path(path)
    cache = Path(cache_dir) / _key(path) if cache_dir else None
    if cache and cache.with_suffix(".npz").exists():
        z = np.load(cache.with_suffix(".npz"))
        meta = json.loads(cache.with_suffix(".json").read_text())
        return AV(meta["duration_s"], meta["frames"], [tuple(r) for r in meta["regions"]], z["pitch"], z["db"],
                  meta["seconds"])
    t0 = time.perf_counter()
    work = Path(tempfile.mkdtemp(prefix="ocqa-av-"))
    try:
        duration = media.duration_s(path) or 0.0
        log("Reading the audio for voice and silence measures")
        x = media.load_audio(media.extract_audio(path, work / "a.wav"))
        db = media.frame_db(x, DB_HOP)
        regions = media.speech_regions(db, DB_HOP)
        pitch = _pitch_track(x)
        del x
        log("Sampling video frames (camera, face, background, light)")
        frames = [asdict(vision.analyse_frame(t, f)) for t, f in media.sample_frames(path, duration, every_s,
                                                                                         work / "frames")]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    av = AV(duration, frames, regions, pitch.astype(np.float32), db.astype(np.float32),
            round(time.perf_counter() - t0, 1))
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cache.with_suffix(".npz"), pitch=av.pitch, db=av.db)
        cache.with_suffix(".json").write_text(json.dumps({"duration_s": duration, "frames": frames,
                                                          "regions": regions, "seconds": av.seconds}))
    return av


def teacher_spans(ctx) -> list[tuple[float, float]]:
    return [(c.start, c.end) for c in ctx.cues if c.speaker == ctx.teacher]


def speaking(t: float, spans: list[tuple[float, float]], slack: float = 1.0) -> bool:
    return any(s - slack <= t <= e + slack for s, e in spans)
