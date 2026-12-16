"""Local speech-to-text with faster-whisper: on the GPU when there is one, else a smaller model on the CPU.

The model is unloaded after each run, so the GPU is free for later stages.
"""
from __future__ import annotations

import ctypes
import gc
import glob
import importlib.util
import os
import time
from dataclasses import dataclass

GPU_MODEL = os.getenv("ASR_MODEL", "large-v3-turbo")
CPU_MODEL = os.getenv("ASR_MODEL_CPU", "small")


def _preload_cuda_libs() -> None:
    """ctranslate2 needs cuBLAS and cuDNN; they come as pip wheels, which are not on the loader path."""
    for pkg in ("nvidia.cublas", "nvidia.cudnn"):
        try:
            spec = importlib.util.find_spec(pkg)
        except ModuleNotFoundError:
            continue
        if not spec or not spec.submodule_search_locations:
            continue
        for lib in sorted(glob.glob(os.path.join(spec.submodule_search_locations[0], "lib", "*.so*"))):
            try:
                ctypes.CDLL(lib, mode=ctypes.RTLD_GLOBAL)
            except OSError:
                pass


@dataclass
class Transcript:
    segments: list[dict]      # {"start", "end", "text"}
    language: str
    device: str
    model: str
    seconds: float


def transcribe(wav_path: str, log=print) -> Transcript:
    _preload_cuda_libs()
    import ctranslate2
    from faster_whisper import WhisperModel

    gpu = ctranslate2.get_cuda_device_count() > 0
    name = GPU_MODEL if gpu else CPU_MODEL
    device, ctype = ("cuda", "float16") if gpu else ("cpu", "int8")
    t0 = time.perf_counter()
    log(f"Loading speech-to-text model {name} on {device}")
    model = WhisperModel(name, device=device, compute_type=ctype)
    try:
        import soundfile as sf

        audio, _ = sf.read(wav_path, dtype="float32")    # 16 kHz mono from ffmpeg; skips PyAV decoding
        segs, info = model.transcribe(audio, beam_size=1, vad_filter=True, condition_on_previous_text=False)
        out = []
        for s in segs:
            text = s.text.strip()
            if text:
                out.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": text})
                if len(out) % 100 == 0:
                    log(f"Transcribed {s.end / 60:.0f} min")
    finally:
        del model
        gc.collect()
    return Transcript(out, info.language, device, name, round(time.perf_counter() - t0, 1))
