"""Render an assessment as Markdown. All text in it is already masked."""
from __future__ import annotations

from .factors.base import mmss

ICON = {"strength": "**Strength:**", "concern": "**Concern:**", "note": "**Note:**"}


def render(res: dict) -> str:
    o, c = res["overall"], res["class"]
    out = []
    if o["score"] is None:
        out.append("## Not enough evidence to rate this class")
    else:
        prov = " (provisional)" if o["provisional"] else ""
        out.append(f"## {o['label']}{prov} · {o['score']}/100")
        if o["provisional"]:
            out.append(f"_Based on {o['assessed']} factor(s) so far. More factors are being added; treat the "
                       f"label as a first indication._")
        elif o["margin"] is not None and o["margin"] < 3:
            out.append(f"_Close to a label boundary ({o['margin']} points away): "
                       f"low confidence in the exact label._")
    cov = c["coverage"]
    cov_txt = "" if cov["media_s"] is None else (
        f" · transcript covers {cov['ratio']:.0%} of the recording" + ("" if cov["covers_end"] else
                                                                       " (the end is missing)"))
    out.append(f"\n{c['minutes']} min · {c['children']} children speaking · {c['captions']} captions{cov_txt}")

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
