# Approach

## Why factor by factor

An earlier version of this project scored whole classes from the transcript with an LLM, plus voice and video
features. Transcript-only scoring there was no better than always guessing the most common label. The reviewers'
notes, though, name concrete behaviours a transcript can show:
- a proper introduction;
- asking each child individually;
- homework;
- a conclusion;
- time for new joiners.

They also name behaviours only the video or the voice can show:
- the 8x8 background;
- the teacher's face and camera;
- lighting;
- energy.

So each behaviour is a separate factor with its own evidence. Factors are added one at a time, and each is checked
against the labelled classes before the next.

## Order of factors (light first)

| # | Factor | Input | Tool |
|---|---|---|---|
| 1 | Individual attention ✔ | transcript | rules on speaker turns and masked name mentions |
| 2 | Introduction and rapport; starting straight into revision ✔ | transcript | rules on the first 6 min (topic: 10) |
| 3 | Homework | transcript | rules near the end |
| 4 | Conclusion and recap | transcript | rules on the last ~5 min; "not assessed" if the transcript misses the end |
| 5 | New-student introduction | transcript | rules |
| 6 | Checks for understanding, considering everyone | transcript | rules + chess lexicon |
| 7 | Pleasant interaction (text) | transcript | small local sentiment model on CPU |
| 8 | Teacher camera / face visible | video frames | ffmpeg keyframes + OpenCV face detector |
| 9 | 8x8 background, lighting | video frames | OpenCV |
| 10 | Facial expression (warmth), low weight | face crops | small ONNX emotion model, class-level only |
| 11 | Voice energy | audio | pitch range, loudness, pace; a speech-emotion model only if it adds signal |
| 12 | Spoken technical problems | transcript | rules |
| 13 | LLM enrichment | masked transcript | local Ollama model; masked text to Groq only if the local model is too slow |
| 14 | Recording without a transcript | audio | local faster-whisper + voice embeddings |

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
