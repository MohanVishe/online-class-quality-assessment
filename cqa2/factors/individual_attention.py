"""Factor 1: individual attention. Does the teacher call on each child by name, and do they answer?

Reviewer notes this follows: "asked questions by calling individually", "consider everyone in the class",
"one-to-one consideration was there".
"""
from __future__ import annotations

import re
from collections import Counter

from .base import ClassContext, Evidence, Factor, FactorResult, clip, mmss, register

# Children of this class only. A Name_NN slot linked to a child has already been rewritten to Student_NN; an
# unlinked slot may be a chess term, a player or a parent, so it does not count as calling a child by name.
MENTION = re.compile(r"\bStudent_\d{2}\b")
QUESTION = re.compile(r"\?|\b(what|which|why|how|where|can you|could you|tell me|your turn|try)\b", re.I)


def gini(values: list[int]) -> float:
    """0 = turns spread evenly across children, 1 = one child has them all."""
    v = sorted(values)
    n, s = len(v), sum(v)
    if n == 0 or s == 0:
        return 0.0
    return round(sum((2 * i - n + 1) * x for i, x in enumerate(v)) / (n * s), 3)


@register("individual_attention")
class IndividualAttention(Factor):
    title = "Individual attention: children called by name"
    about = "finds the teacher calling a child by name and that child answering"
    defaults = {"reply_window_s": 20, "target_exchanges_per_10min": 3.0, "active_child_turns": 3,
                "min_children": 2, "min_minutes": 10, "max_examples": 6}

    def run(self, ctx: ClassContext) -> FactorResult:
        p = self.params
        kids = ctx.children
        minutes = ctx.duration_s / 60
        if len(kids) < p["min_children"] or minutes < p["min_minutes"]:
            return self.insufficient(
                f"Needs at least {p['min_children']} children speaking in the transcript and "
                f"{p['min_minutes']} minutes of class; found {len(kids)} and {minutes:.0f}.",
                {"children_present": len(kids), "minutes": round(minutes, 1)})

        child_turns = Counter(t.speaker for t in ctx.turns if t.speaker in kids)
        addressed: Counter = Counter()
        replied: Counter = Counter()
        exchanges = []                      # (teacher turn, child reply turn, named child or None)
        for i, t in enumerate(ctx.turns):
            if t.speaker != ctx.teacher:
                continue
            names = MENTION.findall(t.text)
            if not names:
                continue
            named = [n for n in dict.fromkeys(names) if n.startswith("Student_")]
            for n in named:
                addressed[n] += 1
            reply = None
            for nxt in ctx.turns[i + 1:]:
                if nxt.start - t.end > p["reply_window_s"]:
                    break
                if nxt.speaker in kids and (not named or nxt.speaker in named):
                    reply = nxt
                    break
            if reply:
                who = reply.speaker if reply.speaker in named else None
                if who:
                    replied[who] += 1
                exchanges.append((t, reply, who))

        n = len(kids)
        named_replied = [k for k in kids if replied[k]]
        never_named = [k for k in kids if not addressed[k]]
        per10 = len(exchanges) / max(1.0, ctx.talk_minutes()) * 10   # per 10 min of talk, not of clock
        g = gini([child_turns[k] for k in kids])
        active = [k for k in kids if child_turns[k] >= p["active_child_turns"]]
        parts = {
            "named_and_replied_share": len(named_replied) / n,
            "exchange_rate": min(1.0, per10 / p["target_exchanges_per_10min"]),
            "balance": 1 - g,
            "active_share": len(active) / n,
        }
        score = 4 * (0.4 * parts["named_and_replied_share"] + 0.3 * parts["exchange_rate"]
                     + 0.15 * parts["balance"] + 0.15 * parts["active_share"])
        metrics = {
            "children_present": n,
            "children_named_and_answered": len(named_replied),
            "children_never_named": len(never_named),
            "named_exchanges": len(exchanges),
            "named_exchanges_per_10min": round(per10, 2),
            "named_questions": sum(1 for t, _, _ in exchanges if QUESTION.search(t.text)),
            "turns_per_child": {k: child_turns[k] for k in kids},
            "turn_gini": g,
            "components": {k: round(v, 3) for k, v in parts.items()},
        }

        ev: list[Evidence] = []
        if exchanges:
            step = max(1, len(exchanges) // p["max_examples"])
            for t, r, who in exchanges[::step][: p["max_examples"]]:
                anchor = who or "Student_"
                ev.append(Evidence(t.start, "strength",
                                   f'Teacher: "{clip(t.text, 150, anchor)}" → {r.speaker} answers at '
                                   f'{mmss(r.start)}: "{clip(r.text, 90)}"'))
        for k in never_named:
            first = next(t for t in ctx.turns if t.speaker == k)
            ev.append(Evidence(first.start, "concern",
                               f"{k} spoke {child_turns[k]} time(s) but was never called by name."))
        if g >= 0.5:
            top = child_turns.most_common(1)[0]
            ev.append(Evidence(0, "concern", f"Turns are uneven (Gini {g:.2f}): {top[0]} has {top[1]} of "
                                             f"{sum(child_turns.values())} child turns."))

        summary = (f"Called {len(named_replied)} of {n} children by name and got an answer; "
                   f"{len(exchanges)} named exchanges ({per10:.1f} per 10 min); "
                   f"{len(active)} of {n} children took {p['active_child_turns']}+ turns.")
        conf = "high" if n >= 3 and minutes >= 20 else "medium"
        return FactorResult(self.key, self.title, "assessed", round(score, 2), conf, summary,
                            sorted(ev, key=lambda e: e.time), metrics)
