"""LLM-judged factors: the qualities rules cannot see. Each asks one narrow question about one part of the
masked transcript, gets a 0-4 rating with verbatim quotes, and keeps only quotes that are found in the transcript.
With no verified quote, the factor is "not assessed": an unchecked rating is never scored.

- llm_opening: quality of the opening (rapport, warmth, engaging the children before teaching).
- llm_closing: quality of the ending (recap, checking learning, next steps, warm goodbye).
- llm_tone: pleasant, patient, encouraging communication, sampled across the class.
- llm_misconceptions: when a child answers wrongly, does the teacher guide or explain, or just give the answer?
  (framework section 2.1, "responds to misunderstanding", rated critical)

The prompts hold only the masked transcript and the framework's own wording: never reviewer notes or labels.
"""
from __future__ import annotations

from .. import llm
from .base import ClassContext, Evidence, Factor, FactorResult, register

SYSTEM = ("You assess recorded online chess classes for children, using an evaluation framework. Names are "
          "pseudonyms: Teacher_01 is the teacher, Student_NN are children, Name_NN are other names. Judge only "
          "what the transcript shows. Every quote must be copied exactly from one transcript line, at most 25 "
          "words, with that line's [MM:SS] time. Automatic captions contain errors; do not judge spelling.")

JUDGEMENT = {
    "type": "object",
    "properties": {
        "rating": {"type": "integer", "minimum": 0, "maximum": 4},
        "reason": {"type": "string"},
        "quotes": {"type": "array", "maxItems": 4, "items": {
            "type": "object",
            "properties": {"time": {"type": "string"}, "quote": {"type": "string"},
                           "kind": {"type": "string", "enum": ["strength", "concern"]}},
            "required": ["time", "quote", "kind"]}},
    },
    "required": ["rating", "reason", "quotes"],
}

EPISODES = {
    "type": "object",
    "properties": {"episodes": {"type": "array", "maxItems": 6, "items": {
        "type": "object",
        "properties": {"time": {"type": "string"}, "child_quote": {"type": "string"},
                       "teacher_quote": {"type": "string"},
                       "response": {"type": "string", "enum": ["guides", "explains", "gives_answer", "ignores"]}},
        "required": ["time", "child_quote", "teacher_quote", "response"]}}},
    "required": ["episodes"],
}

SCALE = "Rating: 0 absent or poor, 1 weak, 2 adequate, 3 good, 4 excellent."


class _LLM(Factor):
    needs = "llm"

    def unavailable(self) -> FactorResult | None:
        if not llm.available():
            return self.insufficient("No LLM is configured (OCQA_LLM / OLLAMA_BASE_URL), so this is not assessed.")
        return None

    def judge(self, ctx: ClassContext, question: str, windows: list[tuple[float, float]]) -> FactorResult:
        ratings, ev, reasons, unverified = [], [], [], 0
        for a, b in windows:
            text = llm.window_text(ctx.cues, a, b)
            if len(text) < 200:
                continue
            ctx.say(f"  LLM ({llm.model_name()}) reading minutes {max(0, a) / 60:.0f}-{b / 60:.0f}")
            try:
                out = llm.ask(SYSTEM, f"{question}\n{SCALE}\n\nTranscript:\n{text}", JUDGEMENT, payload=text)
            except llm.OutboundRefused as e:
                return self.insufficient(str(e))
            except (llm.LLMUnavailable, ValueError, KeyError) as e:
                return self.insufficient(f"The LLM did not answer: {str(e)[:120]}")
            ok_quotes = []
            for q in out.get("quotes", [])[:4]:
                ok, t = llm.verify_quote(q.get("quote", ""), ctx.cues, llm.parse_mmss(q.get("time")))
                if ok:
                    ok_quotes.append(Evidence(t, "strength" if q.get("kind") == "strength" else "concern",
                                              f'"{q["quote"].strip()[:160]}"'))
                else:
                    unverified += 1
            if ok_quotes:
                ratings.append(max(0, min(4, int(out.get("rating", 0)))))
                ev += ok_quotes
                reasons.append(str(out.get("reason", "")).strip()[:300])
        if not ratings:
            return self.insufficient("The LLM gave no quote that could be found in the transcript.",
                                     {"unverified_quotes": unverified})
        score = sum(ratings) / len(ratings)
        ev.insert(0, Evidence(windows[0][0], "note", f"LLM ({llm.model_name()}): {reasons[0]}"))
        return FactorResult(self.key, self.title, "assessed", round(score, 2), "medium" if len(ratings) > 1 else "low",
                            reasons[0][:200], sorted(ev, key=lambda e: e.time),
                            {"windows_rated": len(ratings), "ratings": ratings, "unverified_quotes": unverified,
                             "model": llm.model_name()})


def _teacher_bounds(ctx: ClassContext) -> tuple[float, float]:
    t = [c for c in ctx.cues if c.speaker == ctx.teacher]
    return (t[0].start, t[-1].end) if t else (0.0, ctx.duration_s)


@register("llm_opening")
class LLMOpening(_LLM):
    title = "Opening quality (LLM)"
    about = "the local LLM rates the first 8 minutes for rapport and engagement, with quotes"
    defaults = {"window_min": 8}

    def run(self, ctx: ClassContext) -> FactorResult:
        if (bad := self.unavailable()):
            return bad
        a, _ = _teacher_bounds(ctx)
        q = ("These are the first minutes of the class. How well does the teacher open it: greeting, building "
             "rapport (asking how the children are, personal warmth), welcoming everyone, and engaging the children "
             "before teaching? Starting straight into revision or the lesson without rapport is weak.")
        return self.judge(ctx, q, [(a - 5, a + self.params["window_min"] * 60)])


@register("llm_closing")
class LLMClosing(_LLM):
    title = "Closing quality (LLM)"
    about = "the local LLM rates the last 8 minutes for recap, checking learning and goodbye"
    defaults = {"window_min": 8}

    def run(self, ctx: ClassContext) -> FactorResult:
        if (bad := self.unavailable()):
            return bad
        if not ctx.coverage.get("covers_end", True):
            return self.insufficient("The transcript does not reach the end of the recording.")
        _, b = _teacher_bounds(ctx)
        q = ("These are the last minutes of the class. How well does the teacher close it: recap of what was "
             "learned, checking that the children understood, homework or next steps, and a warm goodbye? Ending "
             "abruptly, or only saying bye, is weak.")
        return self.judge(ctx, q, [(b - self.params["window_min"] * 60, b + 5)])


@register("llm_tone")
class LLMTone(_LLM):
    title = "Pleasant, patient tone (LLM)"
    about = "the local LLM rates three 5-minute samples for warmth and patience"
    defaults = {"window_min": 5, "at": [0.25, 0.5, 0.75]}

    def run(self, ctx: ClassContext) -> FactorResult:
        if (bad := self.unavailable()):
            return bad
        a, b = _teacher_bounds(ctx)
        w = self.params["window_min"] * 60
        wins = [(a + f * (b - a) - w / 2, a + f * (b - a) + w / 2) for f in self.params["at"]]
        q = ("How pleasant, warm, patient and encouraging is the teacher's communication with the children in this "
             "part of the class? Look at wording, praise, patience with mistakes, humour, enthusiasm. Impatience, "
             "flat or purely procedural talk, or harshness are weak. Do not judge chess accuracy.")
        return self.judge(ctx, q, wins)


@register("llm_misconceptions")
class LLMMisconceptions(_LLM):
    title = "Responds to wrong answers (LLM)"
    about = "the local LLM finds wrong answers and how the teacher responded"
    defaults = {"window_min": 10, "max_windows": 9, "min_episodes": 2}   # 9: windows stay <=10 min up to 90 min

    def run(self, ctx: ClassContext) -> FactorResult:
        if (bad := self.unavailable()):
            return bad
        p = self.params
        a, b = _teacher_bounds(ctx)
        w = p["window_min"] * 60
        n = max(1, min(p["max_windows"], int((b - a) // w) + 1))
        step = (b - a) / n
        q = ("Find moments where a child gives a wrong or incomplete answer or move, and the teacher's next "
             "response. Classify the response: guides (asks a question or gives a hint so the child finds it), "
             "explains (explains why it is wrong), gives_answer (just states the right move), ignores. Only real "
             "episodes; return none if there are none.")
        eps, unverified = [], 0
        for i in range(n):
            text = llm.window_text(ctx.cues, a + i * step, a + (i + 1) * step)
            if len(text) < 200:
                continue
            ctx.say(f"  LLM ({llm.model_name()}) looking for wrong answers, part {i + 1} of {n}")
            try:
                out = llm.ask(SYSTEM, f"{q}\n\nTranscript:\n{text}", EPISODES, payload=text)
            except llm.OutboundRefused as e:
                return self.insufficient(str(e))
            except (llm.LLMUnavailable, ValueError, KeyError) as e:
                return self.insufficient(f"The LLM did not answer: {str(e)[:120]}")
            for e in out.get("episodes", []):
                t0 = llm.parse_mmss(e.get("time"))
                ok_c, _ = llm.verify_quote(e.get("child_quote", ""), ctx.cues, t0)
                ok_t, tt = llm.verify_quote(e.get("teacher_quote", ""), ctx.cues, t0)
                if ok_c and ok_t:
                    eps.append((tt, e))
                else:
                    unverified += 1
        if len(eps) < p["min_episodes"]:
            return self.insufficient(f"Only {len(eps)} checkable wrong-answer episode(s) found.",
                                     {"episodes": len(eps), "unverified": unverified})
        good = [x for x in eps if x[1]["response"] in ("guides", "explains")]
        share = len(good) / len(eps)
        score = 4 * share
        ev = []
        for t, e in sorted(eps, key=lambda x: x[0])[:5]:
            kind = "strength" if e["response"] in ("guides", "explains") else "concern"
            ev.append(Evidence(t, kind, f'{e["response"].replace("_", " ")}: child "{e["child_quote"][:80]}" → '
                                        f'teacher "{e["teacher_quote"][:120]}"'))
        return FactorResult(self.key, self.title, "assessed", round(score, 2), "medium",
                            f"{len(good)} of {len(eps)} wrong answers met with guidance or explanation.", ev,
                            {"episodes": len(eps), "guided_or_explained": len(good), "unverified": unverified,
                             "model": llm.model_name()})
