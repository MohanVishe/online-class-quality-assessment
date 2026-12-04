"""Benchmark local models on the LLM factors (masked transcripts; nothing leaves the machine).

OCQA_LLM=ollama uv run python scripts/bench_llm.py qwen3.5:4b qwen3.5:9b [--classes 4] [--ref /data/runs/eval_llm]

Per model: share of factor runs assessed (valid JSON with a verified quote), seconds per class, and how far its
0-4 ratings are from the reference run (by default the cloud model's evaluation run). Prints numbers only.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_eval import classes  # noqa: E402

from cqa2 import pipeline, scoring  # noqa: E402

KEYS = ["llm_opening", "llm_closing", "llm_tone", "llm_misconceptions"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="+")
    ap.add_argument("--classes", type=int, default=4)
    ap.add_argument("--data", default="/data/recordings")
    ap.add_argument("--ref", default="/data/runs/eval_llm")
    a = ap.parse_args()
    cfg = scoring.load_config()
    cfg["factors"] = {k: v for k, v in cfg["factors"].items() if k in KEYS}
    cfg["review_agent"] = {"enabled": False}
    picked = [c for c in classes(Path(a.data)) if c[1] is not None]
    picked = picked[:: max(1, len(picked) // a.classes)][: a.classes]   # spread over the labels
    for m in a.models:
        os.environ["OLLAMA_MODEL"] = m
        n = ok = 0
        diffs, secs = [], []
        for cid, _, vtt, _ in picked:
            t = time.time()
            res = pipeline.assess(vtt.read_text(encoding="utf-8", errors="ignore"), None, cfg, log=lambda *_: None)
            secs.append(time.time() - t)
            ref_p = Path(a.ref) / f"{cid}.json"
            ref = {f["key"]: f["score"] for f in json.loads(ref_p.read_text())["factors"]} if ref_p.exists() else {}
            for f in res["factors"]:
                n += 1
                if f["status"] == "assessed":
                    ok += 1
                    if ref.get(f["key"]) is not None:
                        diffs.append(abs(f["score"] - ref[f["key"]]))
        mad = sum(diffs) / len(diffs) if diffs else float("nan")
        print(f"{m:22s} assessed {ok}/{n}  s/class {sum(secs) / len(secs):6.1f}  "
              f"mean |diff| vs reference {mad:.2f} on {len(diffs)}")


if __name__ == "__main__":
    main()
