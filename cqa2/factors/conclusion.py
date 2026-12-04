"""Factor 4: conclusion. Does the teacher close the class: recap, doubts, next class, goodbye?

Reviewer notes this follows: "need a better intro and conclusion". The closing window ends at the teacher's last
words. If the transcript does not reach the end of the recording, the factor is not assessed.
"""
from __future__ import annotations

import re

from .base import ClassContext, Evidence, Factor, FactorResult, clip, mmss, register

RECAP = re.compile(
    r"\b(today we (?:learn(?:ed|t)|saw|discussed|did|covered|studied)|so today|in today'?s class|what did we learn|"
    r"what (?:have|did) you learn|to summari[sz]e|summary|recap|key (?:points?|ideas?)|remember (?:this|these|that)|"
    r"(?:the )?main (?:idea|point)|we learned (?:about|that|how))\b", re.I)
DOUBTS = re.compile(r"\b(any (?:doubts?|questions?)|(?:is it|everything) clear|did you understand|"
                    r"do you have (?:any )?(?:doubts?|questions?))\b", re.I)
NEXT = re.compile(r"\b(next (?:class|session|time|week)|tomorrow|see you (?:on|in|next)|in the next class)\b", re.I)
BYE = re.compile(r"\b(bye|see you|good ?night|thank you (?:all|everyone|so much)|thanks everyone|"
                 r"have a (?:nice|good|great) (?:day|evening|night|weekend)|take care)\b", re.I)


@register("conclusion")
class Conclusion(Factor):
    title = "Conclusion and recap at the end"
    about = "looks in the last minutes for a recap, questions for doubts, the next class and a goodbye"
    defaults = {"window_min": 6}

    def run(self, ctx: ClassContext) -> FactorResult:
        p = self.params
        if not ctx.coverage["covers_end"]:
            return self.insufficient("The transcript does not reach the end of the recording, so the conclusion "
                                     "cannot be judged.")
        t_turns = [t for t in ctx.turns if t.speaker == ctx.teacher]
        if not t_turns:
            return self.insufficient("The teacher does not speak in the transcript.")
        last = t_turns[-1].end
        start = last - p["window_min"] * 60
        closing = [t for t in t_turns if t.end >= start]

        def first(rx):
            return next((t for t in closing if rx.search(t.text)), None)

        found = {"recap": (first(RECAP), RECAP, "Recaps the lesson"),
                 "asks_for_doubts": (first(DOUBTS), DOUBTS, "Asks for doubts"),
                 "previews_next_class": (first(NEXT), NEXT, "Mentions the next class"),
                 "says_goodbye": (first(BYE), BYE, "Says goodbye")}
        weights = {"recap": 1.75, "asks_for_doubts": 0.75, "previews_next_class": 0.75, "says_goodbye": 0.75}
        parts = {k: weights[k] * bool(v[0]) for k, v in found.items()}
        ev = []
        for t, rx, label in found.values():
            if t:
                ev.append(Evidence(t.start, "strength", f'{label}: "{clip(t.text, 150, rx.search(t.text).group(0))}"'))
        if not found["recap"][0]:
            ev.append(Evidence(start, "concern", f"No recap of what was learned in the last {p['window_min']} "
                                                 f"minutes."))
        if not found["says_goodbye"][0]:
            ev.append(Evidence(last, "concern", f"The class ends at {mmss(last)} without a goodbye."))
        done = [k.replace("_", " ") for k, v in parts.items() if v]
        summary = ("Closing: " + ", ".join(done) + "." if done else "No recap, doubts check or goodbye at the end.")
        return FactorResult(self.key, self.title, "assessed", round(sum(parts.values()), 2), "medium", summary,
                            sorted(ev, key=lambda e: e.time),
                            {"teacher_last_words_s": round(last), "components": parts})
