# Review (2026-12-16)

A review of this project as an ML engineer (is the evaluation sound?) and as an AI engineer (is the system built
well?). Findings are ranked by how much they change what the project can claim. Each says what was done.

## ML engineering

**1. The headline figures were in-sample, and the gap is large.** *Fixed in the docs.*
The README reported Spearman 0.73, 6/10 exact and 10/10 within one label. The weights, the four weight-0 factors
and the basic-standards rule were all chosen while looking at the same 10 classes. Only the cut-points were refitted
in leave-one-out. `scripts/honest_eval.py` now redoes every choice it can inside each fold. On the current model the
held-out result is 3/10 exact, below the 4/10 of always guessing the most common label, with a held-out Spearman of
0.46. The README and [EVALUATION.md](docs/EVALUATION.md) now lead with the held-out figures.

**2. "10/10 within one label" came from the basic-standards rule, not the score.** *Fixed in the docs.*
The rule caps a class that fails a standard at Average and floors one that passes all of them at Average. With four
labels that alone puts every class within one: the rule with no score scores 10/10. The figure is no longer quoted
as evidence that the score works.

**3. The rule itself is leakage that no split can remove.** *Stated, not fixable with this data.*
It was written after reading why the Poor classes were rated Poor. Only new labelled classes can test it.

**4. Ten classes cannot support a model.** *Stated.*
The 95% bootstrap interval for Spearman runs from 0.05 to 0.95. One class moves any Spearman by about 0.1. The
held-out exact figure depends on the procedure and swings with it: fitting weights and cut-points inside each fold
(`scripts/calibrate.py`) gets 6/10 on the current model and got 3/10 on the old one. Redoing the weight-0 rule in
each fold gets 3/10. All of these are within noise of the 4/10 baseline. Fitted on all 10 classes, the weights reach
Spearman 0.94 by setting homework and checks for understanding to 0, which is overfitting. Weights were not re-tuned
when the model changed.

**5. Several documented numbers were stale.** *Fixed.*
The factor table in the old EVALUATION.md came from a run before rates moved to minutes of speech: checks for
understanding was listed at 0.58 alone, the current run gives 0.14. Children's share of talk: 0.39 against 0.18. The
second reviewer: 4/10 against 3/10. Four scripts defaulted to old run folders (`rank_factors.py`, `calibrate.py`,
`what_if.py`, `compare_report.py`). Every script now takes `--runs`, and every number in the docs comes from a
named run.

**6. The second reviewer's label is no better than guessing.** *Kept, labelled.*
2/10 exact on the current model (3/10 on the old one). It stays for what it writes (which evidence looks thin, what
to improve), and the report never uses its label.

**7. Non-English classes were scored as if they were poor.** *Fixed.*
The rules and prompts read English only. A part-Malayalam class scored 35 (Poor), which said nothing about the class.
The pipeline now measures the share of everyday English words (79% there, 94–99% in English classes) and, under
90%, marks the label provisional and says why.

**8. LLM answers could drift between runs.** *Checked.*
With Gemma 4 E4B at temperature 0 and a fixed seed, two classes re-run with no answer cache gave identical factor
scores. The answer cache (`OCQA_LLM_CACHE`) makes evaluations repeat exactly.

## AI engineering

**9. The model is now the machine's one local model.** *Done.*
The LLM factors and second reviewer moved from Qwen3.5 9B to Gemma 4 E4B (`gemma4:e4b`). Opening and closing quality
agree with the labels more, the wrong-answer factor less. The change is measured in EVALUATION.md.

**10. The LLM is used narrowly, and that holds.** *No change.*
It never scores a class. Each factor asks one question about one window of masked text, and every quote is looked up
in the transcript, and a rating with no found quote is dropped. The cloud path sends only text that passes an outbound
name check. The tests cover both.

**11. Privacy: test fixtures reused names that occur in the real classes.** *Fixed.*
Four names in `tests/test_core.py` also appear in the confidential transcripts. They were replaced with names that
appear in none of them. The masking itself is unchanged: a leak scan blocks any report that still holds a name seen
in the class.

**12. Data-derived identifiers in code and docs.** *Fixed.*
Class ids came from the data's batch numbers and folder names. They are now neutral (E1, G2, P3, U1). The map back to
files is written next to each run, outside git. Per-class comparison reports are written to the run folder only.

**13. The app restarted itself with Docker.** *Fixed.*
`docker-compose.yml` used `restart: unless-stopped`, so the app, Ollama and any tunnel came back whenever Docker
started. They now start only on demand.

**14. The production image no longer built.** *Fixed.*
Rebuilding the image after the clean-up failed: the Dockerfile copied `docs/COMPARISON.md`, a per-class report that
was removed from the repository. The app now reads that report, if present, from the saved-assessments folder
(`OCQA_SAMPLES`), and the Dockerfile no longer copies it.

**15. LLM calls could not be inspected.** *Added.*
Every LLM call can now be recorded in a self-hosted Langfuse (prompt, answer, model, time), one trace per
assessment, over OpenTelemetry. Off unless `LANGFUSE_HOST` and its keys are set. Tested against Langfuse 4.83.

**16. Model choices were not written down.** *Added.*
[docs/MODELS.md](docs/MODELS.md) lists every model, where it runs, why it was picked and the alternatives. The one
newer face detector, OpenCV's YuNet, was tested on the same frames and made the results worse (class score 0.62
against 0.67, held-out exact 3/10 against 5/10), so the Haar cascades stay.

**What is missing** (not built):
- More labelled classes, and a second labeller to measure how much two humans agree. Without these no figure here
  can be trusted beyond "points the right way".
- Calibrated uncertainty on the label (for example, report the two nearest labels with the margin).
- Languages other than English.
- A check that the video factors work on backdrops and layouts other than the one in these recordings.
