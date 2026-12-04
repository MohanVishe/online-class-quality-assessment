"""Local, CPU-only frame analysis (ported from the earlier class-quality-assessor build). Frames never leave the machine.

Zoom speaker view shows whoever is talking. Each sampled frame is classified as:
  camera  - a person's video fills the frame (teacher or a child)
  share   - screen share (board, browser); the active speaker appears as a thumbnail top-right
  off     - camera-off card (uniform dark grey with a name)
For camera frames and share thumbnails we measure: face present, face brightness, and whether the frame shows
the academy's branded background (white logo on black).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

_FACE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
_FACE_ALT = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml")


@dataclass
class FrameInfo:
    t: float
    kind: str  # camera | share | off | blank
    face: bool
    face_brightness: float | None
    branded: bool
    thumb_face: bool | None = None
    thumb_branded: bool | None = None
    clutter: float | None = None  # share frames: share of the top strip that looks like browser tabs / taskbar
    thumb_brightness: float | None = None  # mean brightness of the face in the speaker thumbnail


def _faces(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
    h = gray.shape[0]
    min_size = (max(24, h // 10), max(24, h // 10))
    eq = cv2.equalizeHist(gray)
    f = _FACE.detectMultiScale(eq, 1.1, 5, minSize=min_size)
    if len(f) == 0:
        f = _FACE_ALT.detectMultiScale(eq, 1.1, 4, minSize=min_size)
    return [tuple(map(int, b)) for b in f]


def _branded(gray: np.ndarray, faces) -> bool:
    """White logo glyphs on a black backdrop, measured outside the face."""
    h, w = gray.shape
    mask = np.ones_like(gray, dtype=bool)
    for x, y, fw, fh in faces:  # remove the person (face box widened down to the shoulders)
        mask[max(0, y - fh // 2): h, max(0, x - fw // 2): min(w, x + fw + fw // 2)] = False
    mask[:, : int(w * 0.04)] = False  # letterbox bars
    mask[:, int(w * 0.96):] = False
    px = gray[mask]
    if px.size < 100:
        return False
    dark = float(np.mean(px < 55))  # the backdrop is near-black or dark grey
    white = float(np.mean(px > 185))  # the logo glyphs
    mid = float(np.mean((px > 70) & (px < 170)))
    return dark > 0.45 and 0.01 < white < 0.35 and mid < 0.35


def _is_off_card(gray: np.ndarray) -> bool:
    med = float(np.median(gray))
    near = float(np.mean(np.abs(gray.astype(np.int16) - med) < 8))
    return med < 70 and near > 0.9


def _ui_score(gray: np.ndarray) -> float:
    """Long straight horizontal/vertical edges: high for screen shares, low for webcam video."""
    edges = cv2.Canny(gray, 60, 160)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=80, minLineLength=gray.shape[1] // 8, maxLineGap=3)
    if lines is None:
        return 0.0
    n = 0
    for x1, y1, x2, y2 in lines[:, 0]:
        if abs(x1 - x2) < 2 or abs(y1 - y2) < 2:
            n += 1
    return float(n)


def _clutter(img: np.ndarray) -> float:
    """Taskbar / many browser tabs at the top or bottom edge: many small distinct colour blobs."""
    h = img.shape[0]
    strips = [img[: int(h * 0.05)], img[int(h * 0.95):]]
    vals = []
    for s in strips:
        hsv = cv2.cvtColor(s, cv2.COLOR_BGR2HSV)
        vals.append(float(np.mean(hsv[..., 1] > 120)))
    return max(vals)


def _thumbnail(gray: np.ndarray) -> tuple[bool, bool, float | None]:
    """During screen share Zoom shows the active speaker as a small tile at the top right.

    Find a face there (upscaled), cut the tile around it, and run the branded-background check on the tile."""
    h, w = gray.shape
    x0 = int(w * 0.72)
    corner = gray[: int(h * 0.30), x0:]
    up = cv2.resize(corner, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    eq = cv2.equalizeHist(up)
    faces = _FACE.detectMultiScale(eq, 1.1, 4, minSize=(30, 30))
    if len(faces) == 0:
        faces = _FACE_ALT.detectMultiScale(eq, 1.1, 3, minSize=(30, 30))
    if len(faces) == 0:
        return False, False, None
    x, y, fw, fh = (int(v / 3) for v in max(faces, key=lambda b: b[2] * b[3]))
    tx0, tx1 = max(0, x - int(1.3 * fw)), min(corner.shape[1], x + fw + int(1.3 * fw))
    ty0, ty1 = max(0, y - int(0.7 * fh)), min(corner.shape[0], y + fh + int(0.9 * fh))
    tile = corner[ty0:ty1, tx0:tx1]
    return True, _branded(tile, [(x - tx0, y - ty0, fw, fh)]), float(corner[y: y + fh, x: x + fw].mean())


def analyse_frame(t: float, path: Path) -> FrameInfo:
    img = cv2.imread(str(path))
    if img is None:
        return FrameInfo(t, "blank", False, None, False)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    if float(gray.std()) < 3:
        return FrameInfo(t, "blank", False, None, False)
    if _is_off_card(gray):
        return FrameInfo(t, "off", False, None, False)
    faces = _faces(gray)
    big = [f for f in faces if f[2] * f[3] > (w * h) * 0.012]
    ui = _ui_score(gray)
    if big and ui < 25:
        x, y, fw, fh = max(big, key=lambda b: b[2] * b[3])
        bright = float(gray[y: y + fh, x: x + fw].mean())
        return FrameInfo(t, "camera", True, bright, _branded(gray, big))
    if ui >= 12:
        face, branded, bright = _thumbnail(gray)
        return FrameInfo(t, "share", False, None, False, face, branded, _clutter(img), bright)
    # camera view without a detectable face (looking away, face out of frame, too dark)
    return FrameInfo(t, "camera", False, None, _branded(gray, []))


def analyse_frames(frames: list[tuple[float, Path]]) -> list[dict]:
    return [asdict(analyse_frame(t, p)) for t, p in frames]
