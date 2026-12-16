"""Fit factor weights and label cut-points to the labelled classes, and measure honestly how well that generalises.

uv run python scripts/calibrate.py --runs /data/runs/<run> [--write]

Works from an evaluation run's saved results (no re-run). Weights take values from STEPS. A coordinate search starts
from the weights in factors.yaml and keeps a change only if it raises the agreement on the training classes
(Spearman first, then leave-one-out label error), so it moves away from the starting weights only where the
data asks for it.

The honest figure is nested leave-one-out: for each class, weights AND cut-points are fitted on the other nine and
then the held-out class is labelled. Plain leave-one-out (cut-points only) on weights fitted to all ten is printed
too, but it has seen every class and is optimistic. With --write, the weights and cut-points fitted on all ten
classes go into factors.yaml. Prints numbers only.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rank_factors import gate, total  # noqa: E402
from run_eval import LABELS, classes, fit_cuts, spearman  # noqa: E402

from cqa2 import scoring  # noqa: E402

STEPS = [0, 5, 10, 15, 20]


GATES: dict = {}   # id(result) -> basic-standards gate; weights do not change it


def fit_quality(rows, weights) -> tuple[float, float]:
    """Higher is better: (Spearman, -mean label error with cut-points fitted on these same rows)."""
    t = [total(r, weights) for r, _ in rows]
    g = [x for _, x in rows]
    gt = [GATES[id(r)] for r, _ in rows]
    cuts = fit_cuts(list(zip(t, g, gt)))
    err = sum(abs(scoring.label_index(s, cuts, x) - y) for s, y, x in zip(t, g, gt)) / len(g)
    return spearman(t, g), -err


def search(rows, start: dict, keys: list[str], passes: int = 4) -> dict:
    w = dict(start)
    best = fit_quality(rows, w)
    for _ in range(passes):
        moved = False
        for k in keys:
            for v in STEPS:
                if v == w[k]:
                    continue
                trial = {**w, k: v}
                if sum(trial.values()) == 0:
                    continue
                q = fit_quality(rows, trial)
                if q > (best[0] + 0.02, best[1]) or (abs(q[0] - best[0]) <= 0.02 and q[1] > best[1] + 0.05):
                    w, best, moved = trial, q, True
        if not moved:
            break
    return w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True, help="an evaluation run folder (run_eval.py --out)")
    ap.add_argument("--data", default="/data/recordings")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    cfg = scoring.load_config()
    start = {k: v.get("weight", 1) for k, v in cfg["factors"].items() if v.get("enabled", True)}
    rows, names = [], []
    for cid, gold, _, _ in classes(Path(a.data)):
        p = Path(a.runs) / f"{cid}.json"
        if gold is not None and p.exists():
            rows.append((json.loads(p.read_text()), gold))
            names.append(cid)
            GATES[id(rows[-1][0])] = gate(rows[-1][0], cfg)
    # a factor assessed in fewer than half the classes cannot be fitted; it keeps its weight
    keys = [k for k in start if sum(any(f["key"] == k and f["status"] == "assessed" for f in r["factors"])
                                    for r, _ in rows) >= len(rows) / 2]
    golds = [g for _, g in rows]

    nested = []
    for i in range(len(rows)):
        train = rows[:i] + rows[i + 1:]
        w = search(train, start, keys)
        cuts = fit_cuts([(total(r, w), g, GATES[id(r)]) for r, g in train])
        nested.append(scoring.label_index(total(rows[i][0], w), cuts, GATES[id(rows[i][0])]))
    ex = sum(p == g for p, g in zip(nested, golds))
    wi = sum(abs(p - g) <= 1 for p, g in zip(nested, golds))

    final = search(rows, start, keys)
    t_final = [total(r, final) for r, _ in rows]
    cuts = [round(c, 1) for c in fit_cuts([(t, g, GATES[id(r)]) for t, (r, g) in zip(t_final, rows)])]
    t_start = [total(r, start) for r, _ in rows]

    print(f"{len(rows)} labelled classes; fitted factors: {len(keys)}")
    print(f"Starting weights:  Spearman {spearman(t_start, golds)}")
    print(f"Fitted on all 10:  Spearman {spearman(t_final, golds)}, cut-points {cuts}")
    print(f"Nested leave-one-out (weights and cut-points refitted without the held-out class): "
          f"exact {ex}/{len(rows)}, within one {wi}/{len(rows)}")
    print("Held-out predictions: " + ", ".join(f"{n} {LABELS[g]}->{LABELS[p]}" for n, g, p in zip(names, golds, nested)))
    print("\nweight changes (start -> fitted):")
    for k in start:
        if final[k] != start[k]:
            print(f"  {k:22s} {start[k]:3d} -> {final[k]:3d}")
    if a.write:
        text = scoring.CONFIG.read_text()
        for k, v in final.items():
            if v != start[k]:
                text = re.sub(rf"(\n  {k}:\n    enabled: \w+\n    weight: )\d+([^\n]*)",
                              lambda m, v=v, k=k: f"{m.group(1)}{v}  # fitted (scripts/calibrate.py); "
                                                  f"was {start[k]}", text)
        text = re.sub(r"^cut_points: .*$", f"cut_points: {cuts}", text, flags=re.M)
        scoring.CONFIG.write_text(text)
        print("Written to factors.yaml")


if __name__ == "__main__":
    main()
