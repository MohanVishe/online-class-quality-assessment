# Evaluation

Ground truth is 10 labelled class recordings: 2 Excellent, 2 Good, 2 Average and 4 Poor. Two more classes have no
label. The recordings are confidential and not in this repository, so the scripts below reproduce these figures
only with the data. Classes are named by label and number (E1, G2, P3, U1); the scripts never print file names or
transcript text.

## Result (2026-12-16, local model Gemma 4 E4B)

Run: `scripts/run_eval.py`, then `scripts/honest_eval.py` on that run.

| How the label was predicted | Spearman | Exact | Within one label |
|---|---|---|---|
| In-sample: weights and cut-points as in `factors.yaml` | 0.67 | 8/10 | 10/10 |
| Leave-one-out, cut-points refitted without the class | 0.67 | 5/10 | 9/10 |
| Leave-one-out, the weight-0 rule also redone without the class | 0.46 (held out) | 3/10 | 10/10 |
| Leave-one-out, all weights fitted without the class (`calibrate.py`) | – | 6/10 | 10/10 |
| Always the most common label | – | 4/10 | 8/10 |
| The basic-standards rule alone, no score | – | 4/10 | 10/10 |
| Second reviewer's own label (LLM, nothing fitted) | 0.51 | 2/10 | 9/10 |

![Exact labels in-sample and held out](img/validation.png)

**What this means.**
- The class score ranks the classes in the right direction: Spearman 0.67, permutation p = 0.02. With 10 classes the
  95% bootstrap interval is wide, 0.05 to 0.95.
- It does not predict the exact label reliably better than guessing. Held out, exact labels land between 3/10 and
  6/10 depending on which choices are redone inside the fold, around the 4/10 of always saying "Poor". The same
  weight fitting got 3/10 with the previous model, so the spread is noise from 10 classes. Fitted on all 10, the
  weights reach Spearman 0.94 by dropping homework and checks for understanding: overfitting, so not used.
- "Within one label" comes from the basic-standards rule. The rule alone, with no score, is within one label for
  all 10 classes. A class that fails a basic standard is capped at Average and one that passes all of them is
  floored at Average, so with four labels almost every prediction lands within one.
- The rule itself (which four factors, minimum 2 of 4) was written after reading why the Poor classes were rated
  Poor. No split can undo that, so even the held-out rows above are optimistic.

The useful output is the per-factor evidence, not the label. Each factor shows the quotes and measurements behind
it, and several factors line up with the labels on their own (table below).

![How well each factor alone ranks the classes](img/factor_signal.png)

**Each factor alone** (Spearman with the label, on the classes where it could be assessed):

| Factor | Weight | Spearman | Classes |
|---|---|---|---|
| Opening quality (LLM) | 10 | 0.76 | 9 |
| Introduction and rapport | 15 | 0.74 | 10 |
| Closing quality (LLM) | 10 | 0.59 | 8 |
| Backdrop | 5 | 0.57 | 10 |
| Homework | 10 | 0.45 | 9 |
| Technical readiness | 5 | 0.45 | 10 |
| Voice energy | 10 | 0.42 | 10 |
| Conclusion | 15 | 0.32 | 9 |
| Camera on, face visible | 10 | 0.28 | 10 |
| Children's share of talk | 10 | 0.18 | 10 |
| Checks for understanding | 20 | 0.14 | 10 |
| Responds to wrong answers (LLM) | 15 | −0.03 | 10 |
| Lighting | 0 | 0.01 | 10 |
| Pleasant tone (LLM) | 0 | 0.05 | 10 |
| Warmth (praise counts) | 0 | −0.08 | 10 |
| Individual attention | 0 | −0.40 | 10 |
| New joiners | 10 | – | 1 |

Ten classes: one class moves a Spearman by about 0.1. Read the table as a direction.

**Weights were not re-tuned for the new model.** Under the rule that set four factors to weight 0 ("no signal on
its own"), *Responds to wrong answers* would now join them. `honest_eval.py` shows that redoing that rule inside
each fold lowers the held-out result (3/10 exact, Spearman 0.46) compared with leaving the weights alone (5/10,
0.67). Re-tuning on ten classes fits noise, so only the cut-points were refitted for the new model's score range:
55.8, 60.0, 63.4.

## The local model: Qwen3.5 9B → Gemma 4 E4B

The first build used Qwen3.5 9B. It moved to Gemma 4 E4B, the one local model kept on this machine. Same data, same
weights, cut-points refitted:

| | Qwen3.5 9B | Gemma 4 E4B |
|---|---|---|
| Spearman (in-sample) | 0.73 | 0.67 |
| Leave-one-out exact / within one (cut-points refitted) | 6/10 / 10/10 | 5/10 / 9/10 |
| Weight-0 rule redone in each fold: exact / held-out Spearman | 5/10 / 0.57 | 3/10 / 0.46 |
| Opening quality (LLM) alone | 0.41 | 0.76 |
| Closing quality (LLM) alone | 0.47 | 0.59 |
| Responds to wrong answers (LLM) alone | 0.35 | −0.03 |
| Second reviewer: exact / within one / Spearman | 3/10 / 7/10 / 0.09 | 2/10 / 9/10 / 0.51 |
| Evaluation time, 12 classes (video and voice measures cached) | about 4 min per class (first build's run) | 9 min in all |

Gemma judges the opening and closing better and the wrong-answer episodes worse. Its scores are repeatable: two
classes re-run with no answer cache gave the same factor scores and the same total.

## Recordings without a transcript

`scripts/eval_recording.py` runs each recording through the recording-only path (faster-whisper `large-v3-turbo`
and CAM++ voice groups) and compares it with the same class's Zoom transcript.

| Class | Min | Speech-to-text (s) | Voices | Teacher agreement |
|---|---|---|---|---|
| A1 | 38 | 36 | 4 | 0.88 |
| A2 | 44 | 37 | 7 | 0.82 |
| E1 | 56 | 73 | 7 | 0.83 |
| E2 | 54 | 60 | 6 | 0.83 |
| G1 | 44 | 35 | 5 | 0.86 |
| G2 | 46 | 51 | 4 | 0.81 |
| P1 | 60 | 62 | 6 | 0.89 |
| P2 | 89 | 69 | 8 | 0.87 |
| P3 | 59 | 28 | 4 | 0.77 |
| P4 | 46 | 52 | 8 | 0.52 |
| U1 | 44 | 53 | 5 | 0.85 |
| U2 | 52 | 153 | 8 | 0.79 |

Teacher agreement is the share of segments where "teacher or not" matches Zoom's speaker name at the same moment.
The speech-to-text times are from the first run on an RTX 3070 (8 GB); the comparison was recomputed from its cache.

- **P4:** a lesson video starts at minute 34 and its narrator speaks the most, so the narrator was taken for the
  teacher. Video voices are now also recognised by many words per segment and almost no questions. The agreement
  stays low because Zoom credits a shared video's audio to the teacher's own account.
- **Weaker without a transcript:** individual attention. Children's voices are similar, so several children share
  one voice group. The teacher's own words (opening, homework, conclusion) carry over much better.

## Languages

The rules and the LLM prompts read English only. U2 is partly in Malayalam: Zoom captions it as English-like words,
so only 79% of its words are everyday English against 94–99% in the other classes. Its score of 35 says the tool
could not read the class. The report now says so and marks the label provisional when under 90% of the words are
everyday English.

## How to reproduce

```bash
uv run python scripts/run_eval.py --out /data/runs/eval        # one folder per label; other names: OCQA_LABEL_FOLDERS
uv run python scripts/honest_eval.py --runs /data/runs/eval    # baselines, the rule alone, nested leave-one-out
uv run python scripts/rank_factors.py --runs /data/runs/eval   # each factor alone and removed
uv run python scripts/compare_report.py --runs /data/runs/eval --out /data/runs/compare.md   # per-class breakdown
uv run python scripts/eval_recording.py                        # recording-only path vs Zoom transcripts
```

`OCQA_LLM_CACHE` keeps the LLM's answers (masked text), so a second run repeats the first exactly.
