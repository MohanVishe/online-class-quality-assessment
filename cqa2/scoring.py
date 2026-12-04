"""Combine factor scores into a 0-100 class score and a label.

Two steps:
1. The score: the weighted average of the factors that could be assessed, scaled to 0-100.
2. The label: the score against the cut-points, then the basic standards. These are the delivery basics the
   reviewers' "Weak" and "Known quality issues" notes are about: the 8x8 background, the teacher's camera and face,
   technical readiness, and a proper opening. A class that fails one (a factor score below `min_score`) is rated
   Average at best. A class that passes all of them is rated Average at least: its weaker teaching moments lower it
   within Average to Excellent, not to Poor. When a standard could not be assessed (no recording), there is no
   floor, only the cap from the ones that failed.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from .factors import FactorResult

CONFIG = Path(__file__).resolve().parent.parent / "factors.yaml"


def load_config(path: Path | str | None = None) -> dict:
    return yaml.safe_load(Path(path or CONFIG).read_text(encoding="utf-8"))


def _get(f, name):
    return f[name] if isinstance(f, dict) else getattr(f, name)


def standards(factors: list, cfg: dict) -> dict:
    """Which basic standards failed, from FactorResults or their dicts. gate: "cap", "floor" or None."""
    st = cfg.get("standards") or {}
    keys, lo = st.get("factors", []), st.get("min_score", 2.0)
    seen = {_get(f, "key"): f for f in factors if _get(f, "status") == "assessed"}
    checked = [k for k in keys if k in seen]
    failed = [k for k in checked if _get(seen[k], "score") < lo]
    gate = "cap" if failed else ("floor" if keys and len(checked) == len(keys) else None)
    return {"checked": checked, "failed": failed, "gate": gate}


def label_index(score: float, cuts: list[float], gate: str | None = None) -> int:
    i = sum(score >= c for c in cuts)
    if gate == "cap":
        return min(i, 1)
    if gate == "floor":
        return max(i, 1)
    return i


def combine(results: list[FactorResult], cfg: dict) -> dict:
    weights = {k: v.get("weight", 1) for k, v in cfg["factors"].items()}
    assessed = [r for r in results if r.status == "assessed"]
    wsum = sum(weights[r.key] for r in assessed)
    if not wsum:
        return {"score": None, "label": "Not enough evidence", "provisional": True, "margin": None,
                "assessed": 0, "enabled": len(results), "standards": standards(results, cfg)}
    score = 25 * sum(weights[r.key] * r.score for r in assessed) / wsum
    cuts = cfg["cut_points"]
    std = standards(results, cfg)
    idx = label_index(score, cuts, std["gate"])
    return {
        "score": round(score, 1),
        "label": cfg["labels"][idx],
        "by_score": cfg["labels"][label_index(score, cuts)],
        "standards": std,
        "provisional": len(assessed) < cfg.get("min_factors_for_final_label", 1),
        "margin": round(min(abs(score - c) for c in cuts), 1),
        "assessed": len(assessed),
        "enabled": len(results),
    }


STANDARD_NAMES = {"background": "the 8x8 background", "camera_face": "camera on and face visible",
                  "technical": "technical readiness", "introduction": "a proper opening"}


def standards_note(overall: dict) -> str:
    """One sentence for the report: the basic standards, and whether they changed the label the score gives."""
    st = overall.get("standards") or {}
    if not st.get("checked"):
        return ""
    names = lambda ks: ", ".join(STANDARD_NAMES.get(k, k) for k in ks)  # noqa: E731
    changed = overall.get("by_score") and overall["by_score"] != overall["label"]
    tail = f" The score alone would give {overall['by_score']}." if changed else ""
    if st["failed"]:
        return f"Basic standard not met: {names(st['failed'])}. Rated Average at best.{tail}"
    if st["gate"] == "floor":
        return f"Basic standards met ({names(st['checked'])}). Rated Average at least.{tail}"
    return f"Basic standards met so far ({names(st['checked'])}); the others need the recording."
