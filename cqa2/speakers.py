"""Who spoke each transcript segment, from the voice alone (CAM++ speaker embeddings via sherpa-onnx, CPU).

Used only for recordings without a Zoom transcript. Each segment gets a voice embedding; voices are grouped by
repeatedly taking the densest group of similar segments. Groups are named Voice 01, Voice 02, ... by amount of
speech. Who is the teacher is then decided by the same rules as for Zoom transcripts (roles.py).

Children's voices are similar to one another, so two children may share one voice group. Counts per child are
less reliable than from a Zoom transcript; the teacher's voice is the dependable part.
"""
from __future__ import annotations

import os
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
             "3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx")
# Kept next to the Hugging Face cache (a persistent volume in the dev container).
MODEL_PATH = Path(os.getenv("SPEAKER_MODEL", Path.home() / ".cache" / "huggingface" / "ocqa" / "campplus_en.onnx"))
SR = 16000
_extractor = None


def _get_extractor():
    global _extractor
    if _extractor is None:
        import sherpa_onnx

        if not MODEL_PATH.exists():
            MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = MODEL_PATH.with_suffix(".part")
            urllib.request.urlretrieve(MODEL_URL, tmp)
            tmp.rename(MODEL_PATH)
        cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(MODEL_PATH),
                                                          num_threads=max(1, (os.cpu_count() or 2) // 2))
        _extractor = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)
    return _extractor


def _embed(x: np.ndarray) -> np.ndarray:
    ex = _get_extractor()
    st = ex.create_stream()
    st.accept_waveform(SR, x.astype(np.float32))
    st.input_finished()
    v = np.array(ex.compute(st), dtype=np.float32)
    return v / (np.linalg.norm(v) + 1e-9)


def _groups(E: np.ndarray, threshold: float, max_voices: int, min_size: int) -> list[np.ndarray]:
    """Densest group of mutually similar embeddings, refined around its centroid; repeat on what is left."""
    left = np.arange(len(E))
    cents = []
    while len(left) >= min_size and len(cents) < max_voices:
        S = E[left] @ E[left].T
        seed = int(np.argmax((S > threshold).sum(axis=1)))
        members = S[seed] > threshold
        if members.sum() < min_size:
            break
        for _ in range(5):
            c = E[left[members]].mean(axis=0)
            c /= np.linalg.norm(c) + 1e-9
            members = E[left] @ c > threshold
        cents.append(c)
        left = left[~members]
    return cents


def label(wav_path: str, segments: list[dict], threshold: float = 0.5, assign_min: float = 0.35,
          max_voices: int = 8, min_size: int = 3) -> list[str]:
    x, sr = sf.read(wav_path, dtype="float32")
    assert sr == SR, "audio must be 16 kHz mono"
    x = x if x.ndim == 1 else x.mean(axis=1)
    idx, embs = [], []
    for i, s in enumerate(segments):
        a, b = s["start"], s["end"]
        if b - a < 0.8:
            continue
        mid = (a + b) / 2
        a, b = max(a, mid - 4), min(b, mid + 4)          # at most 8 s from the middle of the segment
        idx.append(i)
        embs.append(_embed(x[int(a * SR): int(b * SR)]))
    names = ["Unknown speaker"] * len(segments)
    if len(embs) < min_size:
        return ["Voice 01"] * len(segments)
    E = np.stack(embs)
    cents = _groups(E, threshold, max_voices, min_size)
    if not cents:
        return ["Voice 01"] * len(segments)
    C = np.stack(cents)
    sims = E @ C.T
    best = sims.argmax(axis=1)
    ok = sims.max(axis=1) >= assign_min
    speech = np.zeros(len(C))
    for k, i in enumerate(idx):
        if ok[k]:
            speech[best[k]] += segments[i]["end"] - segments[i]["start"]
    order = {g: r for r, g in enumerate(np.argsort(-speech), 1)}
    for k, i in enumerate(idx):
        if ok[k]:
            names[i] = f"Voice {order[best[k]]:02d}"
    # Short segments too brief for an embedding: same voice as the nearest labelled neighbour in time.
    for i, n in enumerate(names):
        if n == "Unknown speaker":
            near = min((j for j in range(len(names)) if names[j] != "Unknown speaker"),
                       key=lambda j: abs(segments[j]["start"] - segments[i]["start"]), default=None)
            if near is not None and abs(segments[near]["start"] - segments[i]["start"]) < 3:
                names[i] = names[near]
    return names
