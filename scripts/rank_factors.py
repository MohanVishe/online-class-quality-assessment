"""Rank the factors by how much they help detection, from an evaluation run's saved results (no re-run).

uv run python scripts/rank_factors.py --runs /data/runs/<run> [--data /data/recordings]

For each factor:
- alone: Spearman of its own 0-4 score against the gold label, on the classes where it was assessed;
- drop-one: the class score's Spearman, and leave-one-out exact / within-one, with that factor removed
  (weights renormalised exactly as scoring.combine does). A factor whose removal *raises* these hurts detection.
Ten classes: one class moves Spearman by ~0.1, so read the table as a direction, not a measurement. The weights
and thresholds were set while looking at these same classes. Prints numbers only.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_eval import classes, fit_cuts, spearman  # noqa: E402

from cqa2 import scoring  # noqa: E402


def total(res: dict, weights: dict, drop: str | None = None) -> float:
    fs = [f for f in res["factors"] if f["status"] == "assessed" and f["key"] != drop and f["key"] in weights]
    w = sum(weights[f["key"]] for f in fs)
    return 25 * sum(weights[f["key"]] * f["score"] for f in fs) / w if w else 0.0


def gate(res: dict, cfg: dict) -> str | None:
    return scoring.standards(res["factors"], cfg)["gate"]


def loo(totals: list[float], golds: list[int], gates: list | None = None) -> tuple[int, int]:
    rows = list(zip(totals, golds, gates or [None] * len(totals)))
    ex = wi = 0
    for i in range(len(rows)):
        cuts = fit_cuts(rows[:i] + rows[i + 1:])
        p = scoring.label_index(rows[i][0], cuts, rows[i][2])
        ex += p == golds[i]
        wi += abs(p - golds[i]) <= 1
    return ex, wi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True, help="an evaluation run folder (run_eval.py --out)")
    ap.add_argument("--data", default="/data/recordings")
    a = ap.parse_args()
    cfg = scoring.load_config()
    weights = {k: v.get("weight", 1) for k, v in cfg["factors"].items() if v.get("enabled", True)}
    rows = []
    for cid, gold, _, _ in classes(Path(a.data)):
        p = Path(a.runs) / f"{cid}.json"
        if gold is not None and p.exists():
            rows.append((json.loads(p.read_text()), gold))
    golds = [g for _, g in rows]
    gates = [gate(r, cfg) for r, _ in rows]
    base = [total(r, weights) for r, _ in rows]
    bex, bwi = loo(base, golds, gates)
    print(f"{len(rows)} labelled classes. All factors: Spearman {spearman(base, golds)}, LOO exact {bex}, within {bwi}")
    print(f"{'factor':22s} {'w':>3s} {'n':>3s} {'alone':>6s} {'drop: rho':>10s} {'d_rho':>6s} {'exact':>6s} {'within':>7s}")
    out = []
    for k in weights:
        sc = [(next((f["score"] for f in r["factors"] if f["key"] == k and f["status"] == "assessed"), None), g)
              for r, g in rows]
        ok = [(s, g) for s, g in sc if s is not None]
        alone = spearman([s for s, _ in ok], [g for _, g in ok]) if len(ok) >= 4 else float("nan")
        t = [total(r, weights, drop=k) for r, _ in rows]
        rho = spearman(t, golds)
        ex, wi = loo(t, golds, gates)
        out.append((k, weights[k], len(ok), alone, rho, rho - spearman(base, golds), ex, wi))
    for k, w, n, al, rho, d, ex, wi in sorted(out, key=lambda x: x[5]):
        print(f"{k:22s} {w:3d} {n:3d} {al:6.2f} {rho:10.2f} {d:+6.2f} {ex:6d} {wi:7d}")
    print("d_rho < 0: removing the factor lowers agreement (it helps). d_rho > 0: it hurts.")
    print(f"Cut-points fitted on all {len(rows)} with these weights: {fit_cuts(list(zip(base, golds, gates)))}")


if __name__ == "__main__":
    main()
