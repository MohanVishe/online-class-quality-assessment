"""Read a Zoom WebVTT transcript into cues and merge them into speaker turns."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

TIME = re.compile(r"(\d+):(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(\d+):(\d{2}):(\d{2})[.,](\d{3})")
VTAG = re.compile(r"^<v(?:\.[^ >]*)?\s+([^>]+)>(.*?)(?:</v>)?$")
NAME_COLON = re.compile(r"^([^:]{1,60}):\s+(.*)$")
UNKNOWN = "Unknown speaker"


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    speaker: str
    text: str

    def with_(self, **kw) -> "Cue":
        return replace(self, **kw)


def _secs(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def parse_vtt(text: str) -> list[Cue]:
    """Parse WebVTT. Speaker comes from Zoom's 'Name: text' line or a <v Name> tag."""
    text = text.lstrip("﻿")
    if not text.lstrip().startswith("WEBVTT"):
        raise ValueError("Not a WebVTT file: it must start with 'WEBVTT'.")
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        idx = next((i for i, ln in enumerate(lines) if TIME.search(ln)), None)
        if idx is None:
            continue
        g = TIME.search(lines[idx]).groups()
        body = " ".join(lines[idx + 1:]).strip()
        if not body:
            continue
        speaker = UNKNOWN
        if m := VTAG.match(body):
            speaker, body = m.group(1).strip(), m.group(2).strip()
        elif m := NAME_COLON.match(body):
            speaker, body = m.group(1).strip(), m.group(2).strip()
        body = re.sub(r"</?[^>]+>", "", body)
        cues.append(Cue(_secs(*g[:4]), _secs(*g[4:]), speaker, body))
    if not cues:
        raise ValueError("No captions found in the transcript.")
    return sorted(cues, key=lambda c: c.start)


def turns(cues: list[Cue], max_gap: float = 2.0) -> list[Cue]:
    """Merge consecutive cues of the same speaker (gap <= max_gap s) into one turn."""
    out: list[Cue] = []
    for c in cues:
        if out and out[-1].speaker == c.speaker and c.start - out[-1].end <= max_gap:
            p = out[-1]
            out[-1] = p.with_(end=max(p.end, c.end), text=f"{p.text} {c.text}")
        else:
            out.append(c)
    return out


def coverage(cues: list[Cue], media_seconds: float | None) -> dict:
    """How much of the class the transcript covers. Without the recording's length, assume all of it."""
    last = cues[-1].end
    if not media_seconds:
        return {"transcript_end_s": round(last, 1), "media_s": None, "covers_end": True, "ratio": None}
    ratio = last / media_seconds
    return {"transcript_end_s": round(last, 1), "media_s": round(media_seconds, 1),
            "covers_end": media_seconds - last <= 180, "ratio": round(ratio, 3)}
