"""Combine factor scores into a 0-100 class score and a label."""
from __future__ import annotations

from pathlib import Path

import yaml

from .factors import FactorResult

CONFIG = Path(__file__).resolve().parent.parent / "factors.yaml"


def load_config(path: Path | str | None = None) -> dict:
    return yaml.safe_load(Path(path or CONFIG).read_text(encoding="utf-8"))


def combine(results: list[FactorResult], cfg: dict) -> dict:
    weights = {k: v.get("weight", 1) for k, v in cfg["factors"].items()}
    assessed = [r for r in results if r.status == "assessed"]
    wsum = sum(weights[r.key] for r in assessed)
    if not wsum:
        return {"score": None, "label": "Not enough evidence", "provisional": True, "margin": None,
                "assessed": 0, "enabled": len(results)}
    score = 25 * sum(weights[r.key] * r.score for r in assessed) / wsum
    cuts = cfg["cut_points"]
    idx = sum(score >= c for c in cuts)
    return {
        "score": round(score, 1),
        "label": cfg["labels"][idx],
        "provisional": len(assessed) < cfg.get("min_factors_for_final_label", 1),
        "margin": round(min(abs(score - c) for c in cuts), 1),
        "assessed": len(assessed),
        "enabled": len(results),
    }
