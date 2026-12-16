"""Score the labelled classes under alternative weight settings, from an evaluation run's saved results.

uv run python scripts/what_if.py --runs /data/runs/<run> 'homework=5' 'homework=5,llm_opening=0' ...

Each argument is a set of weight changes on top of factors.yaml. Prints Spearman, exact and within-one labels with
cut-points fitted on all classes, and leave-one-out (cut-points refitted without the class). Numbers only.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rank_factors import gate, loo, total  # noqa: E402
from run_eval import LABELS, classes, fit_cuts, spearman  # noqa: E402

from cqa2 import scoring  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("changes", nargs="*")
    ap.add_argument("--runs", required=True, help="an evaluation run folder (run_eval.py --out)")
    ap.add_argument("--data", default="/data/recordings")
    a = ap.parse_args()
    cfg = scoring.load_config()
    base = {k: v.get("weight", 1) for k, v in cfg["factors"].items() if v.get("enabled", True)}
    rows, names = [], []
    for cid, gold, _, _ in classes(Path(a.data)):
        p = Path(a.runs) / f"{cid}.json"
        if gold is not None and p.exists():
            rows.append((json.loads(p.read_text()), gold))
            names.append(cid)
    golds = [g for _, g in rows]
    gates = [gate(r, cfg) for r, _ in rows]
    for ch in ["(factors.yaml)", *a.changes]:
        w = dict(base)
        if ch != "(factors.yaml)":
            for kv in ch.split(","):
                k, v = kv.split("=")
                w[k.strip()] = int(v)
        t = [total(r, w) for r, _ in rows]
        cuts = fit_cuts(list(zip(t, golds, gates)))
        pred = [scoring.label_index(s, cuts, gt) for s, gt in zip(t, gates)]
        ex, wi = loo(t, golds, gates)
        misses = ", ".join(f"{n}:{LABELS[g][0]}->{LABELS[p][0]}" for n, g, p in zip(names, golds, pred) if p != g)
        print(f"{ch:45s} rho {spearman(t, golds):5.2f}  in-sample {sum(p == g for p, g in zip(pred, golds))}/10  "
              f"LOO exact {ex}/10 within {wi}/10  misses: {misses}")


if __name__ == "__main__":
    main()
