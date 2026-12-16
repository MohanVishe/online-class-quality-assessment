# Approach

## Why factor by factor

An earlier version scored whole classes from the transcript with an LLM, plus voice and video features. On the
labelled classes, that transcript-only score was no better than always guessing the most common label. A single
number also gave a reviewer nothing to check.

So each teaching behaviour is a separate factor with its own evidence:
- from the transcript: the opening and rapport, calling on children by name, checks for understanding, homework,
  the closing, time for new children to introduce themselves, the children's share of talk, technical problems.
- from the video: the teacher's backdrop, camera on and face visible, lighting.
- from the voice: pace and pitch variation.
- from a local LLM, for what rules cannot judge: the quality of the opening and the closing, tone, and how the
  teacher responds to a wrong answer.

Factors were added one at a time, and each was checked against the labelled classes before the next.

## Order of factors (light first)

| # | Factor | Input | Tool |
|---|---|---|---|
| 1 | Individual attention | transcript | rules on speaker turns and masked name mentions |
| 2 | Introduction and rapport | transcript | rules on the first 6 min (topic: 10) |
| 3 | Homework | transcript | rules near the end |
| 4 | Conclusion and recap | transcript | rules on the last 6 min. "Not assessed" if the transcript misses the end |
| 5 | New joiners | transcript | rules |
| 6 | Checks for understanding | transcript | rules: whole-class responses, reasoning prompts, follow-ups |
| 7 | Backdrop, camera on and face visible, lighting | video frames | ffmpeg keyframes + OpenCV |
| 8 | Voice energy, warmth | audio, transcript | pace and Praat pitch variation. Praise and encouragement rules |
| 9 | Technical readiness | transcript (+ audio) | rules on raised problems, silences over a minute |
| 10 | Recording without a transcript | audio | local faster-whisper + CAM++ voice embeddings |
| 11 | Children's share of talk | transcript | children's share of words, longest stretch with no child speaking |
| 12 | Opening, closing, tone, response to wrong answers | masked transcript | local LLM. One narrow question per window. Every quote looked up in the transcript |
| 13 | Second reviewer | factor results and evidence | the same LLM: marks thin evidence, gives its own label. Shown next to the score, never changes it |

Not built, on purpose:
- **Facial expression.** Attitude cannot be read reliably from a face, and the teacher's face is a small thumbnail
  for most of a class (screen share).
- **A general text-sentiment model.** It scores chess talk ("capture", "attack", "kill the king") as negative.

## The local model

The LLM factors and the second reviewer run on **Gemma 4 E4B** (`gemma4:e4b`, 6.6 GB) through Ollama, on an 8 GB
GPU. The first build used Qwen3.5 9B. The switch, and what it changed in the results, is in
[EVALUATION.md](EVALUATION.md). Any Ollama model can be used: `OLLAMA_MODEL`, or `./install.sh --model`.

## Principles

- **Evidence first.** Every score carries timestamps and quotes, and every quote is masked.
- **Little evidence is not a penalty.** A factor without enough evidence is left out and the weights are
  renormalised.
- **Code scores. Models only answer narrow questions.** A model's quotes are checked against the transcript, and a
  rating with no quote found there is dropped.
- **Context, not grades.** The backdrop and camera are basic delivery checks with low weights (5 and 10). Four factors
  with no signal on the labelled classes are kept in the report with weight 0.
- **Don't overfit, and say where it happened anyway.** Ten labelled classes is very little. Thresholds stay round
  and explainable. The weights and the basic-standards rule were still chosen while looking at those classes, so
  [EVALUATION.md](EVALUATION.md) reports a held-out figure next to the in-sample one.
