"""Factor 9: technical readiness. Framework: "repeated avoidable technical problems interrupt learning".
Reviewer note it follows: "told about quality issues several times" (quality-issue_B392).

Counts moments where anyone in the class raises a sound, video, screen or connection problem (mentions within a
minute are one moment), and, when the recording is given, silences longer than a minute. One problem in a class
is normal; repeated ones cost points.
"""

from __future__ import annotations

import re

from .base import ClassContext, Evidence, Factor, FactorResult, clip, mmss, register

TECH = re.compile(
    r"\b(can(?:'t|not) hear|not (?:able to )?hear (?:you|me|anything)|(?:not|isn'?t|is not) audible|"
    r"(?:voice|audio|sound) is (?:breaking|cutting|not clear|not coming|low)|(?:you(?:'re| are)|it(?:'s| is)) breaking|"
    r"lagging|network (?:issue|problem)s?|internet (?:issue|problem|is (?:slow|gone))|connection (?:issue|problem)s?|"
    r"(?:screen|board) is not (?:visible|showing|clear)|can(?:'t|not) see (?:your|the) (?:screen|board)|"
    r"(?:screen|video) (?:is )?(?:frozen|freezing|stuck)|got disconnected|was disconnected|i'?ll rejoin|"
    r"(?:there is|there'?s) (?:an )?echo|power cut|no electricity)\b",
    re.I,
)
# "Can you hear me?" opens most classes; asked again mid-class it means the sound is failing (quality-issue_B392
# asks it four times between 11:27 and 14:07).
HEAR_CHECK = re.compile(r"\b(?:can|could) (?:you|everyone|everybody)(?: all| guys)? hear me\b", re.I)


@register("technical")
class Technical(Factor):
    title = "Technical readiness"
    about = "finds raised sound, video or connection problems and long silences"
    defaults = {"merge_s": 60, "silence_min_s": 60, "free_moments": 1, "opening_min": 5}

    def run(self, ctx: ClassContext) -> FactorResult:
        p = self.params
        first = next((c.start for c in ctx.cues if c.speaker == ctx.teacher), 0.0)
        late = first + p["opening_min"] * 60

        def problem(c):
            return TECH.search(c.text) or (c.start > late and HEAR_CHECK.search(c.text))

        hits = [c for c in ctx.cues if problem(c)]
        moments: list[list] = []
        for c in hits:
            if moments and c.start - moments[-1][-1].start <= p["merge_s"]:
                moments[-1].append(c)
            else:
                moments.append([c])
        silences = []
        if ctx.av is not None and ctx.av.regions:
            r = ctx.av.regions
            silences = [(a[1], b[0]) for a, b in zip(r, r[1:]) if b[0] - a[1] >= p["silence_min_s"]]
        if not ctx.coverage.get("covers_end", True) and not moments and not silences:
            return self.insufficient("The transcript misses part of the class and no problem is mentioned in it.")
        extra = max(0, len(moments) - p["free_moments"])
        score = max(0.0, 4.0 - 0.75 * extra - 0.5 * max(0, len(silences) - 1))
        ev = []
        for m in moments[:4]:
            c = m[0]
            ev.append(
                Evidence(
                    c.start,
                    "concern" if extra else "note",
                    f'{c.speaker} raises a technical problem: "{clip(c.text, 120, problem(c).group(0))}"',
                )
            )
        if silences:
            ev.append(
                Evidence(
                    silences[0][0],
                    "concern" if len(silences) > 1 else "note",
                    f"Silence longer than a minute {len(silences)}x: "
                    + ", ".join(f"{mmss(a)}–{mmss(b)}" for a, b in silences[:4]),
                )
            )
        if not ev:
            ev.append(Evidence(0.0, "strength", "No technical problems raised in the class."))
        return FactorResult(
            self.key,
            self.title,
            "assessed",
            round(score, 2),
            "medium",
            f"{len(moments)} moment(s) with a technical problem raised"
            + (f", {len(silences)} silence(s) over a minute." if ctx.av is not None else "."),
            sorted(ev, key=lambda e: e.time),
            {"problem_moments": len(moments), "long_silences": len(silences) if ctx.av else None},
        )
