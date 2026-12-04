"""Factor 6: checks for understanding. Does the teacher find out whether the children follow?

Framework (section 2.1, rated critical): good checks let many children respond (everyone answers, chat, show of
hands), ask how or why a child reached an answer, and respond to wrong answers ("are you sure? look again").
A bare "Does everyone understand?" is not a check: it is counted and shown, but earns nothing.
"""
from __future__ import annotations

import re

from .base import ClassContext, Evidence, Factor, FactorResult, clip, register

WHOLE_CLASS = re.compile(
    r"\b((?:everyone|everybody|all of you)\W{0,3}(?:please\W+|can you\W+|now\W+)?(?:tell|type|write|answer|say|show|"
    r"unmute|guess|try|find)|(?:can|will|should|let) (?:everyone|everybody|all of you)\W{0,2}(?:tell|type|write|answer|"
    r"say|show|guess|try|find)|(?:type|write|put) (?:your answers?|the (?:answer|move)|your moves?) in (?:the )?chat|"
    r"answers? in (?:the )?chat|raise (?:your )?hands?|thumbs? up|"
    r"show of hands|one by one|each (?:one|of you)[^.?!]{0,30}(?:tell|answer|try|say)|who (?:else|all) (?:can|knows|thinks)|"
    r"anyone else)\b", re.I)
REASONING = re.compile(
    r"(\bwhy\b[^.!]{0,80}\?|\bhow (?:did|do|can|will|would|come)\b[^.!]{0,80}\?|"
    r"\b(?:can|could|will) you explain\b|\bexplain (?:why|how|to (?:me|us))\b|\bwhat (?:happens|if)\b"
    r"[^.!]{0,80}\?|\bwhat (?:is|are) (?:the |his |her |black'?s |white'?s )?(?:threat|idea|plan|reason)\b)", re.I)
CORRECTIVE = re.compile(
    r"\b(are you sure|think again|try again|check again|look again|not quite|almost|is that (?:right|correct)|"
    r"what about (?:the|his|her|black|white)|then what (?:will|does|can)|but (?:then|what about))\b", re.I)
GENERIC = re.compile(r"\b(understood|understand\?|clear\?|is it clear|got it\?|everyone understood|"
                     r"did you understand|any doubts?)\b", re.I)


@register("understanding")
class Understanding(Factor):
    title = "Checks for understanding"
    about = "counts whole-class answers, 'why' questions and follow-ups per 10 minutes of talk"
    defaults = {"targets_per_10min": {"whole_class": 1.0, "reasoning": 2.0, "corrective": 1.0},
                "parts": {"whole_class": 0.35, "reasoning": 0.4, "corrective": 0.25},
                "min_minutes": 10, "max_examples": 2}

    def run(self, ctx: ClassContext) -> FactorResult:
        p = self.params
        t_turns = [t for t in ctx.turns if t.speaker == ctx.teacher]
        span = (t_turns[-1].end - t_turns[0].start) / 60 if t_turns else 0
        if span < p["min_minutes"]:
            return self.insufficient("The teacher speaks for too short a part of the transcript to judge this.")
        found = {k: [t for t in t_turns if rx.search(t.text)]
                 for k, rx in (("whole_class", WHOLE_CLASS), ("reasoning", REASONING), ("corrective", CORRECTIVE))}
        generic = [t for t in t_turns if GENERIC.search(t.text)]
        talk = max(1.0, ctx.talk_minutes(t_turns[0].start, t_turns[-1].end))   # silence is not missed teaching
        rates = {k: len(v) / talk * 10 for k, v in found.items()}
        score = 4 * sum(p["parts"][k] * min(1.0, rates[k] / p["targets_per_10min"][k]) for k in found)

        labels = {"whole_class": "Lets many children respond", "reasoning": "Asks for reasoning",
                  "corrective": "Follows up an answer"}
        rx = {"whole_class": WHOLE_CLASS, "reasoning": REASONING, "corrective": CORRECTIVE}
        ev = []
        for k, turns in found.items():
            if not turns:
                ev.append(Evidence(t_turns[0].start, "concern", f"{labels[k]}: not heard in the class."))
                continue
            step = max(1, len(turns) // p["max_examples"])
            for t in turns[::step][: p["max_examples"]]:
                m = rx[k].search(t.text)
                ev.append(Evidence(t.start, "strength" if rates[k] >= p["targets_per_10min"][k] / 2 else "note",
                                   f'{labels[k]} ({len(turns)}x): "{clip(t.text, 140, m.group(0))}"'))
        if generic and score < 2:
            ev.append(Evidence(generic[0].start, "note", f'Asks only a general check ({len(generic)}x): '
                               f'"{clip(generic[0].text, 120, GENERIC.search(generic[0].text).group(0))}"'))
        summary = ", ".join(f"{labels[k].lower()} {rates[k]:.1f}/10 min" for k in found)
        return FactorResult(self.key, self.title, "assessed", round(score, 2), "medium", summary[0].upper() + summary[1:]
                            + ".", sorted(ev, key=lambda e: e.time),
                            {**{f"{k}_per_10min": round(v, 2) for k, v in rates.items()},
                             "general_checks": len(generic)})
