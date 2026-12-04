"""The factor interface. A factor reads the masked class and returns a score with its evidence.

Add a factor: write a module in this package with a class decorated by @register("key"), then add the key to
factors.yaml. Nothing else changes.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from ..ingest import Cue

REGISTRY: dict[str, type["Factor"]] = {}


def register(key: str):
    def deco(cls):
        cls.key = key
        REGISTRY[key] = cls
        return cls
    return deco


@dataclass
class Evidence:
    time: float            # seconds from the start
    kind: str              # "strength", "concern" or "note"
    text: str              # what was observed, with masked quotes


@dataclass
class FactorResult:
    key: str
    title: str
    status: str            # "assessed" or "insufficient_evidence"
    score: float | None    # 0-4 when assessed
    confidence: str        # "high", "medium" or "low"
    summary: str
    evidence: list[Evidence] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ClassContext:
    cues: list[Cue]        # masked cues
    turns: list[Cue]       # masked, consecutive same-speaker cues merged
    teacher: str
    children: list[str]
    duration_s: float
    coverage: dict
    av: object | None = None   # cqa2.av.AV when a recording is given; None for a transcript alone


class Factor:
    key = ""
    title = ""
    needs = "transcript"   # later: "audio", "video"

    def __init__(self, params: dict | None = None):
        self.params = {**getattr(self, "defaults", {}), **(params or {})}

    def run(self, ctx: ClassContext) -> FactorResult:
        raise NotImplementedError

    def insufficient(self, why: str, metrics: dict | None = None) -> FactorResult:
        return FactorResult(self.key, self.title, "insufficient_evidence", None, "low", why, [], metrics or {})


def mmss(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def clip(s: str, n: int = 160, around: str | None = None) -> str:
    """Shorten a quote to n characters, centred on `around` if given."""
    s = " ".join(s.split())
    if len(s) <= n:
        return s
    i = s.find(around) if around else -1
    if i < 0:
        return s[: n - 1].rstrip() + "…"
    a = max(0, i - n // 2)
    b = min(len(s), a + n)
    return ("…" if a else "") + s[a:b].strip() + ("…" if b < len(s) else "")
