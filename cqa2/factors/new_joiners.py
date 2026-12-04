"""Factor 5: new joiners. When a new child joins, are they given time to introduce themselves?

Reviewer notes this follows: "time for new joiners to introduce themselves", "no time for new joiners'
introductions". Only assessed when the teacher mentions a new child; otherwise it says so instead of guessing.
A child arriving late ("X has joined") is not a new joiner. Asking only a name or age is a check-in, not time to
introduce themselves to the class (weak_B482 does this, and its reviewer note says there was no time).
"""
from __future__ import annotations

import re

from .base import ClassContext, Evidence, Factor, FactorResult, clip, register

NEW = re.compile(r"\b(new (?:student|joinee|joiner|friend|member|kid)s?|(?:his|her|your|their) first (?:class|day)|"
                 r"first (?:day|class) (?:here|with us)|newly joined|joining us (?:today )?for the first time|"
                 r"welcome to (?:the|our|this) (?:class|batch|group)|(?:are you |is (?:he|she) )?new (?:to|in) "
                 r"(?:the|this|our) (?:class|batch))\b", re.I)
INVITE = re.compile(r"\b(introduce (?:yourself|yourselves|him|her)|self[- ]introduction|tell (?:us|me|everyone) "
                    r"(?:about yourself|something about you)|tell (?:us|everyone) your name)\b", re.I)
CHECK_IN = re.compile(r"\b(what(?:'s| is) your (?:good )?name|which (?:class|grade|standard|school)|"
                      r"where are you from|how old are you)\b", re.I)
SELF_INTRO = re.compile(r"\b(my name is|i am in (?:class|grade|standard)|i'?m in (?:class|grade|standard) \w+|"
                        r"i study in|i am from|i'?m from|i am \d+ years)\b", re.I)


@register("new_joiners")
class NewJoiners(Factor):
    title = "Time for new joiners to introduce themselves"
    about = "when a new child is mentioned, checks they were invited to introduce themselves"
    defaults = {"window_min": 5}

    def run(self, ctx: ClassContext) -> FactorResult:
        new = next((t for t in ctx.turns if t.speaker == ctx.teacher and NEW.search(t.text)), None)
        if new is None:
            return self.insufficient("No new joiner is mentioned in the class.")
        lo, hi = new.start - 120, new.start + self.params["window_min"] * 60
        near = [t for t in ctx.turns if lo <= t.start <= hi]
        def first(rx, who):
            return next((t for t in near if who(t.speaker) and rx.search(t.text)), None)
        invite = first(INVITE, lambda s: s == ctx.teacher)
        check_in = first(CHECK_IN, lambda s: s == ctx.teacher)
        intro = first(SELF_INTRO, lambda s: s in ctx.children)
        ev = [Evidence(new.start, "note", f'New joiner: "{clip(new.text, 140, NEW.search(new.text).group(0))}"')]
        if invite:
            ev.append(Evidence(invite.start, "strength", "Invites an introduction: "
                               f'"{clip(invite.text, 140, INVITE.search(invite.text).group(0))}"'))
        if intro:
            ev.append(Evidence(intro.start, "strength", f'{intro.speaker} introduces themselves: "{clip(intro.text, 120)}"'))
        if not invite and check_in:
            ev.append(Evidence(check_in.start, "concern", "Asks only a quick question, not a self-introduction: "
                               f'"{clip(check_in.text, 140, CHECK_IN.search(check_in.text).group(0))}"'))
        if not invite and not intro and not check_in:
            ev.append(Evidence(new.start, "concern", "The new joiner is not given time to introduce themselves."))
        score = 4.0 if invite and intro else 3.0 if invite or intro else 1.5 if check_in else 0.0
        summary = ("New joiner invited to introduce themselves" if invite else
                   "New joiner asked a quick question only" if check_in else "New joiner not invited to introduce")
        summary += " and does so." if intro else "."
        return FactorResult(self.key, self.title, "assessed", score, "medium" if invite or check_in else "low", summary,
                            sorted(ev, key=lambda e: e.time),
                            {"invited": bool(invite), "check_in_only": bool(check_in and not invite),
                             "child_self_introduction": bool(intro)})
