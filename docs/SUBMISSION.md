# Approach, results and limits

**Approach.** An earlier attempt that scored whole transcripts with an LLM did no better than always guessing the
most common label. The reviewers' notes, though, name concrete behaviours: a proper introduction, homework, a
conclusion, checking understanding, the 8x8 background, the camera, energy. So each behaviour is a separate factor
that returns a 0–4 score with timestamped quotes. Rules handle what is countable. OpenCV and Praat measure the video
and the voice. A local LLM (Qwen3.5 9B in Ollama) judges what rules cannot see, such as how the teacher answers a
wrong move. Code checks every LLM quote against the transcript and does the scoring. Names are masked to
`Teacher_01` and `Student_NN` before any analysis, and nothing leaves the machine. A recording without a transcript
is transcribed locally with faster-whisper.

**What worked.** On the 10 labelled classes the class score ranks with the labels at Spearman 0.67. Leave-one-out
gets 6 of 10 labels exact, against a 4 of 10 baseline, and 9 of 10 within one label. The opening, checks for
understanding and the background carry most of the signal. The video factors match notes such as "no background".

**What failed.** Counting children called by name pointed the wrong way. Praise counts, lighting and an LLM tone
rating showed no signal. They stay in the report as context with weight 0. An LLM second reviewer, which gives its own label, rated
almost every class Average. Groq's free quota ran out partway through an evaluation, which settled the choice of a
local model.

**Limitations.** Ten classes are too few: the weights were chosen while looking at them, so the figures are
optimistic. The rules and prompts are English, so a class mostly in another language scores low. Each class takes
about 4 minutes on an 8 GB GPU.
