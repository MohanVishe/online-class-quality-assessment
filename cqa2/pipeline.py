"""Transcript in, assessment out: parse -> roles -> mask -> factors -> score."""
from __future__ import annotations

import re
import time

from . import ingest, privacy, roles, scoring
from .factors import REGISTRY, ClassContext


class PrivacyError(RuntimeError):
    """Masking left a roster name in the output; nothing is reported."""


def build_context(vtt_text: str, media_seconds: float | None = None) -> tuple[ClassContext, dict]:
    cues = ingest.parse_vtt(vtt_text)
    r = roles.assign(cues)
    m = privacy.mask(cues, r.teacher, r.children, r.media)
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


def assess(vtt_text: str, media_seconds: float | None = None, cfg: dict | None = None) -> dict:
    t0 = time.perf_counter()
    cfg = cfg or scoring.load_config()
    ctx, privacy_info = build_context(vtt_text, media_seconds)
    results = []
    for key, fc in cfg["factors"].items():
        if not fc.get("enabled", True):
            continue
        if key not in REGISTRY:
            raise KeyError(f"factors.yaml names an unknown factor: {key}")
        results.append(REGISTRY[key](fc.get("params")).run(ctx))
    overall = scoring.combine(results, cfg)
    return {
        "overall": overall,
        "factors": [r.to_dict() for r in results],
        "class": {"minutes": round(ctx.duration_s / 60, 1), "children": len(ctx.children),
                  "captions": len(ctx.cues), "coverage": ctx.coverage},
        "privacy": privacy_info,
        "seconds": round(time.perf_counter() - t0, 2),
    }
