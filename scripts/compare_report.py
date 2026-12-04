"""Compare the model's rating with the expected rating for every labelled class, with the reasons for each miss.

uv run python scripts/compare_report.py [--runs /data/runs/eval_v3] [--out /data/runs/compare.md] [--numbers docs/x.md]

From an evaluation run's saved results (no re-run), scored with the weights and cut-points now in factors.yaml:
- per class: what was extracted (length, children, captions, coverage, key measurements), predicted vs expected
  label, and the score broken down by factor (score 0-4, weight, points it contributes to the 0-100 total);
- for a miss: the factors that pulled it furthest the wrong way, measured against the other classes with the same
  expected label, with each factor's own summary;
- a final table, and the leave-one-out label (cut-points refitted without the class) beside the in-sample one.

--out holds factor summaries, which can quote the masked transcript, so it stays under runs/ (never in git).
--numbers writes a copy with numbers and factor names only, safe for the repository's docs.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rank_factors import gate, total  # noqa: E402
from run_eval import LABELS, classes, fit_cuts, spearman  # noqa: E402

from cqa2 import scoring  # noqa: E402

KEY_METRICS = {"participation": ["child_word_share", "longest_gap_min"],
               "individual_attention": ["named_exchanges_per_10min"],
               "understanding": ["whole_class_per_10min", "reasoning_per_10min", "corrective_per_10min"],
               "voice_energy": ["teacher_wpm", "pitch_sd_semitones"],
               "background": ["background_share"], "camera_face": ["camera_off_share", "face_visible_share"]}


def points(res: dict, weights: dict) -> dict:
    fs = [f for f in res["factors"] if f["status"] == "assessed" and weights.get(f["key"], 0) > 0]
    w = sum(weights[f["key"]] for f in fs) or 1
    return {f["key"]: 25 * weights[f["key"]] * f["score"] / w for f in fs}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="/data/runs/eval_v3")
    ap.add_argument("--data", default="/data/recordings")
    ap.add_argument("--out", default="/data/runs/compare.md")
    ap.add_argument("--numbers", default=None)
    a = ap.parse_args()
    cfg = scoring.load_config()
    weights = {k: v.get("weight", 1) for k, v in cfg["factors"].items() if v.get("enabled", True)}
    cuts = cfg["cut_points"]
    rows = []
    for cid, gold, _, _ in classes(Path(a.data)):
        p = Path(a.runs) / f"{cid}.json"
        if p.exists():
            rows.append((cid, gold, json.loads(p.read_text())))
    lab = [(c, g, r) for c, g, r in rows if g is not None]
    tot = {c: total(r, weights) for c, _, r in rows}
    gt = {c: gate(r, cfg) for c, _, r in rows}
    pred = {c: scoring.label_index(tot[c], cuts, gt[c]) for c, _, _ in rows}
    loo = {}
    for i, (c, _g, _) in enumerate(lab):
        others = [(tot[o], og, gt[o]) for j, (o, og, _) in enumerate(lab) if j != i]
        loo[c] = scoring.label_index(tot[c], fit_cuts(others), gt[c])
    by_gold = {}
    for _c, g, r in lab:
        by_gold.setdefault(g, []).append(r)

    full, nums = [], []
    head = (f"# Predicted vs expected rating\n\nWeights and cut-points from `factors.yaml` (cut-points {cuts}). "
            f"Run: `{a.runs}`. 'Leave-one-out' refits only the cut-points without the class; the weights were "
            f"fitted on all labelled classes (see `scripts/calibrate.py` for the nested figure).\n")
    full.append(head)
    nums.append(head)
    table = ["| Class | Expected | Predicted | Score | Leave-one-out | Result |", "|---|---|---|---|---|---|"]
    for c, g, _r in rows:
        res = ("match" if pred[c] == g else "off by one" if abs(pred[c] - g) == 1 else "off by two+") if g is not None \
            else "unlabelled"
        table.append(f"| {c} | {LABELS[g] if g is not None else '-'} | {LABELS[pred[c]]} | {tot[c]:.1f} | "
                     f"{LABELS[loo[c]] if c in loo else '-'} | {res} |")
    gl = [g for _, g, _ in lab]
    summary = (f"\nSpearman {spearman([tot[c] for c, _, _ in lab], gl)} · exact {sum(pred[c] == g for c, g, _ in lab)}"
               f"/{len(lab)} · within one {sum(abs(pred[c] - g) <= 1 for c, g, _ in lab)}/{len(lab)} · "
               f"leave-one-out exact {sum(loo[c] == g for c, g, _ in lab)}/{len(lab)}, within one "
               f"{sum(abs(loo[c] - g) <= 1 for c, g, _ in lab)}/{len(lab)}\n")
    for block in (full, nums):
        block += ["## Summary\n", *table, summary]

    for c, g, r in rows:
        cl, pts = r["class"], points(r, weights)
        std = scoring.standards(r["factors"], cfg)
        f_by = {f["key"]: f for f in r["factors"]}
        info = (f"{cl['minutes']} min · {cl['children']} children speaking · {cl['captions']} captions · transcript "
                f"covers {cl['coverage']['ratio']:.0%} of the recording" if cl["coverage"].get("ratio") else
                f"{cl['minutes']} min · {cl['children']} children speaking · {cl['captions']} captions")
        metrics = []
        for k, ms in KEY_METRICS.items():
            f = f_by.get(k)
            if f and f["status"] == "assessed":
                metrics += [f"{m} {f['metrics'][m]}" for m in ms if m in f["metrics"]]
        sec = [f"\n## {c}: expected {LABELS[g] if g is not None else '-'}, predicted {LABELS[pred[c]]} "
               f"({tot[c]:.1f})\n", f"Extracted: {info}.  ", f"Key measurements: {', '.join(metrics)}.  ",
               "Basic standards: " + (f"failed {', '.join(std['failed'])} (rated Average at best)" if std["failed"]
                                      else "all passed (rated Average at least)" if std["gate"] == "floor"
                                      else "not all assessed") + ".\n",
               "| Factor | Score 0-4 | Weight | Points |", "|---|---|---|---|"]
        for f in r["factors"]:
            w = weights.get(f["key"], 0)
            s = f"{f['score']:.2f}" if f["status"] == "assessed" else "not assessed"
            sec.append(f"| {f['key']} | {s} | {w} | {pts.get(f['key'], 0):.1f} |")
        why_full, why_nums = [], []
        if g is not None and pred[c] != g:
            peers = [p for p in by_gold[g] if p is not r]
            direction = -1 if pred[c] < g else 1        # too low: look for factors below the peers
            diffs = []
            wsum = sum(weights[f["key"]] for f in r["factors"] if f["status"] == "assessed"
                       and weights.get(f["key"], 0) > 0) or 1
            for f in r["factors"]:
                if f["status"] != "assessed" or not weights.get(f["key"]):
                    continue
                ps = [next((x["score"] for x in p["factors"] if x["key"] == f["key"] and x["status"] == "assessed"),
                           None) for p in peers]
                ps = [x for x in ps if x is not None]
                if ps:
                    d = 25 * weights[f["key"]] * (f["score"] - sum(ps) / len(ps)) / wsum
                    diffs.append((d, f, sum(ps) / len(ps)))
            worst = sorted([x for x in diffs if x[0] * direction > 0], key=lambda x: -abs(x[0]))[:3]
            lead = (f"\n**Why it is {'lower' if direction < 0 else 'higher'} than expected** (against the other "
                    f"{LABELS[g]} class{'es' if len(peers) > 1 else ''}):")
            why_full.append(lead)
            why_nums.append(lead)
            for d, f, avg in worst:
                why_nums.append(f"- {f['key']}: {f['score']:.2f} vs {avg:.2f} for the peers ({d:+.1f} points)")
                why_full.append(f"- {f['key']}: {f['score']:.2f} vs {avg:.2f} for the peers ({d:+.1f} points). "
                                f"{f['summary']}")
        full += sec + why_full
        nums += sec + why_nums

    Path(a.out).write_text("\n".join(full) + "\n", encoding="utf-8")
    print("\n".join(nums[:len(table) + 4]))
    print(f"Full report (masked, local only): {a.out}")
    if a.numbers:
        Path(a.numbers).write_text("\n".join(nums) + "\n", encoding="utf-8")
        print(f"Numbers-only copy: {a.numbers}")


if __name__ == "__main__":
    main()
