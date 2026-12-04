"""Participation: how much of the class the children get to talk (framework: "considers everyone", student talk
time), and the longest stretch the teacher talks with no child speaking.

- talk share: children's words / all words. A lecture-style class has a low share.
- longest monologue: the longest span from one child's turn to the next.
Score: the mean of the two parts, each 0-4 on fixed steps (factors.yaml).
"""
from __future__ import annotations

from .base import ClassContext, Evidence, Factor, FactorResult, clip, mmss, register


def _points(x: float, steps: list[float], higher_is_better: bool = True) -> int:
    return sum((x >= s) if higher_is_better else (x <= s) for s in steps)


@register("participation")
class Participation(Factor):
    title = "Children's share of talk"
    about = "measures the children's share of the words and the longest talk without a child"
    defaults = {"share_steps": [0.06, 0.12, 0.18, 0.25], "monologue_steps_min": [12, 8, 5, 3], "min_minutes": 10}

    def run(self, ctx: ClassContext) -> FactorResult:
        p = self.params
        t = [c for c in ctx.turns if c.speaker == ctx.teacher]
        kids = [c for c in ctx.turns if c.speaker in ctx.children]
        if not t or (t[-1].end - t[0].start) < p["min_minutes"] * 60:
            return self.insufficient("The class is too short to judge talk share.")
        if not ctx.children:
            return self.insufficient("No child speaks in the transcript (children may have used the chat).")
        a, b = t[0].start, t[-1].end
        words = lambda cs: sum(len(c.text.split()) for c in cs if a <= c.start <= b)  # noqa: E731
        tw, kw = words(t), words(kids)
        share = kw / max(1, tw + kw)
        stamps = [a] + [c.start for c in kids if a <= c.start <= b] + [b]
        # the gap is counted in talk time: a quiet puzzle-solving stretch is not the teacher talking over the class
        gaps = [(60 * ctx.talk_minutes(stamps[i], stamps[i + 1]), stamps[i]) for i in range(len(stamps) - 1)]
        gap, at = max(gaps)
        s1 = _points(share, p["share_steps"])
        s2 = _points(gap / 60, p["monologue_steps_min"], higher_is_better=False)
        score = (s1 + s2) / 2
        ev = [Evidence(a, "strength" if s1 >= 3 else "concern" if s1 <= 1 else "note",
                       f"Children spoke {share:.0%} of the words ({kw} of {tw + kw}).")]
        ev.append(Evidence(at, "concern" if s2 <= 1 else "note",
                           f"Longest stretch of talk with no child speaking: {gap / 60:.1f} min of talk, from {mmss(at)}."))
        busiest = max(ctx.children, key=lambda ch: sum(len(c.text.split()) for c in kids if c.speaker == ch))
        first = next((c for c in kids if c.speaker == busiest and len(c.text.split()) >= 4), None)
        if first:
            ev.append(Evidence(first.start, "note", f'{busiest} talks most, e.g. "{clip(first.text, 120)}"'))
        return FactorResult(self.key, self.title, "assessed", round(score, 2), "medium",
                            f"Children spoke {share:.0%} of the words; the longest stretch without a child "
                            f"speaking was {gap / 60:.1f} min of talk (silence not counted).", ev,
                            {"child_word_share": round(share, 3), "longest_gap_min": round(gap / 60, 1),
                             "share_points": s1, "gap_points": s2})
