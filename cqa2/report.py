"""Render an assessment as Markdown. All text in it is already masked."""
from __future__ import annotations

from .factors.base import mmss
from .scoring import standards_note

ICON = {"strength": "**Strength:**", "concern": "**Concern:**", "note": "**Note:**"}


def render(res: dict) -> str:
    o, c = res["overall"], res["class"]
    out = []
    if o["score"] is None:
        out.append("## Not enough evidence to rate this class")
    else:
        prov = " (provisional)" if o["provisional"] else ""
        out.append(f"## {o['label']}{prov} · {o['score']}/100")
        if o.get("language_note"):
            out.append(f"_{o['language_note']}_")
        elif o["provisional"]:
            out.append(f"_Based on {o['assessed']} factor(s) so far. More factors are being added; treat the "
                       f"label as a first indication._")
        elif o["margin"] is not None and o["margin"] < 3:
            out.append(f"_Close to a label boundary ({o['margin']} points away): "
                       f"low confidence in the exact label._")
        if standards_note(o):
            out.append(standards_note(o))
    cov = c["coverage"]
    cov_txt = "" if cov["media_s"] is None else (
        f" · transcript covers {cov['ratio']:.0%} of the recording" + ("" if cov["covers_end"] else
                                                                       " (the end is missing)"))
    out.append(f"\n{c['minutes']} min · {c['children']} children speaking · {c['captions']} captions{cov_txt}")
    src = res.get("source", {})
    if src.get("asr_model"):
        out.append(f"\n_No Zoom transcript: speech transcribed locally ({src['asr_model']} on "
                   f"{src['asr_device']}, language {src['language']}) and {src['voices']} voices told apart by "
                   f"sound. Children with "
                   f"similar voices may be merged, so per-child counts are approximate._")

    rv = res.get("review") or {}
    if rv.get("available"):
        out.append(f"\n### Second reviewer (LLM, {rv['model']}): {rv['label']} · confidence {rv['confidence']}")
        out.append("_Reported beside the score; it does not change it._ " + rv.get("rationale", ""))
        out += [f"- **Strength:** {x}" for x in rv.get("strengths", [])]
        out += [f"- **To improve:** {x}" for x in rv.get("improvements", [])]
        out += [f"- **Doubted factor:** {k}: {v}" for k, v in rv.get("doubted_factors", {}).items()]

    for f in res["factors"]:
        out.append(f"\n### {f['title']}")
        if f["status"] != "assessed":
            out.append(f"**Not assessed:** {f['summary']}")
            continue
        out.append(f"**{f['score']:.1f} / 4** · confidence {f['confidence']}  \n{f['summary']}")
        for e in f["evidence"]:
            t = f"`{mmss(e['time'])}` " if e["time"] else ""
            out.append(f"- {ICON.get(e['kind'], '')} {t}{e['text']}")
    out.append("\n---\n_Names are replaced by Teacher_01 / Student_NN / Name_NN before analysis. "
               f"Privacy check: {res['privacy']['leak_scan']}. Processed locally in {res['seconds']} s._")
    return "\n".join(out)
