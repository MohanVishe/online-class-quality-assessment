"""Review agent: an LLM reads every factor's result and masked evidence, like a second reviewer.

Two plain calls, no agent framework:
1. critique: for each factor, is its evidence convincing for what it claims? Flags likely false positives.
2. summary: strengths, improvements, and the agent's own label with its reasons.

It never changes the code's score or label. Its label is reported beside them and evaluated on its own
(scripts/run_eval.py), so it is visible whether the agent adds anything. Input is masked text only.
"""
from __future__ import annotations

import json

from . import llm

SYSTEM = ("You are a senior reviewer of online chess classes for children. You check an automated assessment. "
          "Names are pseudonyms. Base every statement on the evidence given; do not invent events. Expressions and "
          "loudness are not evidence of learning. Missing evidence is not a failure.")

CRITIQUE = {
    "type": "object",
    "properties": {"factors": {"type": "array", "items": {
        "type": "object",
        "properties": {"key": {"type": "string"},
                       "verdict": {"type": "string", "enum": ["supported", "doubtful"]},
                       "why": {"type": "string"}},
        "required": ["key", "verdict", "why"]}}},
    "required": ["factors"],
}

SUMMARY = {
    "type": "object",
    "properties": {
        "label": {"type": "string", "enum": ["Poor", "Average", "Good", "Excellent"]},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "strengths": {"type": "array", "maxItems": 3, "items": {"type": "string"}},
        "improvements": {"type": "array", "maxItems": 3, "items": {"type": "string"}},
        "rationale": {"type": "string"},
    },
    "required": ["label", "confidence", "strengths", "improvements", "rationale"],
}

LABELS = ("Excellent: strong teaching, inclusive participation, responsive to what children show. "
          "Good: clear, well-managed, regular interaction, checks understanding, positive. "
          "Average: understandable but limited interaction, checks or adaptation. "
          "Poor: major weaknesses in participation, clarity, checks for understanding, or delivery.")


def _digest(res: dict, max_ev: int = 3) -> list[dict]:
    out = []
    for f in res["factors"]:
        d = {"key": f["key"], "title": f["title"], "status": f["status"], "summary": f["summary"][:200]}
        if f["status"] == "assessed":
            d["score_0_4"] = f["score"]
            d["evidence"] = [f'{e["time"]} {e["kind"]}: {e["text"][:180]}' for e in f["evidence"][:max_ev]]
        out.append(d)
    return out


def review(res: dict) -> dict:
    """Returns {"available": bool, ...}. Never raises for LLM problems."""
    if not llm.available():
        return {"available": False, "why": "No LLM configured."}
    digest = _digest(res)
    # class-derived text: summaries (some are LLM reasons) and the masked quotes in the evidence
    payload = "\n".join([d["summary"] for d in digest] + [e for d in digest for e in d.get("evidence", [])])
    try:
        crit = llm.ask(SYSTEM, "For each assessed factor below, say whether its evidence convincingly shows what "
                               "its score claims (supported) or not (doubtful: e.g. the quotes are about something "
                               "else, or too thin). One short sentence each.\n\n" + json.dumps(
                                   [d for d in digest if d["status"] == "assessed"], ensure_ascii=False),
                       CRITIQUE, num_ctx=12288, payload=payload)
        doubts = {c["key"]: c["why"] for c in crit.get("factors", []) if c.get("verdict") == "doubtful"}
        summ = llm.ask(SYSTEM, f"Label definitions: {LABELS}\n\nFactor results (0-4 each) and evidence:\n"
                               + json.dumps(digest, ensure_ascii=False)
                               + "\n\nFactors a first review doubted: " + json.dumps(doubts, ensure_ascii=False)
                               + "\n\nGive the class label you would assign, your confidence, up to 3 strengths "
                                 "and 3 concrete improvements for the teacher, and a short rationale.",
                       SUMMARY, num_ctx=12288, payload="\n".join([payload, *doubts.values()]))
    except (llm.LLMUnavailable, llm.OutboundRefused, ValueError, KeyError) as e:
        return {"available": False, "why": str(e)[:200]}
    for k in ("rationale",):
        if llm.outbound_problems(summ.get(k, "")):
            summ[k] = "(withheld: the text contained a possible name)"
    return {"available": True, "model": llm.model_name(), "label": summ.get("label"),
            "confidence": summ.get("confidence"), "strengths": summ.get("strengths", []),
            "improvements": summ.get("improvements", []), "rationale": summ.get("rationale", ""),
            "doubted_factors": doubts}
