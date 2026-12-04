"""Who is who: the teacher, the children, and any shared-video / other-adult account.

Measured on the labelled classes (numbers only): children speak 2-5 words per caption, the teacher 5-12, and
accounts that carry lesson-video narration 22-35 with few questions. Zoom credits a shared video's audio to the
account that shares it, so that account is set aside as Media and is neither teacher nor child.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .ingest import UNKNOWN, Cue

TEACHER_MOVES = re.compile(
    r"\b(everyone|everybody|all of you|today we|today's class|in this class|homework|very good|well done|"
    r"good job|can you tell|tell me|who can|your turn|let'?s (?:start|see|move|begin)|next puzzle|"
    r"unmute|mute|share (?:my|the) screen|last class|previous class)\b", re.I)
NAME_SLOT = re.compile(r"\bName_\d{2}\b")


@dataclass
class Roles:
    teacher: str
    children: list[str]
    media: list[str]


def assign(cues: list[Cue], media_words_per_cue: float = 18, media_min_share: float = 0.15,
           media_max_q_per_100w: float = 0.5) -> Roles:
    """A Media voice: a large share of the words, and either long captions or almost no questions (a lesson video
    narrates; a teacher asks). Teachers in the labelled classes ask 3-7 questions per 100 words; video narration
    under 0.4. The speaker asking the most questions is never Media."""
    words, moves, qs, n = Counter(), Counter(), Counter(), Counter()
    for c in cues:
        if c.speaker == UNKNOWN:
            continue
        words[c.speaker] += len(c.text.split())
        moves[c.speaker] += len(TEACHER_MOVES.findall(c.text))
        qs[c.speaker] += c.text.count("?")
        n[c.speaker] += 1
    if not words:
        raise ValueError("The transcript has no speaker names, so the teacher cannot be identified.")
    total = sum(words.values())
    top_q = max(qs, key=lambda s: qs[s])
    def narrates(s):   # children answer in 2-5 words per caption; narration runs 12+ even in Whisper segments
        per = words[s] / n[s]
        return per >= media_words_per_cue or (per >= 8 and 100 * qs[s] / words[s] < media_max_q_per_100w)

    media = [s for s in words if words[s] / total >= media_min_share and s != top_q and narrates(s)]
    rest = [s for s in words if s not in media] or list(words)
    teacher = max(rest, key=lambda s: words[s] + 25 * moves[s] + 5 * qs[s])
    order = list(dict.fromkeys(c.speaker for c in cues))
    kids = [s for s in order if s not in (teacher, UNKNOWN) and s not in media]
    return Roles(teacher, kids, [s for s in order if s in media])


def link_names(turns: list[Cue], teacher: str, children: list[str], window_s: float = 20,
               min_replies: int = 2, min_share: float = 0.6) -> dict[str, str]:
    """Children are often called by a name that is not their Zoom display name. When the teacher says Name_03
    and the same child keeps answering, Name_03 is that child. Returns {"Name_03": "Student_05", ...}."""
    replies: dict[str, Counter] = {}
    for i, t in enumerate(turns):
        if t.speaker != teacher:
            continue
        slots = set(NAME_SLOT.findall(t.text))
        if len(slots) != 1:
            continue
        for nxt in turns[i + 1:]:
            if nxt.start - t.end > window_s:
                break
            if nxt.speaker in children:
                replies.setdefault(slots.pop(), Counter())[nxt.speaker] += 1
                break
    out = {}
    for slot, cnt in replies.items():
        who, k = cnt.most_common(1)[0]
        if k >= min_replies and k / sum(cnt.values()) >= min_share:
            out[slot] = who
    return out
