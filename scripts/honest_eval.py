"""How well does the class score generalise? Leave-one-out with every data-driven choice made inside the fold.

uv run python scripts/honest_eval.py --runs /data/runs/<eval run> [--data /data/recordings]

Works from an evaluation run's saved results (no re-run). Prints numbers only, no class text.

Two choices were made by looking at the labelled classes, and this script repeats them inside each fold:
- context-only factors: a factor whose own Spearman with the label is below CONTEXT_RHO is set to weight 0
  (the rule behind the four weight-0 factors in factors.yaml), starting from the weights before that ranking;
- the label cut-points (run_eval.fit_cuts).
The basic-standards rule (which four factors, minimum score 2) was written after reading why the Poor classes were
rated Poor. No script can redo that choice inside a fold, so every result is shown with and without the rule.

Also prints: what the rule alone predicts with no score, a bootstrap 95% interval and a permutation p-value for
the in-sample Spearman, and the held-out Spearman (each class scored with weights chosen without it).
"""
import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rank_factors import gate, total  # noqa: E402
from run_eval import LABELS, classes, fit_cuts, spearman  # noqa: E402

from cqa2 import scoring  # noqa: E402

# Weights before the factor ranking (commit c5a15ae) set these four to 0.
PRE_RANKING = {"individual_attention": 20, "lighting": 5, "warmth": 5, "llm_tone": 10}
CONTEXT_RHO = 0.10
SEED = 7


def factor_score(res: dict, key: str):
    return next((f["score"] for f in res["factors"] if f["key"] == key and f["status"] == "assessed"), None)


def select_weights(train, start: dict) -> dict:
    """The context-only rule, on the training classes only."""
    w = dict(start)
    for k in start:
        ok = [(factor_score(r, k), g) for r, g in train if factor_score(r, k) is not None]
        if len(ok) >= 4 and spearman([s for s, _ in ok], [g for _, g in ok]) < CONTEXT_RHO:
            w[k] = 0
    return w


def loo(rows, gates, weights_for, use_gate: bool):
    """Held-out label and held-out score for every class."""
    preds, scores = [], []
    for i in range(len(rows)):
        train = rows[:i] + rows[i + 1:]
        tg = gates[:i] + gates[i + 1:]
        w = weights_for(train)
        cuts = fit_cuts([(total(r, w), g, x if use_gate else None) for (r, g), x in zip(train, tg)])
        s = total(rows[i][0], w)
        preds.append(scoring.label_index(s, cuts, gates[i] if use_gate else None))
        scores.append(s)
    return preds, scores


def gate_only(gates, golds):
    """Predict the most common training label for the held-out class's rule outcome (cap / floor / none)."""
    preds = []
    for i in range(len(golds)):
        same = [g for j, (x, g) in enumerate(zip(gates, golds)) if j != i and x == gates[i]]
        pool = same or [g for j, g in enumerate(golds) if j != i]
        preds.append(max(range(4), key=lambda k: (pool.count(k), -abs(k - 1.5))))
    return preds


def bootstrap_ci(x, y, n=5000):
    rng = random.Random(SEED)
    vals = []
    for _ in range(n):
        idx = [rng.randrange(len(x)) for _ in x]
        a, b = [x[i] for i in idx], [y[i] for i in idx]
        if len(set(a)) > 1 and len(set(b)) > 1:
            vals.append(spearman(a, b))
    vals.sort()
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def perm_p(x, y, n=20000):
    rng = random.Random(SEED)
    obs = spearman(x, y)
    y2, hits = list(y), 0
    for _ in range(n):
        rng.shuffle(y2)
        hits += spearman(x, y2) >= obs
    return (hits + 1) / (n + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--data", default="/data/recordings")
    a = ap.parse_args()
    cfg = scoring.load_config()
    shipped = {k: v.get("weight", 1) for k, v in cfg["factors"].items() if v.get("enabled", True)}
    start = {**shipped, **PRE_RANKING}
    rows = []
    for cid, gold, _, _ in classes(Path(a.data)):
        p = Path(a.runs) / f"{cid}.json"
        if gold is not None and p.exists():
            rows.append((json.loads(p.read_text()), gold))
    golds = [g for _, g in rows]
    gates = [gate(r, cfg) for r, _ in rows]
    n = len(rows)

    def line(name, preds, scores=None):
        ex = sum(p == g for p, g in zip(preds, golds))
        wi = sum(abs(p - g) <= 1 for p, g in zip(preds, golds))
        rho = f"  held-out Spearman {spearman(scores, golds):5.2f}" if scores else ""
        print(f"{name:58s} exact {ex}/{n}  within one {wi}/{n}{rho}")

    t = [total(r, shipped) for r, _ in rows]
    lo, hi = bootstrap_ci(t, golds)
    print(f"{n} labelled classes, labels {[LABELS[g] for g in sorted(set(golds))]}, "
          f"counts {[golds.count(k) for k in range(4)]}")
    print(f"In-sample Spearman, shipped weights: {spearman(t, golds)}  bootstrap 95% interval [{lo:.2f}, {hi:.2f}]  "
          f"one-sided permutation p = {perm_p(t, golds):.4f}")
    print(f"Rule outcome per class (cap = a standard failed, floor = all passed): "
          f"{ {x: gates.count(x) for x in set(gates)} }")
    print()
    best = max(golds.count(k) for k in range(4))
    print(f"{'Always the most common label':58s} exact {best}/{n}  within one "
          f"{max(sum(abs(g - k) <= 1 for g in golds) for k in range(4))}/{n}")
    line("Basic-standards rule alone, no score", gate_only(gates, golds))
    for use_gate in (True, False):
        tag = "with the rule" if use_gate else "no rule"
        line(f"Shipped weights, cut-points in fold, {tag}", *loo(rows, gates, lambda tr: shipped, use_gate))
        line(f"Pre-ranking weights, no selection, {tag}", *loo(rows, gates, lambda tr: start, use_gate))
        line(f"Context-only rule + cut-points in fold, {tag}",
             *loo(rows, gates, lambda tr: select_weights(tr, start), use_gate))
    zeroed = [k for k in start if select_weights(rows, start)[k] == 0 and start[k]]
    print(f"\nContext-only rule on all {n} classes zeroes: {', '.join(zeroed)}")


if __name__ == "__main__":
    main()
