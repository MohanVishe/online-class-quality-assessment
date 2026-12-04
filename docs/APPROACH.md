# Approach

## Why factor by factor

An earlier version of this project scored whole classes from the transcript with an LLM, plus voice and video
features. Transcript-only scoring there was no better than always guessing the most common label. The reviewers'
notes, though, name concrete behaviours a transcript can show:
- a proper introduction
- asking each child individually
- homework
- a conclusion
- time for new joiners.

They also name behaviours only the video or the voice can show:
- the 8x8 background
- the teacher's face and camera
- lighting
- energy.

So each behaviour is a separate factor with its own evidence. Factors are added one at a time, and each is checked
against the labelled classes before the next.

## Order of factors (light first)

| # | Factor | Input | Tool |
|---|---|---|---|
| 1 | Individual attention ✔ | transcript | rules on speaker turns and masked name mentions |
| 2 | Introduction and rapport. Starting straight into revision ✔ | transcript | rules on the first 6 min (topic: 10) |
| 3 | Homework ✔ | transcript | rules near the end |
| 4 | Conclusion and recap ✔ | transcript | rules on the last 6 min. "not assessed" if the transcript misses the end |
| 5 | New-student introduction ✔ | transcript | rules |
| 6 | Checks for understanding ✔ | transcript | rules: whole-class responses, reasoning prompts, follow-ups |
| 7 | Background, camera on / face visible, lighting ✔ | video frames | ffmpeg keyframes + OpenCV (ported from the earlier build, tuned on these recordings) |
| 8 | Voice energy ✔. Warmth ✔ | audio. Transcript | pace and Praat pitch variation. Praise / encouragement / harsh-remark rules |
| 9 | Technical readiness ✔ | transcript (+ audio) | rules on raised problems. Silences over a minute |
| 10 | Recording without a transcript ✔ | audio | local faster-whisper + voice embeddings |
| — | Facial expression | face crops | **not built.** The framework says not to infer attitude from facial expressions, and the teacher's face is a small thumbnail for most of a class (screen share) |
| — | Text sentiment model | transcript | **not built.** Praise and encouragement rules give checkable quotes. A general sentiment model scores chess talk ("capture", "attack", "kill the king") as negative |
| 11 | Children's share of talk ✔ | transcript | rules: children's share of words. Longest stretch with no child speaking |
| 12 | Opening, closing, tone, response to wrong answers ✔ | masked transcript | local LLM (Qwen3.5 9B in Ollama). One narrow question per window. Every quote looked up in the transcript |
| 13 | Second reviewer ✔ | factor results and evidence | the same LLM: marks thin evidence, gives its own label. Shown next to the score, never changes it |

## Choosing the local model

Three models that fit the 8 GB GPU were run on the same four classes (`scripts/bench_llm.py`):

| Model | Factor runs with a verified quote | Seconds per class |
|---|---|---|
| Qwen3.5 4B | 15 of 16 | 93 |
| Qwen3.5 9B | 15 of 16 | 87 |
| Qwen3 8B | 13 of 16 | 73 |

Qwen3.5 9B was chosen. It verified as many quotes as the 4B, ran a little faster on this GPU, and is the 8 GB pick
in the research reports. Groq's `gpt-oss-120b` was the first cloud reference, but its free daily quota ran out
partway through a full evaluation. A system that stops when a quota runs out is not one to depend on, so the local
model is the default and Groq is an optional fallback.

## Principles

- **Evidence first.** Every score carries timestamps and quotes, and every quote is masked.
- **Little evidence is not a penalty.** A factor without enough evidence is left out and the weights are
  renormalised.
- **Code scores; models only extract.** When a model is used, it answers narrow questions ("quote where homework is
  set"), and its quotes are checked against the transcript.
- **Context, not grades.** Energy, expression and background feed the report as context. Per the framework, they
  never decide a grade on their own.
- **Don't overfit.** Ten labelled classes is very little. Thresholds stay round and explainable, and only the label
  cut-points are fitted.
