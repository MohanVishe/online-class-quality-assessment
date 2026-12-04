# Evaluation

Ground truth is the 10 labelled classes. Weak and Quality issue are both mapped to Poor, so there are 2 Excellent,
2 Good, 2 Average and 4 Poor. Reproduce with `uv run python scripts/run_eval.py`; it needs the recordings, which
are not in this repo.

Leave-one-out refits only the label cut-points on the other nine classes. The factor's thresholds were set while
looking at all ten, so the exact-label figure is optimistic. Spearman does not depend on cut-points.

## Step 1: individual attention only (2026-12-04)

| Class | Gold | Individual attention (0–4) | Score /100 | LOO label |
|---|---|---|---|---|
| average_B435 | Average | 2.74 | 68.5 | Average |
| average_B516 | Average | 2.64 | 66.0 | Average |
| good_B435 | Good | 2.60 | 65.0 | Average |
| good_B552 | Good | 2.99 | 74.8 | Average |
| excellent_B491 | Excellent | 3.30 | 82.5 | Good |
| excellent_B472 | Excellent | 3.65 | 91.2 | Good |
| weak_B482 | Poor | 2.50 | 62.5 | Poor |
| weak_B558 | Poor | 3.81 | 95.2 | Excellent |
| quality-issue_B392 | Poor | 3.83 | 95.7 | Excellent |
| quality-issue_B441 | Poor | 3.67 | 91.8 | Excellent |

| Measure | Value | Trivial baseline |
|---|---|---|
| Spearman, all 10 | −0.23 | 0 |
| Exact, leave-one-out | 3/10 | 4/10 (always "Poor") |
| Within one label, leave-one-out | 7/10 | 8/10 (always "Average") |

### What this shows

- **On the six Average, Good and Excellent classes, the factor puts them in the right order.**
  - Excellent scores 3.30–3.65.
  - Good and Average fall between 2.60 and 2.99.
  - Only good_B435 sits just below the Average pair. Teacher B435 appears in both Good and Average, and they
    are 0.14 apart.
- **The Poor classes score high, and that agrees with the reviewers.** Their notes on those classes praise this
  very behaviour:
  - weak_B482: "ask questions individually".
  - quality-issue_B392: "interaction was there".
  - What made them Poor is something else:
    - rapport and the introduction;
    - a conclusion;
    - time for new joiners;
    - energy;
    - background, face and camera.
  - The next factors cover exactly those.
- So one factor cannot grade a class. Each factor is judged on whether it measures its own behaviour correctly
  and with checkable evidence. The overall label becomes meaningful as factors are added.

### Component checks

- **Roles.** Per-speaker counts only:
  - Accounts that carry lesson-video narration speak 22–35 words per caption.
  - Children speak 2–5.
  - Teachers speak 5–12.
  - In good_B435, the video account had the most words and was first taken for the teacher. Setting such accounts
    aside as `Media_01` fixed it. There are 4 such accounts across the 10 classes.
- **Names.**
  - In excellent_B491, the teacher calls the children by names that differ from their Zoom display names.
  - Before name linking, 2 of 8 children were recognised as called on. After linking `Name_NN` slots to the child
    who keeps answering, 6 of 8 were.
- **Leak scan.**
  - It caught a real gap during development: a lower-case repeat of a name that was masked only when capitalised.
    Masking now makes two passes.
  - All 12 transcripts pass with 0 roster names in the output.
- **Demo classes (unlabelled).**
  - demo_english: only 2 children speaking; it scores 29.5 (provisional Poor).
  - demo_malayalam: only 1 child, so the factor returns "not assessed" instead of guessing.
- **Speed.** Under 0.3 s per class on CPU.
