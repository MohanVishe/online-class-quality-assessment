"""Transcript or recording in, assessment out.

Zoom transcript: parse -> roles -> mask -> factors -> score.
Recording only:  ffmpeg audio -> local speech-to-text -> voice groups as speakers -> the same steps.
"""
from __future__ import annotations

import os
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from . import av, ingest, media, privacy, roles, scoring
from .factors import REGISTRY, ClassContext
from .ingest import Cue


class PrivacyError(RuntimeError):
    """Masking left a roster name in the output; nothing is reported."""


def context_from_cues(cues: list[Cue], media_seconds: float | None = None, log=None) -> tuple[ClassContext, dict]:
    log = log or (lambda *_: None)
    log(f"Finding the teacher and the children among {len({c.speaker for c in cues})} speakers")
    r = roles.assign(cues)
    log(f"Masking names: {len(r.children)} children and the teacher get pseudonyms (Teacher_01, Student_NN); "
        "other names become Name_NN")
    m = privacy.mask(cues, r.teacher, r.children, r.media)
    log("Privacy check: searching the masked text for every real name seen")
    if m.leaks:
        raise PrivacyError(f"Name masking failed its leak check at {len(m.leaks)} caption(s); report withheld.")
    masked = m.cues
    links = roles.link_names(ingest.turns(masked), m.teacher, m.children)
    if links:
        pat = re.compile(r"\b(" + "|".join(links) + r")\b")
        masked = [c.with_(text=pat.sub(lambda x: links[x.group(1)], c.text)) for c in masked]
    duration = max(media_seconds or 0, cues[-1].end)
    ctx = ClassContext(masked, ingest.turns(masked), m.teacher, m.children, duration,
                       ingest.coverage(cues, media_seconds))
    info = {"masking": {**m.stats, "name_slots_linked_to_children": len(links)},
            "roles": {"children": len(r.children), "media_accounts": len(r.media)},
            "leak_scan": "passed (0 roster names in output)"}
    return ctx, info


def build_context(vtt_text: str, media_seconds: float | None = None, log=None) -> tuple[ClassContext, dict]:
    cues = ingest.parse_vtt(vtt_text)
    if log and cues:
        log(f"Reading the Zoom transcript: {len(cues)} captions, {cues[-1].end / 60:.0f} minutes")
    return context_from_cues(cues, media_seconds, log)


def cues_from_recording(path: str | Path, log=print) -> tuple[list[Cue], dict]:
    """Local speech-to-text plus voice grouping. Nothing leaves the machine; temporary audio is deleted."""
    from . import asr, speakers

    work = Path(tempfile.mkdtemp(prefix="ocqa-"))
    try:
        log("Extracting audio")
        wav = media.extract_audio(path, work / "audio.wav")
        tr = asr.transcribe(str(wav), log=log)
        if not tr.segments:
            raise ValueError("No speech found in the recording.")
        log(f"Separating voices in {len(tr.segments)} segments")
        t0 = time.perf_counter()
        who = speakers.label(str(wav), tr.segments)
        cues = [Cue(s["start"], s["end"], w, s["text"]) for s, w in zip(tr.segments, who)]
        info = {"source": "recording (local speech-to-text)", "asr_model": tr.model, "asr_device": tr.device,
                "language": tr.language, "asr_seconds": tr.seconds,
                "voices": len(set(who) - {"Unknown speaker"}),
                "voice_seconds": round(time.perf_counter() - t0, 1)}
        return cues, info
    finally:
        shutil.rmtree(work, ignore_errors=True)


def run_factors(ctx: ClassContext, cfg: dict) -> list:
    results = []
    on = [(k, fc) for k, fc in cfg["factors"].items() if fc.get("enabled", True)]
    for i, (key, fc) in enumerate(on, 1):
        if key not in REGISTRY:
            raise KeyError(f"factors.yaml names an unknown factor: {key}")
        f = REGISTRY[key](fc.get("params"))
        ctx.say(f"Factor {i} of {len(on)}: {f.title}" + (f" ({f.about})" if f.about else ""))
        results.append(f.run(ctx))
    return results


ENGLISH_MIN = 0.9   # English classes: 0.94-0.99. A part-Malayalam class: 0.79 (Zoom captions it as English-like words)


def english_share(cues: list[Cue]) -> float | None:
    """Share of words that are everyday English (wordfreq zipf >= 3). The rules and LLM prompts are English only."""
    from wordfreq import zipf_frequency

    words = [w for c in cues for w in re.findall(r"[^\W\d_]{2,}", c.text.lower())]
    return round(sum(zipf_frequency(w, "en") >= 3.0 for w in words) / len(words), 2) if words else None


def _result(ctx: ClassContext, info: dict, cfg: dict, t0: float, source: dict) -> dict:
    from . import llm

    llm.TRACE.set(uuid.uuid4().hex)   # groups this class's LLM calls into one trace (only if tracing is on)
    results = run_factors(ctx, cfg)
    ctx.say("Combining the factor scores into the class score and label")
    overall = scoring.combine(results, cfg)
    share = english_share(ctx.cues)
    if share is not None and share < ENGLISH_MIN:
        overall["provisional"] = True
        overall["language_note"] = (f"Only {share:.0%} of the words are everyday English. The rules and the LLM "
                                    "prompts read English only, so this label says the tool could not read the "
                                    "class, not that the class was poor.")
    out = {
        "overall": overall,
        "factors": [r.to_dict() for r in results],
        "class": {"minutes": round(ctx.duration_s / 60, 1), "children": len(ctx.children),
                  "captions": len(ctx.cues), "coverage": ctx.coverage},
        "source": source,
        "privacy": info,
        "seconds": round(time.perf_counter() - t0, 2),
    }
    if cfg.get("review_agent", {}).get("enabled", False):
        from . import review

        ctx.say("Second reviewer: the local LLM reads every factor's result and evidence and gives its view")
        out["review"] = review.review(out)
        out["seconds"] = round(time.perf_counter() - t0, 2)
    return out


def _with_av(ctx: ClassContext, recording, av_cache, log) -> None:
    """Video and voice measures, when a recording is given. Optional: without them, those factors say
    "not assessed" and the rest still run."""
    if recording is None:
        return
    try:
        ctx.av = av.analyse(recording, cache_dir=av_cache or os.environ.get("OCQA_AV_CACHE") or None, log=log)
    except (ImportError, OSError, ValueError) as e:
        log(f"Video/voice measures skipped: {e}")


def assess(vtt_text: str, media_seconds: float | None = None, cfg: dict | None = None, recording=None,
           av_cache=None, log=print) -> dict:
    t0 = time.perf_counter()
    cfg = cfg or scoring.load_config()
    if recording is not None and media_seconds is None:
        media_seconds = media.duration_s(recording)
    ctx, info = build_context(vtt_text, media_seconds, log)
    ctx.log = log
    _with_av(ctx, recording, av_cache, log)
    src = "Zoom transcript" + (" + recording (video and voice)" if ctx.av else "")
    return _result(ctx, info, cfg, t0, {"source": src})


def assess_recording(path: str | Path, cfg: dict | None = None, log=print, av_cache=None) -> dict:
    t0 = time.perf_counter()
    cfg = cfg or scoring.load_config()
    cues, src = cues_from_recording(path, log)
    ctx, info = context_from_cues(cues, media.duration_s(path), log)
    ctx.log = log
    _with_av(ctx, path, av_cache, log)
    return _result(ctx, info, cfg, t0, src)
