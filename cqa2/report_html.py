"""Render an assessment as one self-contained HTML page (no scripts, no external fonts or files).

Read like a reviewer's scoresheet: the verdict on the label scale, the class timeline with every piece of evidence
at its minute, then each factor with its score and its timestamped quotes. All text in it is already masked; it is
escaped here all the same.
"""

from __future__ import annotations

from html import escape

from . import scoring
from .factors.base import mmss

LABELS = ["Poor", "Average", "Good", "Excellent"]

CSS = """
.ocqa{--bg:#fafafa;--card:#fff;--raised:#f4f4f5;--line:rgba(23,23,23,.08);--t1:#171717;--t2:#525252;--t3:#737373;
 --acc:#2f6b4f;--acc-soft:rgba(47,107,79,.12);--pos:#16a34a;--neg:#dc2626;
 font:14px/1.5 "IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--t1);background:var(--bg);
 padding:24px;border-radius:16px;max-width:1120px;margin:0 auto;font-variant-numeric:tabular-nums}
.ocqa *{box-sizing:border-box}
.ocqa .mono{font-family:"IBM Plex Mono",ui-monospace,"SFMono-Regular",Menlo,Consolas,monospace;font-size:12px}
.ocqa .muted{color:var(--t3)} .ocqa .sec{color:var(--t2)}
.ocqa .card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px}
.ocqa .stack>*+*{margin-top:16px}
.ocqa h2{font-size:32px;line-height:1.2;font-weight:500;margin:0}
.ocqa h3{font-size:16px;font-weight:500;margin:0 0 12px}
.ocqa .head{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr);gap:24px;align-items:end}
.ocqa .score{font-size:16px;color:var(--t2);margin-left:8px}
.ocqa .note{margin:8px 0 0;color:var(--t2)}
.ocqa .scale{position:relative;height:56px}
.ocqa .scale .bands{display:flex;height:8px;border-radius:4px;overflow:hidden;margin-top:24px}
.ocqa .scale .bands span{height:100%;background:var(--raised);border-right:2px solid var(--card)}
.ocqa .scale .bands span.on{background:var(--acc)}
.ocqa .scale .names{display:flex;margin-top:8px}
.ocqa .scale .names span{font-size:12px;color:var(--t3)} .ocqa .scale .names span.on{color:var(--t1)}
.ocqa .scale .pin{position:absolute;top:0;transform:translateX(-50%);text-align:center}
.ocqa .scale .pin i{display:block;width:2px;height:20px;background:var(--t1);margin:0 auto}
.ocqa .t{display:inline-block;padding:0 6px;border-radius:4px;background:var(--raised);color:var(--t2);margin-right:8px}
.ocqa .legend{display:flex;gap:16px;font-size:12px;color:var(--t3);margin-bottom:8px}
.ocqa .dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:1px}
.ocqa .s{background:var(--pos)} .ocqa .c{background:var(--neg)} .ocqa .n{background:var(--t3)}
.ocqa table{width:100%;border-collapse:collapse}
.ocqa td,.ocqa th{padding:8px 8px;border-top:1px solid var(--line);vertical-align:top;text-align:left}
.ocqa th{font-weight:500;color:var(--t3);font-size:12px;border-top:0}
.ocqa td.num,.ocqa th.num{text-align:right;white-space:nowrap}
.ocqa .bar{height:6px;border-radius:3px;background:var(--raised);width:120px;margin:8px 0 4px auto}
.ocqa .bar b{display:block;height:100%;border-radius:3px;background:var(--t2)}
.ocqa details summary{cursor:pointer;list-style:none;color:var(--t1)}
.ocqa details summary::-webkit-details-marker{display:none}
.ocqa details summary:focus-visible{outline:2px solid var(--acc);outline-offset:2px;border-radius:4px}
.ocqa details[open] summary .chev{transform:rotate(90deg)}
.ocqa .chev{display:inline-block;width:12px;color:var(--t3);transition:transform .15s ease}
.ocqa ul.ev{list-style:none;margin:8px 0 4px;padding:0}
.ocqa ul.ev li{padding:4px 0;color:var(--t2)} .ocqa ul.ev li .dot{margin-right:8px}
.ocqa tr.off td{color:var(--t3)}
.ocqa .two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.ocqa .rv ul{margin:4px 0 0;padding-left:18px;color:var(--t2)}
.ocqa svg text{font-family:"IBM Plex Mono",ui-monospace,Menlo,Consolas,monospace;font-size:11px;fill:#737373}
@media (max-width:720px){.ocqa .head,.ocqa .two{grid-template-columns:1fr}.ocqa .bar{width:72px}}
.dark .ocqa{--bg:#141415;--card:#19191b;--raised:#232325;--line:rgba(237,237,237,.08);--t1:#ededed;--t2:#a1a1a6;
 --t3:#85858b;--acc:#4f9a76;--pos:#4cc38a;--neg:#e5484d}
"""

KIND = {"strength": "s", "concern": "c"}


def _scale(o: dict, cuts: list[float]) -> str:
    idx = LABELS.index(o["label"]) if o["label"] in LABELS else -1
    edges = [0, *cuts, 100]
    bands = "".join(
        f'<span style="width:{edges[i + 1] - edges[i]:.1f}%" class="{"on" if i == idx else ""}"></span>' for i in range(4)
    )
    names = "".join(
        f'<span style="width:{edges[i + 1] - edges[i]:.1f}%" class="{"on" if i == idx else ""}">{LABELS[i]}</span>'
        for i in range(4)
    )
    pin = (
        (
            f'<div class="pin" style="left:{min(max(o["score"], 1), 99):.1f}%"><span class="mono">{o["score"]}</span>'
            f"<i></i></div>"
        )
        if o["score"] is not None
        else ""
    )
    return (
        f'<div class="scale" role="img" aria-label="Score {o["score"]} of 100">{pin}<div class="bands">{bands}'
        f'</div><div class="names">{names}</div></div>'
    )


def _timeline(factors: list[dict], minutes: float) -> str:
    rows = [f for f in factors if f["status"] == "assessed" and any(e["time"] for e in f["evidence"])]
    if not rows or not minutes:
        return ""
    w, left, rh = 1000, 260, 22
    h = 28 + rh * len(rows)
    span = max(1.0, minutes * 60)
    x = lambda t: left + (w - left - 12) * min(max(t, 0), span) / span  # noqa: E731
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Evidence over the class">']
    step = 5 if minutes <= 60 else 10
    for m in range(0, int(minutes) + 1, step):
        out.append(
            f'<line x1="{x(m * 60):.1f}" x2="{x(m * 60):.1f}" y1="16" y2="{h}" stroke="rgba(115,115,115,.18)"/>'
            f'<text x="{x(m * 60):.1f}" y="11" text-anchor="middle">{m}m</text>'
        )
    colors = {"strength": "#16a34a", "concern": "#dc2626"}
    for i, f in enumerate(rows):
        y = 28 + rh * i + rh / 2 - 4
        out.append(
            f'<text x="0" y="{y + 4:.1f}" style="font-family:inherit;font-size:12px;fill:#525252">'
            f"{escape(f['title'] if len(f['title']) <= 38 else f['title'][:37] + '…')}</text>"
        )
        out.append(f'<line x1="{left}" x2="{w - 12}" y1="{y:.1f}" y2="{y:.1f}" stroke="rgba(115,115,115,.18)"/>')
        for e in f["evidence"]:
            if e["time"]:
                c = colors.get(e["kind"], "#a3a3a3")
                out.append(
                    f'<circle cx="{x(e["time"]):.1f}" cy="{y:.1f}" r="4" fill="{c}"><title>{mmss(e["time"])} '
                    f"{escape(e['text'][:140])}</title></circle>"
                )
    out.append("</svg>")
    return "".join(out)


def _factor_rows(factors: list[dict], weights: dict) -> str:
    rows = sorted(factors, key=lambda f: (f["status"] != "assessed", -weights.get(f["key"], 0)))
    out = []
    for f in rows:
        w = weights.get(f["key"], 0)
        if f["status"] != "assessed":
            out.append(
                f'<tr class="off"><td>{escape(f["title"])}<div>{escape(f["summary"])}</div></td>'
                f'<td class="num mono">not assessed</td><td class="num mono">{w}</td></tr>'
            )
            continue
        ev = "".join(
            f'<li><span class="dot {KIND.get(e["kind"], "n")}"></span>'
            + (f'<span class="t mono">{mmss(e["time"])}</span>' if e["time"] else "")
            + f"{escape(e['text'])}</li>"
            for e in f["evidence"]
        )
        out.append(
            f'<tr><td><details><summary><span class="chev">›</span>{escape(f["title"])}</summary>'
            f'<div class="sec" style="margin-top:4px">{escape(f["summary"])}</div><ul class="ev">{ev}</ul></details></td>'
            f'<td class="num"><span class="mono">{f["score"]:.1f} / 4</span>'
            f'<div class="bar"><b style="width:{25 * f["score"]:.0f}%"></b></div>'
            f'<div class="muted mono">{escape(f["confidence"])} confidence</div></td>'
            f'<td class="num mono">{w}</td></tr>'
        )
    return "".join(out)


def _review(rv: dict) -> str:
    if not rv.get("available"):
        return ""
    li = lambda xs: "".join(f"<li>{escape(x)}</li>" for x in xs)  # noqa: E731
    doubts = "".join(
        f"<li><span class='mono'>{escape(k)}</span>: {escape(v)}</li>" for k, v in (rv.get("doubted_factors") or {}).items()
    )
    return (
        f'<div class="card rv"><h3>Second reviewer: {escape(str(rv.get("label")))}'
        f' <span class="muted mono">{escape(str(rv.get("model")))}, {escape(str(rv.get("confidence")))} confidence'
        f'</span></h3><p class="sec" style="margin:0 0 12px">{escape(rv.get("rationale", ""))}</p>'
        f'<div class="two"><div><div>Strengths</div><ul>{li(rv.get("strengths", []))}</ul></div>'
        f"<div><div>To improve</div><ul>{li(rv.get('improvements', []))}</ul></div></div>"
        + (f'<div style="margin-top:12px">Doubted factors<ul>{doubts}</ul></div>' if doubts else "")
        + '<p class="muted" style="margin:12px 0 0">An LLM reads the factor results and evidence. Shown beside '
        "the score; it does not change it.</p></div>"
    )


def render_html(res: dict, cfg: dict | None = None) -> str:
    cfg = cfg or scoring.load_config()
    weights = {k: v.get("weight", 1) for k, v in cfg["factors"].items()}
    o, c = res["overall"], res["class"]
    cov = c["coverage"]
    meta = [f"{c['minutes']} min", f"{c['children']} children speaking", f"{c['captions']} captions"]
    if cov.get("media_s"):
        meta.append(
            f"transcript covers {cov['ratio']:.0%} of the recording"
            + ("" if cov.get("covers_end", True) else ", the end is missing")
        )
    if o["score"] is None:
        verdict, note = "Not enough evidence to rate this class", ""
    else:
        verdict = f'{escape(o["label"])}<span class="score mono">{o["score"]} / 100</span>'
        note = (
            o["language_note"]
            if o.get("language_note")
            else "Based on few factors so far: a first indication."
            if o["provisional"]
            else f"Close to a label boundary ({o['margin']} points away): low confidence in the exact label."
            if o["margin"] is not None and o["margin"] < 3
            else f"{o['assessed']} of {o['enabled']} factors assessed; the rest had too little evidence and do not count."
        )
    std = scoring.standards_note(o) if o["score"] is not None else ""
    src = (res.get("source") or {}).get("source", "")
    tl = _timeline(res["factors"], c["minutes"])
    return (
        f'<style>{CSS}</style><div class="ocqa"><div class="stack">'
        f'<div class="card head"><div><div class="muted">Class rating</div><h2>{verdict}</h2>'
        f'<p class="note">{escape(note)}</p>'
        + (f'<p class="note">{escape(std)}</p>' if std else "")
        + f"</div>{_scale(o, cfg['cut_points']) if o['score'] is not None else ''}</div>"
        f'<div class="sec mono">{escape(" · ".join(meta))}{" · " + escape(src) if src else ""}</div>'
        + (
            f'<div class="card"><h3>Evidence through the class</h3><div class="legend"><span><span class="dot s"></span>'
            f'strength</span><span><span class="dot c"></span>concern</span><span><span class="dot n"></span>note</span>'
            f"</div>{tl}</div>"
            if tl
            else ""
        )
        + _review(res.get("review") or {})
        + '<div class="card"><h3>Factors</h3><table><thead><tr><th>Factor and evidence</th><th class="num">Score</th>'
        f'<th class="num">Weight</th></tr></thead><tbody>{_factor_rows(res["factors"], weights)}</tbody></table></div>'
        f'<p class="muted">Names are replaced by Teacher_01, Student_NN and Name_NN before analysis. Privacy check: '
        f"{escape(res['privacy']['leak_scan'])}. Processed on this machine in {res['seconds']} s.</p>"
        "</div></div>"
    )


def page(res: dict) -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width,initial-scale=1"><title>Class assessment</title></head>'
        f'<body style="margin:0;background:#fafafa;padding:24px 0">{render_html(res)}</body></html>'
    )
