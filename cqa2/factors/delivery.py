"""Factor 8: energy and warmth. Reviewer notes: "needs more energy and pleasantness", "needs happier interaction",
"needs more pleasant interaction" (5 of the 10 labelled classes).

- voice_energy (needs the recording): pace of the teacher's speech and how much the voice's pitch varies (an
  expressive voice vs a flat one). From the earlier build, where these were the signals that helped most.
  The framework warns that loudness is not good teaching, so loudness is not scored.
- warmth (transcript): praise and encouragement per 10 minutes, kind handling of mistakes, and harsh remarks.

Neither infers a teacher's mood or attitude; they count audible, checkable behaviour.
"""

from __future__ import annotations

import re

import numpy as np

from .. import av as avmod
from .base import ClassContext, Evidence, Factor, FactorResult, clip, register

PRAISE = re.compile(
    r"\b(very good|well done|good job|excellent|awesome|super|brilliant|perfect|fantastic|great|good move|nice move|"
    r"nice one|good one|good answer|that'?s right|correct|amazing|wonderful|clap|good girl|good boy|keep it up)\b"
    r"(?![^.!?]{0,15}\?)",   # "Correct?" or "Is that right?" is a question, not praise
    re.I,
)
ENCOURAGE = re.compile(
    r"\b(good try|nice try|good attempt|don'?t worry|it'?s okay to (?:make|get)|you can do it|try once more|"
    r"take your time|good thinking|no problem,? (?:try|think|look)|mistakes are (?:okay|fine|normal))\b",
    re.I,
)
HARSH = re.compile(
    r"\b(stupid|shut up|be quiet|keep quiet|how many times|are you (?:even )?listening|"
    r"pay attention|i (?:already|just) told you)\b",   # not "what are you doing?": rhetorical in chess
    re.I,
)


@register("voice_energy")
class VoiceEnergy(Factor):
    title = "Energetic, expressive voice"
    about = "measures the teacher's speaking pace and pitch variation from the audio"
    needs = "audio"
    defaults = {"pace_wpm": [135, 170], "pitch_sd_st": [3.6, 4.4], "min_talk_min": 5}

    def run(self, ctx: ClassContext) -> FactorResult:
        if ctx.av is None:
            return self.insufficient("No recording was given, so the voice cannot be measured.")
        p = self.params
        spans = avmod.teacher_spans(ctx)
        talk_min = sum(e - s for s, e in spans) / 60
        if talk_min < p["min_talk_min"]:
            return self.insufficient(f"The teacher speaks for only {talk_min:.1f} minutes.")
        words = sum(len(c.text.split()) for c in ctx.cues if c.speaker == ctx.teacher)
        wpm = words / talk_min
        mask = ctx.av.spans_mask(spans, avmod.PITCH_STEP, len(ctx.av.pitch))
        f0 = ctx.av.pitch[mask]
        f0 = f0[f0 > 0]
        if f0.size < 500:
            return self.insufficient("Too little voiced teacher speech to measure pitch.")
        st = 12 * np.log2(f0 / np.median(f0))
        st = st[(st > -12) & (st < 12)]  # drop octave errors of the pitch tracker
        sd = float(np.std(st))
        pace = sum(wpm >= x for x in p["pace_wpm"])
        expr = sum(sd >= x for x in p["pitch_sd_st"])
        score = float(pace + expr)
        t0 = spans[0][0]
        ev = [
            Evidence(
                t0,
                "strength" if pace == 2 else "note" if pace == 1 else "concern",
                f"Pace: {wpm:.0f} words per minute of the teacher's speech"
                + (" (brisk)." if pace == 2 else " (moderate)." if pace == 1 else " (slow)."),
            ),
            Evidence(
                t0,
                "strength" if expr == 2 else "note" if expr == 1 else "concern",
                f"Pitch varies by {sd:.1f} semitones (standard deviation)"
                + (": an expressive voice." if expr == 2 else ": fairly flat." if expr == 0 else "."),
            ),
        ]
        return FactorResult(
            self.key,
            self.title,
            "assessed",
            score,
            "medium",
            f"{wpm:.0f} words/min, pitch variation {sd:.1f} semitones.",
            ev,
            {"teacher_wpm": round(wpm, 1), "pitch_sd_semitones": round(sd, 2), "teacher_talk_min": round(talk_min, 1)},
        )


@register("warmth")
class Warmth(Factor):
    title = "Pleasant, encouraging interaction"
    about = "counts praise and encouragement per 10 minutes of talk, and harsh remarks"
    defaults = {"praise_per_10min_full": 6.0, "min_minutes": 10, "max_examples": 2}

    def run(self, ctx: ClassContext) -> FactorResult:
        p = self.params
        t_turns = [t for t in ctx.turns if t.speaker == ctx.teacher]
        span = (t_turns[-1].end - t_turns[0].start) / 60 if t_turns else 0
        if span < p["min_minutes"]:
            return self.insufficient("The teacher speaks for too short a part of the transcript to judge this.")
        praise = [t for t in t_turns if PRAISE.search(t.text)]
        enc = [t for t in t_turns if ENCOURAGE.search(t.text)]
        harsh = [t for t in t_turns if HARSH.search(t.text)]
        rate = len(praise) / max(1.0, ctx.talk_minutes(t_turns[0].start, t_turns[-1].end)) * 10
        score = 3.2 * min(1.0, rate / p["praise_per_10min_full"]) + (0.8 if enc else 0.0) - min(2.0, 0.5 * len(harsh))
        score = max(0.0, score)
        ev = []
        step = max(1, len(praise) // p["max_examples"])
        for t in praise[::step][: p["max_examples"]]:
            ev.append(
                Evidence(
                    t.start,
                    "strength" if rate >= p["praise_per_10min_full"] / 2 else "note",
                    f'Praise ({rate:.1f} per 10 min): "{clip(t.text, 120, PRAISE.search(t.text).group(0))}"',
                )
            )
        if not praise:
            ev.append(Evidence(t_turns[0].start, "concern", "No praise for the children's moves or answers."))
        if enc:
            ev.append(
                Evidence(
                    enc[0].start,
                    "strength",
                    f'Encourages after a mistake: "{clip(enc[0].text, 120, ENCOURAGE.search(enc[0].text).group(0))}"',
                )
            )
        for t in harsh[:2]:
            ev.append(Evidence(t.start, "concern", f'Harsh remark: "{clip(t.text, 120, HARSH.search(t.text).group(0))}"'))
        return FactorResult(
            self.key,
            self.title,
            "assessed",
            round(score, 2),
            "medium",
            f"Praise {rate:.1f} per 10 min, encouragement {len(enc)}x, harsh remarks {len(harsh)}x.",
            sorted(ev, key=lambda e: e.time),
            {"praise_per_10min": round(rate, 2), "encouragement": len(enc), "harsh": len(harsh)},
        )
