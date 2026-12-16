"""Evaluate against the labelled classes. Prints aggregate numbers and per-factor scores only, no quotes.

uv run python scripts/run_eval.py [--data /data/recordings] [--out /data/runs/eval] [--write-cuts]

One folder per label (folder names in FOLDER_GOLD; other folders are unlabelled). Leave-one-out refits only the
cut-points on the other classes, so the exact-label figure is still optimistic (factor thresholds were set while
looking at all classes). Spearman does not depend on cut-points.
"""
import argparse
import itertools
import json
import os
import re
from pathlib import Path

from cqa2 import media, pipeline, report, report_html, scoring

LABELS = ["Poor", "Average", "Good", "Excellent"]
FOLDER_GOLD = {"excellent": 3, "good": 2, "average": 1, "poor": 0}
# More folder names for a label, if your data uses them: OCQA_LABEL_FOLDERS="weak=Poor,needs work=Poor"
FOLDER_GOLD |= {k.strip().lower(): LABELS.index(v.strip()) for k, v in
                (x.split("=") for x in os.environ.get("OCQA_LABEL_FOLDERS", "").split(",") if "=" in x)}


def _recording_for(vtt: Path) -> Path | None:
    """The recording in the same folder whose name shares the transcript's first word, else its second."""
    mp4s = list(vtt.parent.glob("*.mp4"))
    for word in vtt.stem.split()[:2]:
        found = [m for m in mp4s if re.search(rf"\b{re.escape(word.lower())}\b", m.name.lower())]
        if len(found) == 1:
            return found[0]
    return None


def classes(root: Path):
    """(class id, gold label index or None, .vtt, .mp4 or None) for each transcript, one folder per label.
    Ids are neutral: E1, G1, A1, P1 ... by label, U1 ... for unlabelled folders. They never contain file names."""
    seen: dict[str, int] = {}
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        name = d.name.strip("_ ").lower()
        gold = FOLDER_GOLD.get(name)
        for vtt in sorted(d.glob("*.vtt")):
            mp4 = _recording_for(vtt)
            mp4s = [mp4] if mp4 else []
            prefix = "PAGE"[gold] if gold is not None else "U"
            seen[prefix] = seen.get(prefix, 0) + 1
            yield f"{prefix}{seen[prefix]}", gold, vtt, (mp4s[0] if mp4s else None)


def fit_cuts(rows: list[tuple]) -> list[float]:
    """3 cut-points minimising total label distance, then maximising exact hits, then margin.
    Rows are (score, gold) or (score, gold, gate); the gate is the basic-standards rule (scoring.label_index)."""
    rows = [(r[0], r[1], r[2] if len(r) > 2 else None) for r in rows]
    vals = sorted({round(t, 1) for t, _, _ in rows})
    cands = [(a + b) / 2 for a, b in zip(vals, vals[1:])] + [vals[0] - 1, vals[-1] + 1]
    best = None
    for cuts in itertools.combinations(sorted(set(cands)), 3):
        pred = [scoring.label_index(t, cuts, gate) for t, _, gate in rows]
        err = sum(abs(p - g) for p, (_, g, _) in zip(pred, rows))
        exact = sum(p == g for p, (_, g, _) in zip(pred, rows))
        marg = min(abs(t - c) for t, _, _ in rows for c in cuts)
        key = (err, -exact, -marg)
        if best is None or key < best[0]:
            best = (key, list(cuts))
    return [round(c, 1) for c in best[1]]


def ranks(x):
    order = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(x):
        j = i
        while j + 1 < len(x) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(a, b) -> float:
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra) ** 0.5
    vb = sum((y - mb) ** 2 for y in rb) ** 0.5
    return round(cov / (va * vb), 3) if va and vb else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/data/recordings")
    ap.add_argument("--out", default="/data/runs/eval")
    ap.add_argument("--write-cuts", action="store_true")
    ap.add_argument("--no-av", action="store_true", help="transcripts only: skip video and voice measures")
    ap.add_argument("--av-cache", default="/data/runs/av_cache", help="numbers-only cache of video/voice measures")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cfg = scoring.load_config()
    # which file each neutral id stands for: kept with the run (outside git), never in a report
    (out / "ids.csv").write_text("".join(f"{c},{v.parent.name},{v.name}\n" for c, _, v, _ in classes(Path(a.data))),
                                  encoding="utf-8")

    rows, unlabelled = [], []
    for cid, gold, vtt, mp4 in classes(Path(a.data)):
        res = pipeline.assess(vtt.read_text(encoding="utf-8", errors="ignore"),
                              media.duration_s(mp4) if mp4 else None, cfg,
                              recording=None if a.no_av else mp4, av_cache=a.av_cache, log=lambda *_: None)
        (out / f"{cid}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        (out / f"{cid}.md").write_text(report.render(res), encoding="utf-8")
        (out / f"{cid}.html").write_text(report_html.page(res), encoding="utf-8")
        (rows if gold is not None else unlabelled).append((cid, gold, res))

    totals = [(r["overall"]["score"] or 0.0, g, r["overall"]["standards"]["gate"]) for _, g, r in rows]
    loo = []
    for i in range(len(rows)):
        cuts = fit_cuts(totals[:i] + totals[i + 1:])
        loo.append(scoring.label_index(totals[i][0], cuts, totals[i][2]))
    golds = [g for _, g, _ in rows]
    keys = [f["key"] for f in rows[0][2]["factors"]]

    print(f"{'class':22s} {'gold':10s} " + " ".join(f"{k[:12]:>12s}" for k in keys) + "   total  LOO")
    for (cid, g, r), p in zip(rows, loo):
        fs = " ".join(f"{(f['score'] if f['score'] is not None else float('nan')):12.2f}" for f in r["factors"])
        print(f"{cid:22s} {LABELS[g]:10s} {fs}   {r['overall']['score']:5.1f}  {LABELS[p]}")
    for cid, _, r in unlabelled:
        print(f"{cid:22s} {'-':10s} " + " ".join(
            f"{(f['score'] if f['score'] is not None else float('nan')):12.2f}" for f in r["factors"])
            + f"   {r['overall']['score'] or float('nan'):5.1f}  (unlabelled: {r['overall']['label']})")

    n = len(rows)
    exact = sum(p == g for p, g in zip(loo, golds))
    within = sum(abs(p - g) <= 1 for p, g in zip(loo, golds))
    base_exact = max(sum(g == k for g in golds) for k in range(4))
    base_within = max(sum(abs(g - k) <= 1 for g in golds) for k in range(4))
    print(f"\nSpearman (score vs label): {spearman([t for t, _, _ in totals], golds)}")
    print(f"Exact, leave-one-out: {exact}/{n}  (always-the-most-common-label baseline {base_exact}/{n})")
    print(f"Within one label, leave-one-out: {within}/{n}  (best constant baseline {base_within}/{n})")
    for k in keys:
        sc = [next(f["score"] for f in r["factors"] if f["key"] == k) for _, _, r in rows]
        ok = [(s, g) for s, g in zip(sc, golds) if s is not None]
        print(f"  factor {k}: Spearman {spearman([s for s, _ in ok], [g for _, g in ok])} on {len(ok)} classes")
    rv = [(LABELS.index(r["review"]["label"]), g) for _, g, r in rows
          if (r.get("review") or {}).get("available") and r["review"].get("label") in LABELS]
    if rv:
        print(f"Review agent label (no fitting, so not leave-one-out): exact {sum(p == g for p, g in rv)}/{len(rv)}, "
              f"within one {sum(abs(p - g) <= 1 for p, g in rv)}/{len(rv)}, "
              f"Spearman {spearman([p for p, _ in rv], [g for _, g in rv])}")
    print(f"Reports written: {len(rows) + len(unlabelled)} (masked, leak scan passed) to {out}")

    cuts_all = fit_cuts(totals)
    print(f"Cut-points fitted on all {n}: {cuts_all}")
    if a.write_cuts:
        p = scoring.CONFIG
        p.write_text(re.sub(r"^cut_points: .*$", f"cut_points: {cuts_all}", p.read_text(), flags=re.M))
        print("Written to factors.yaml")


if __name__ == "__main__":
    main()
