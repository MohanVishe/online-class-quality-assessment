"""Draw the evaluation charts in docs/img from an evaluation run's saved results (numbers only, no class text).

uv run python scripts/make_charts.py --runs /data/runs/<run>
"""
import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import calibrate  # noqa: E402
from honest_eval import PRE_RANKING, factor_score, gate_only, loo, select_weights  # noqa: E402
from rank_factors import gate, total  # noqa: E402
from run_eval import classes, fit_cuts, spearman  # noqa: E402

from cqa2 import scoring  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "docs" / "img"
BLUE, GREY, RED = "#2f5f8a", "#9aa5b1", "#b5483b"
PLAIN = {"llm_opening": "Opening quality (LLM)", "introduction": "Introduction and rapport",
         "llm_closing": "Closing quality (LLM)", "background": "Backdrop", "homework": "Homework",
         "technical": "Technical readiness", "voice_energy": "Voice energy", "conclusion": "Conclusion",
         "camera_face": "Camera on, face visible", "participation": "Children's share of talk",
         "understanding": "Checks for understanding", "llm_tone": "Pleasant tone (LLM)", "lighting": "Lighting",
         "llm_misconceptions": "Responds to wrong answers (LLM)", "warmth": "Warmth (praise counts)",
         "individual_attention": "Individual attention", "new_joiners": "New joiners"}


def style(ax, title):
    ax.set_title(title, loc="left", fontsize=12, pad=10)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--data", default="/data/recordings")
    a = ap.parse_args()
    cfg = scoring.load_config()
    shipped = {k: v.get("weight", 1) for k, v in cfg["factors"].items() if v.get("enabled", True)}
    rows = [(json.loads((Path(a.runs) / f"{c}.json").read_text()), g)
            for c, g, _, _ in classes(Path(a.data)) if g is not None and (Path(a.runs) / f"{c}.json").exists()]
    golds = [g for _, g in rows]
    gates = [gate(r, cfg) for r, _ in rows]
    OUT.mkdir(parents=True, exist_ok=True)

    # 1. How well each factor alone agrees with the labels
    names = {k: PLAIN.get(k, k) for k in shipped}
    sig = []
    for k in shipped:
        ok = [(factor_score(r, k), g) for r, g in rows if factor_score(r, k) is not None]
        if len(ok) >= 4:
            sig.append((k, spearman([s for s, _ in ok], [g for _, g in ok])))
    sig.sort(key=lambda x: x[1])
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.barh([names[k] for k, _ in sig], [v for _, v in sig],
            color=[GREY if shipped[k] == 0 else (RED if v < 0.1 else BLUE) for k, v in sig])
    ax.axvline(0, color="#333", lw=0.8)
    ax.set_xlabel("Spearman with the human label (1 = same order, 0 = no relation)")
    style(ax, "How well each factor alone ranks the 10 labelled classes\n"
          "(grey: shown in the report, weight 0; red: no signal but still weighted)")
    fig.tight_layout()
    fig.savefig(OUT / "factor_signal.png", dpi=150)

    # 2. Exact labels: in-sample vs held out vs guessing
    t = [total(r, shipped) for r, _ in rows]
    cuts = cfg["cut_points"]
    exact = lambda preds: sum(p == g for p, g in zip(preds, golds))  # noqa: E731
    start = {**shipped, **PRE_RANKING}
    calibrate.GATES.update({id(r): x for (r, _), x in zip(rows, gates)})
    nested = []
    keys = list(shipped)
    for i in range(len(rows)):
        train = rows[:i] + rows[i + 1:]
        w = calibrate.search(train, shipped, keys)
        c = fit_cuts([(total(r, w), g, calibrate.GATES[id(r)]) for r, g in train])
        nested.append(scoring.label_index(total(rows[i][0], w), c, gates[i]))
    bars = [
        ("In-sample (weights and cut-points\nchosen on these 10)", exact([scoring.label_index(s, cuts, x)
                                                                         for s, x in zip(t, gates)]), GREY),
        ("Held out: cut-points refitted", exact(loo(rows, gates, lambda tr: shipped, True)[0]), BLUE),
        ("Held out: all weights refitted", exact(nested), BLUE),
        ("Held out: weight-0 rule refitted", exact(loo(rows, gates, lambda tr: select_weights(tr, start), True)[0]),
         BLUE),
        ("Basic-standards rule alone", exact(gate_only(gates, golds)), RED),
        ("Always the most common label", max(golds.count(k) for k in range(4)), RED),
    ]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh([b[0] for b in bars][::-1], [b[1] for b in bars][::-1], color=[b[2] for b in bars][::-1])
    for y, (_, v, _) in enumerate(bars[::-1]):
        ax.text(v + 0.1, y, f"{v}/10", va="center")
    ax.set_xlim(0, 10)
    ax.set_xlabel("Classes given exactly the right label, out of 10")
    style(ax, "Exact labels out of 10: in-sample vs held out\n"
          f"(the score's Spearman with the labels: {spearman(t, golds):.2f})")
    fig.tight_layout()
    fig.savefig(OUT / "validation.png", dpi=150)
    print("written:", *(p.name for p in sorted(OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
