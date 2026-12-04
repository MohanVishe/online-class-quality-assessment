"""Factor 3: homework. Does the teacher set clear follow-up work?

Reviewer notes this follows: "given HWs", "should give HWs", "can ... share HWs". Per the evaluation framework,
homework is judged on whether it is set and made concrete, not rewarded for volume. Checking last class's
homework is revision, not setting new work.
"""
from __future__ import annotations

import re

from .base import ClassContext, Evidence, Factor, FactorResult, clip, mmss, register

SET = re.compile(
    r"\b(home ?work|assignment|worksheet|practi[cs]e (?:this|these|them|it) at home|"
    r"(?:solve|do|try|complete|finish) (?:these|this|them|it|the puzzles?)[^.?!]{0,40}(?:at home|before (?:the )?next "
    r"(?:class|session))|before (?:the )?next (?:class|session),? (?:solve|do|try|complete))\b", re.I)
CHECKING = re.compile(
    r"\b(did you (?:do|complete|finish|solve|try) (?:your |the |last (?:class|week)'?s? )?home ?work|"
    r"(?:last|previous) (?:class|week|session)'?s? home ?work|home ?work (?:check|discussion|review)|"
    r"checked? (?:your |the )?home ?work|"
    # past tense is about homework already given, not new work: "I have given homework", "homework was easy"
    r"(?:have|had|already) given (?:you )?(?:the |your |a |some )?home ?work|gave (?:you )?(?:the |your |a |some )?"
    r"home ?work|home ?work (?:was|were)|(?:yesterday|last time)'?s? home ?work)\b", re.I)
SPECIFIC = re.compile(
    r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten) (?:puzzles?|questions?|positions?|exercises?|games?)\b|"
    r"\b(lichess|chess\.com|worksheet|pdf|whatsapp|group|share|send|link|page|level|mate in \d|chapter)\b", re.I)


@register("homework")
class Homework(Factor):
    title = "Homework set at the end"
    about = "looks for homework being set near the end, made concrete, and acknowledged"
    defaults = {"end_window_min": 12, "ack_window_s": 30}

    def run(self, ctx: ClassContext) -> FactorResult:
        p = self.params
        t_turns = [t for t in ctx.turns if t.speaker == ctx.teacher]
        if not t_turns:
            return self.insufficient("The teacher does not speak in the transcript.")
        last = t_turns[-1].end
        sets = [t for t in t_turns if SET.search(t.text) and not CHECKING.search(t.text)]
        checks = [t for t in t_turns if CHECKING.search(t.text)]
        if not sets and not ctx.coverage["covers_end"]:
            return self.insufficient("No homework in the transcript, but the transcript does not cover the end of "
                                     "the recording, where homework is usually set.")
        metrics = {"homework_mentions": len(sets), "homework_checked_from_last_class": len(checks)}
        if not sets:
            ev = [Evidence(max(0.0, last - p["end_window_min"] * 60), "concern",
                           "No homework or follow-up practice is set in the class.")]
            if checks:
                c = checks[0]
                ev.append(Evidence(c.start, "note", f'Checks last class\'s homework: "{clip(c.text, 140, "home")}"'))
            return FactorResult(self.key, self.title, "assessed", 0.0, "medium",
                                "No homework set.", ev, metrics)

        end_sets = [t for t in sets if t.start >= last - p["end_window_min"] * 60]
        best = (end_sets or sets)[-1]
        specific = any(SPECIFIC.search(t.text) for t in sets)
        ack = False
        i = ctx.turns.index(best)
        for nxt in ctx.turns[i + 1:]:
            if nxt.start - best.end > p["ack_window_s"]:
                break
            if nxt.speaker in ctx.children:
                ack = True
                break
        parts = {"set": 2.5, "specific": 0.75 * specific, "at_the_end": 0.25 * bool(end_sets),
                 "children_respond": 0.5 * ack}
        score = sum(parts.values())
        anchor = SET.search(best.text).group(0)
        ev = [Evidence(best.start, "strength", f'Sets homework: "{clip(best.text, 170, anchor)}"')]
        if not specific:
            ev.append(Evidence(best.start, "concern", "The homework is not made concrete (how many puzzles, where "
                                                      "to find them)."))
        if not end_sets:
            ev.append(Evidence(best.start, "note", f"Homework is mentioned at {mmss(best.start)}, not at the end "
                                                   f"of the class."))
        metrics["components"] = {k: round(v, 2) for k, v in parts.items()}
        summary = ("Sets homework" + (", made concrete" if specific else "") +
                   (" at the end" if end_sets else "") + (", children respond" if ack else "") + ".")
        return FactorResult(self.key, self.title, "assessed", round(score, 2), "medium", summary,
                            sorted(ev, key=lambda e: e.time), metrics)
