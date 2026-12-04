"""Factor 2: introduction and rapport. How does the teacher open the class?

Reviewer notes this follows: "good rapport building", "good intro and introduction", "need a better intro",
"directly go to revision of previous class without a proper rapport building", "directly entered into class
without proper rapport building".

The opening window starts at the teacher's first words, not at 00:00, because recordings often begin before
the teacher speaks.
"""
from __future__ import annotations

import re

from .base import ClassContext, Evidence, Factor, FactorResult, clip, mmss, register

GREETING = re.compile(r"\b(hello|hi|hey|good (?:morning|afternoon|evening)|welcome|namaste)\b", re.I)
WELLBEING = re.compile(
    r"\b(how are you|how r you|how(?:'s| is| was) (?:your|everyone|everybody|the|school)|how are things|"
    r"what did you do|did you (?:have|enjoy|eat|play)|are you (?:fine|okay|ok|good|happy)|everyone (?:fine|okay)|"
    r"all (?:good|fine)|your day|weekend|holiday|exam)\b", re.I)
TOPIC = re.compile(
    r"\b(today'?s (?:class|topic|lesson|session)|today,? we(?:'ll| will| are| shall| have to| need to)|"
    r"in this (?:class|session)|"
    r"we (?:will|are going to|'re going to|'ll) (?:learn|see|study|discuss|look|talk|do|start)|"
    r"(?:new|our) topic|let'?s learn)\b", re.I)
REVISION = re.compile(
    r"\b(last class|previous class|last session|previous session|last time|yesterday|last week|"
    r"recap|revis(?:e|ion)|remember (?:what|the)|did you (?:do|complete|finish|solve) (?:the |your )?homework)\b",
    re.I)
INTRODUCTIONS = re.compile(
    r"\b(my name is|i am your (?:teacher|coach|trainer)|i'?m your (?:teacher|coach|trainer)|introduce (?:yourself|"
    r"yourselves|myself)|introduction|tell (?:me|us) (?:your name|about yourself)|what is your name|"
    r"your (?:name|school|grade|class) (?:is|please)|which (?:class|grade|standard|school))\b", re.I)
# Only children known to be in the class: an unlinked Name_NN slot may be anyone (a player, a parent).
NAMED = re.compile(r"\bStudent_\d{2}\b")


@register("introduction")
class Introduction(Factor):
    title = "Introduction and rapport at the start"
    about = "checks the opening minutes for a greeting, asking how children are, and the topic"
    defaults = {"window_min": 6, "topic_window_min": 10, "max_start_min": 8, "target_child_turns": 4}

    def run(self, ctx: ClassContext) -> FactorResult:
        p = self.params
        t_turns = [t for t in ctx.turns if t.speaker == ctx.teacher]
        if not t_turns:
            return self.insufficient("The teacher does not speak in the transcript.")
        t0 = t_turns[0].start
        if t0 > p["max_start_min"] * 60:
            return self.insufficient(f"The teacher's first words come at {mmss(t0)}; the start of the class "
                                     f"may not be recorded.", {"teacher_first_words_s": round(t0)})
        end = t0 + p["window_min"] * 60
        opening = [t for t in ctx.turns if t0 <= t.start < end]
        teach = [t for t in opening if t.speaker == ctx.teacher]
        kid_turns = [t for t in opening if t.speaker in ctx.children]

        topic_end = t0 + p["topic_window_min"] * 60
        teach_long = [t for t in t_turns if t.start < topic_end]

        def first(rx, turns=teach):
            return next((t for t in turns if rx.search(t.text)), None)

        greet, well, rev = first(GREETING), first(WELLBEING), first(REVISION)
        topic, intro = first(TOPIC, teach_long), first(INTRODUCTIONS)
        named = {n for t in teach for n in NAMED.findall(t.text)}
        named_t = [t.start for t in teach if NAMED.search(t.text)][:1]
        rapport_t = min([t.start for t in (greet, well) if t] + named_t, default=float("inf"))
        straight_to_revision = rev is not None and rev.start < rapport_t and well is None

        parts = {
            "greeting": 0.5 * bool(greet),
            "asks_how_children_are": 0.75 * bool(well),
            "introductions": 0.75 * bool(intro),
            "names_children": 0.5 * min(1.0, len(named) / 2),
            "children_respond": 0.5 * min(1.0, len(kid_turns) / p["target_child_turns"]),
            "states_topic": 1.0 * bool(topic),
        }
        score = sum(parts.values()) - (1.0 if straight_to_revision else 0.0)
        score = max(0.0, min(4.0, score))

        ev: list[Evidence] = []
        for t, rx, label in ((greet, GREETING, "Greets the class"),
                             (well, WELLBEING, "Asks how the children are"),
                             (intro, INTRODUCTIONS, "Introductions"),
                             (topic, TOPIC, "Sets out the topic")):
            if t:
                ev.append(Evidence(t.start, "strength",
                                   f'{label}: "{clip(t.text, 150, rx.search(t.text).group(0))}"'))
        if rev:
            kind = "concern" if straight_to_revision else "note"
            label = ("Goes straight into revision before any rapport" if straight_to_revision
                     else "Revises the previous class")
            ev.append(Evidence(rev.start, kind,
                               f'{label}: "{clip(rev.text, 150, REVISION.search(rev.text).group(0))}"'))
        if not well:
            ev.append(Evidence(t0, "concern", f"No question about how the children are in the first "
                                              f"{p['window_min']} minutes."))
        if not topic:
            ev.append(Evidence(t0, "concern", f"The topic of the class is not stated in the first "
                                              f"{p['topic_window_min']} minutes."))
        ev.append(Evidence(t0, "note", f"In the first {p['window_min']} minutes the teacher calls {len(named)} "
                                       f"child(ren) by name and the children speak {len(kid_turns)} time(s)."))

        done = [k.replace("_", " ") for k, v in parts.items() if v]
        summary = (f"Opening from {mmss(t0)}: " + (", ".join(done) if done else "no greeting, rapport or topic")
                   + (". Goes straight into revision." if straight_to_revision else "."))
        metrics = {"teacher_first_words_s": round(t0), "children_named_in_opening": len(named),
                   "child_turns_in_opening": len(kid_turns), "straight_to_revision": straight_to_revision,
                   "components": {k: round(v, 2) for k, v in parts.items()}}
        conf = "medium" if len(teach) >= 3 else "low"
        return FactorResult(self.key, self.title, "assessed", round(score, 2), conf, summary,
                            sorted(ev, key=lambda e: e.time), metrics)
