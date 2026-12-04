# Evaluation

Ground truth is the 10 labelled classes. Weak and Quality issue are both mapped to Poor, so there are 2 Excellent,
2 Good, 2 Average and 4 Poor. Reproduce with `uv run python scripts/run_eval.py`; it needs the recordings, which
are not in this repo.

Leave-one-out refits only the label cut-points on the other nine classes. The factor's thresholds were set while
looking at all ten, so the exact-label figure is optimistic. Spearman does not depend on cut-points.

## Current result (2026-12-04)

17 factors run, 13 of them scored, rates per minute of speech, and the basic-standards rule on the label.
Local LLM: Qwen3.5 9B. Per-class table with every factor's points: [COMPARISON.md](COMPARISON.md).

| | Spearman | In-sample exact | Leave-one-out exact | Within one label |
|---|---|---|---|---|
| Final (step 13) | **0.73** | 8/10 | **6/10** | **10/10** |
| Before step 13 | 0.67 | – | 6/10 | 9/10 |
| Weights and cut-points both fitted (nested leave-one-out) | – | – | 3/10 | 10/10 |
| Always the most common label | – | – | 4/10 | 8/10 |
| Second reviewer's own label (LLM, nothing fitted) | 0.32 | – | 4/10 | 7/10 |

The final row is optimistic: the weights and the standards rule were chosen while looking at these same 10 classes.
A fresh recording is the real test. Reproduce: `scripts/run_eval.py`, then `scripts/compare_report.py`.

## Step 13: talk time, basic standards, calibration (2026-12-04)

Mohan tested the Good class of teacher B435 and got Poor (42.0). Its transcript was complete and the facts were
extracted correctly, so the fault was in the scoring. `scripts/compare_report.py` prints, for every class, the
extracted facts, each factor's score, weight and points, and for a miss, the factors where it falls furthest below
classes with the right label.

**1. Rates per minute of speech, not of clock time.** The B435 Good class is quiet: children solve puzzles in silence.
Exchanges, checks for understanding, warmth and the longest stretch without a child speaking were all divided by
clock minutes, so silent puzzle time counted against the teacher. They now use talk time, the union of caption spans
(`ClassContext.talk_minutes`). This lifted the quiet classes without moving the busy ones.

**2. Basic standards on the label.** The reviewers' notes for the four Poor classes are about basics: no 8x8
background, camera or face problems, technical trouble, no proper opening. The Good and Excellent notes never are.
So four factors are also standards (`standards:` in `factors.yaml`, minimum score 2 of 4): a class that fails one is
rated Average at best; a class that passes all four is rated Average at least. Without a recording the video
standards are not assessed, so there is no floor, only the cap. The report says when a standard changed the label.

**3. Weights: left as they were.** `scripts/calibrate.py` searches weights in steps of 5 and refits the cut-points,
and measures it honestly by nested leave-one-out (weights and cut-points refitted for every held-out class). Fitted
weights reached 3/10 exact held out, worse than the 6/10 of the current weights (itself optimistic, since those
weights were chosen while seeing all ten): ten classes are too few to fit 17
weights. `scripts/what_if.py` tried the single changes the B435 miss suggests (homework 10 to 5, the LLM opening 10
to 0). Both raised Spearman and lowered leave-one-out, so neither was taken. Only the cut-points were refitted:
53.0, 56.7, 61.2.

**Result per class** (in-sample; leave-one-out in COMPARISON.md):

| Class | Expected | Before | Now | Score |
|---|---|---|---|---|
| good_B435 | Good | Poor (42.0) | Average | 45.9 |
| good_B552 | Good | Excellent | Excellent | 73.5 |

The other eight labelled classes all get their label in-sample.

**Still wrong, and why.**
- good_B435 is one label low. It passes the standards, so it is no longer Poor. It loses points on homework (none
  found in the transcript), the LLM opening check (scored 0 while the rule-based introduction gives 3 of 4), and the
  conclusion. The teacher rarely names children, so individual attention barely shows in the transcript.
- good_B552 is one label high. It scores well on every transcript factor; whatever made reviewers rate it Good rather
  than Excellent is not in the transcript or the frames we check.

**Processing view.** The UI now shows a live panel from the moment a file is uploaded: each stage (reading the
transcript, finding roles, masking names, the privacy check, then "Factor i of n" with what it checks, the LLM
windows, combining, the second reviewer), a progress bar and the elapsed time. A second upload waits and says so.

## Steps 10–12: children's share of talk, LLM factors, second reviewer, factor ranking (2026-12-04)

**New factors.**
- Children's share of talk: the children's share of all words, and the longest stretch with no child speaking.
- Four LLM factors (local Qwen3.5 9B, temperature 0): opening, closing, tone, and the response to wrong answers.
  Each asks one narrow question about one part of the masked transcript. Every quote it gives is looked up in the
  transcript, and a rating without a found quote is dropped.
- A second reviewer: the same model reads all factor results and evidence, marks thin evidence and gives its own
  label. It never changes the score.

The full evaluation took about 4 minutes per class on the 8 GB GPU, almost all of it the LLM. All 12 reports
passed the leak scan.

**Each factor alone, and with it removed** (`scripts/rank_factors.py`, all factors scored). "Removed" is the
Spearman of the class score without that factor. Above 0.56 means the factor was pulling the score the wrong way.

| Factor | Alone | Removed | Decision |
|---|---|---|---|
| Introduction and rapport | 0.74 | 0.42 | keep, weight 15 |
| Checks for understanding | 0.58 | 0.53 | keep, 20 |
| Background | 0.57 | 0.56 | keep, 5 |
| Closing quality (LLM) | 0.47 | 0.52 | keep, 10 |
| Homework | 0.45 | 0.57 | keep, 10 |
| Technical readiness | 0.45 | 0.52 | keep, 5 |
| Voice energy | 0.42 | 0.59 | keep, 10 |
| Opening quality (LLM) | 0.41 | 0.56 | keep, 10 |
| Children's share of talk | 0.39 | 0.56 | keep, 10 |
| Responds to wrong answers (LLM) | 0.35 | 0.59 | keep, 15 |
| Conclusion | 0.32 | 0.64 | keep, 15 |
| Camera on, face visible | 0.28 | 0.52 | keep, 10 |
| New joiners | 1 class | – | keep, 10: assessed only when a new child appears |
| Lighting | 0.01 | 0.59 | **context only** (weight 0) |
| Pleasant tone (LLM) | 0.00 | 0.56 | **context only** |
| Warmth (praise counts) | −0.08 | 0.58 | **context only** |
| Individual attention | **−0.32** | **0.63** | **context only** |

Only factors with no signal, or the wrong sign, on their own were set to context only. They still appear in the
report with their evidence. Re-weighting the rest to the drop-one column would fit noise: one class moves Spearman
by about 0.1.

**Why individual attention points the wrong way.** The Poor classes include two "quality issue" classes. Their
problems are the camera, the background and the sound, and their teachers still call children by name often
(3.8 and 3.7 of 4). Counting named exchanges does not see whether the attention was good.

**Cut-points**, fitted on all 10 with the final weights: [49.5, 59.5, 67.0]. In sample, 7 of 10 are exact. The
misses: good_B435 scores 42.0 (Poor), good_B552 scores 73.5 (Excellent), excellent_B491 scores 64.9 (Good).

**The second reviewer** got 4 of 10 labels exact, the same as the most-common-label baseline. It rates almost
everything Average: 8 of the 12 classes, including both Excellent ones. It is kept for what it writes (which evidence
looks thin, and concrete improvements), not for its label.

**Unlabelled demos.** demo_english sits on the Average/Good cut-point (59.5). It scored 60.8 (Good) in the
evaluation run and 59.2 (Average) in a fresh run through the deployed API, which has no answer cache: the local
LLM's answers vary a little between runs even at temperature 0, which moves the score by 1–2 points. The report
flags such a class as close to a label boundary. demo_malayalam scores 35.6 (Poor). That second class is
partly in Malayalam, and every transcript rule and the LLM prompts are English. Its score says the tool
could not read the class, not that the class was poor.

**Choosing the local model**: see [APPROACH.md](APPROACH.md#choosing-the-local-model).

## Steps 7–9: video, voice, warmth, technical readiness (2026-12-04)

These factors need the recording. Each recording is measured once, locally on the CPU:
- frames about every 20 s, with OpenCV
- a pitch track, with Praat
- a loudness track.

This takes 15–60 s per class. Only numbers are cached: no images, no audio. A frame taken while the teacher speaks
shows the teacher, because of Zoom's speaker view: either full frame or, during screen share, as a thumbnail.

| Class | Gold | Background | Camera / face | Lighting | Voice energy | Warmth | Technical |
|---|---|---|---|---|---|---|---|
| excellent_B472 | Excellent | 3.58 | 3.61 | 4 | 3 | 1.25 | 3.25 |
| excellent_B491 | Excellent | 3.81 | 3.38 | 4 | 2 | 3.20 | 4 |
| good_B552 | Good | 4.00 | 3.80 | 2 | 2 | 3.20 | 4 |
| good_B435 | Good | 4.00 | 3.77 | 4 | 1 | 0.00 | 3.5 |
| average_B516 | Average | 1.96 | 3.79 | 3 | 1 | 1.05 | 4 |
| average_B435 | Average | 3.50 | 2.57 | **1** | 2 | 1.39 | 3.5 |
| weak_B558 | Poor | 1.36 | 2.73 | 4 | 2 | 4.00 | 4 |
| weak_B482 | Poor | 3.85 | 3.85 | 4 | 1 | 0.10 | 2.5 |
| quality-issue_B392 | Poor | **0.86** | 3.03 | 3 | 1 | 2.17 | **2.0** |
| quality-issue_B441 | Poor | 2.50 | **1.54** | 4 | 2 | 1.65 | **0.0** |

Against the reviewer notes:
- **Agrees:**
  - B392 "no background" gets the lowest background score.
  - B441 "face not visible": its face is found in 6 of 62 frames.
  - average_B435 "sit where there is light" gets the lowest lighting score.
  - Both quality-issue classes get the lowest technical scores. B392's teacher asks "can you hear me?" four times
    mid-class, and B441 has 8 silences of over a minute.
- **Disagrees:**
  - weak_B558 "background kept" scores 1.36. The teacher is mostly a small screen-share thumbnail there, and the
    backdrop check is unreliable on it.
  - weak_B482 "camera sometimes off" scores 3.85. Sampling every 20 s catches only 1 camera-off frame while the
    teacher speaks.
  - **Warmth does not match the notes.** good_B552 and weak_B558 praise often ("excellent move, well played"), yet
    their notes ask for "more pleasant interaction". The reviewers mean tone, which praise counts do not capture. Its
    weight is 5, and it is kept because a positive response to mistakes is a framework behaviour.

Fixes made after reading the evidence:
- Praise words used as questions ("correct?") no longer count.
- "No problem, we can do one more puzzle" is not encouragement after a mistake.
- "Can you hear me?" counts as a technical problem only after the first 5 minutes.
- The background is judged only when there are at least 10 frames of the teacher.

Alone, on 10 classes:
- background 0.57
- understanding 0.58
- technical 0.45
- voice energy 0.42
- camera / face 0.28
- lighting 0.01
- warmth −0.08.

**All twelve factors:** Spearman **0.58**; leave-one-out exact 3/10 and within one 8/10. The baselines are 4/10
and 8/10.

**Not built, on purpose:**
- **Facial expression.** The framework says not to infer attitude from facial expressions, and the teacher is a
  small thumbnail for most of every class.
- **A general text-sentiment model.** It would read chess talk ("capture", "attack", "kill") as negative.

## Step 6: + checks for understanding (2026-12-04)

Rated critical in the framework. The factor counts three kinds of teacher moves per 10 minutes:
- asking the whole class to respond: "everyone, tell me", answers in the chat, a show of hands
- asking for reasoning: "why…?", "how did you…?", "what if…?"
- following up an answer: "are you sure?", "look again".

A bare "Understood?" is counted and shown but earns nothing.

| Class | Gold | Score | | Class | Gold | Score |
|---|---|---|---|---|---|---|
| excellent_B491 | Excellent | 2.40 | | average_B435 | Average | 1.16 |
| excellent_B472 | Excellent | 1.58 | | average_B516 | Average | 0.98 |
| good_B552 | Good | 1.60 | | quality-issue_B441 | Poor | 1.95 |
| good_B435 | Good | 1.12 | | quality-issue_B392 | Poor | 1.03 (12 bare "any doubt?") |
| weak_B558 | Poor | 0.91 | | weak_B482 | Poor | 0.29 |

- Alone: Spearman **0.58**. The first version scored 0.70, but it counted "I have put the link in the chat" and
  "I'll explain it" as checks. With those fixed, every quoted match is a real check, so 0.58 is the honest figure.
- Combined (six factors): Spearman **0.51**; leave-one-out exact 4/10 (equal to the baseline), within one 7/10.
- No class reaches the full rate. Whole-class responses are rare in all ten classes.

## Step 5: + new joiners, and a masking fix (2026-12-04)

**New joiners.** The factor is assessed only when the teacher mentions a new child. In the 10 labelled classes
that happens once:
- In weak_B482 the teacher asks "are you new to the class?", then the child's name and age, and goes back to the
  puzzle. The factor gives 1.5 and flags it: "Asks only a quick question, not a self-introduction". The reviewer
  note says the same: "no time for new joiners' introductions".
- The first version also fired on "X has joined" (a child arriving late) in good_B552 and on "joined the second
  link" in excellent_B472. Arrivals no longer count.
- **Missed:** the weak_B558 reviewer note also asks for "time for new joiners", but nothing in its transcript says
  a child is new, so the factor reports "not assessed" there. It cannot see who is new from the transcript alone.

**Masking fix.** While checking the B482 evidence, a common first name was found unmasked in the masked text. It
is neither a Zoom name nor rare, and spaCy missed it. A capitalisation rule now catches such names (see
`PRIVACY.md`):
- It adds 2–11 more-common words per class to the mask.
- All 12 transcripts pass the leak scan.

Masking more names also changes factors 1 and 2 slightly, because more `Name_NN` slots now link to a child. For
example, in good_B552 individual attention goes from 2.40 to 2.99.

| Measure | Step 4 | Step 5 |
|---|---|---|
| Spearman, introduction alone | 0.69 | **0.74** |
| Spearman, individual attention alone | −0.34 | −0.32 |
| Spearman, combined | 0.44 | 0.42 |
| Exact / within one, leave-one-out | 4/10 / 7/10 | 2/10 / 6/10 |

The combined label is not yet reliable: with 10 classes, refitting 3 cut-points moves 2 labels. Factors 2–5 each
rank the classes the right way; individual attention still ranks them the wrong way.

## Step 4: + conclusion (2026-12-04)

The last 6 minutes of the teacher's talk: a recap (1.75), asking for doubts (0.75), the next class (0.75), a
goodbye (0.75).

| Class | Gold | Conclusion (0–4) | What the evidence shows |
|---|---|---|---|
| good_B552 | Good | 3.25 | "So, what did we learn today?", next class, goodbye |
| average_B435 | Average | 2.25 | doubts, next class, goodbye. No recap |
| excellent_B472, excellent_B491, good_B435, weak_B482 | mixed | 1.5 | next class and goodbye only |
| weak_B558 | Poor | 1.5 | asks for questions, next class, no goodbye. Reviewer: "need better conclusion" |
| average_B516, quality-issue_B392 | mixed | 0.75 | goodbye only |
| quality-issue_B441 | Poor | not assessed | transcript misses the end |

- Conclusion alone: Spearman 0.32 on 9 classes. A recap is rare: only one class has one.
- Combined (four factors): Spearman **0.44**; leave-one-out exact 4/10, within one 7/10. Exact now equals the
  baseline; within one is still one short.
- From the recording alone, the scores match in 8 of the 10 labelled classes. good_B435 drops from 1.5 to 0, and
  weak_B558 from 1.5 to 0.75: Whisper splits the last lines differently from Zoom's captions.

## Step 3: + homework (2026-12-04)

| Class | Gold | Homework (0–4) | Evidence | Reviewer note |
|---|---|---|---|---|
| average_B435 | Average | 0.0 | none set | "should give HWs" |
| good_B435 | Good | 0.0 | none set | "should give HWs" |
| average_B516 | Average | 3.0 | 14:47, set mid-class | gave homework |
| good_B552 | Good | 4.0 | 45:05, at the end, children respond | gave homework |
| excellent_B472 | Excellent | 3.25 | 47:02, at the end | gave homework |
| excellent_B491 | Excellent | 0.0 | none set | — |
| Poor classes (B482, B558, B392) | Poor | 0.0 | none set | — |
| quality-issue_B441 | Poor | not assessed | transcript ends 5 min before the recording | — |

- Homework alone: Spearman **0.45** on 9 classes. It agrees with every reviewer note that mentions homework.
- Combined (three factors): Spearman 0.35. Exact / within one, leave-one-out: 2/10 and 5/10, still under the
  baselines. Individual attention (−0.34) keeps pulling the Poor classes up; the next factors target them.
- **Fix made after reading the evidence.** In average_B516, "I have given homework" (about earlier homework) was
  counted as setting homework. Past-tense mentions now count as checking old homework, not setting new work.
  The class still scores 3.0 for a real assignment at 14:47.
- From the recording alone (no Zoom transcript), homework scores match within 0.5 in every class.

## Recordings without a transcript (2026-12-04)

`scripts/eval_recording.py` runs each recording through the recording-only path and compares it with the same
class's Zoom transcript. Speech-to-text: faster-whisper `large-v3-turbo`, fp16, on an RTX 3070 (8 GB). Voices:
CAM++ embeddings on the CPU.

| Class | Min | Speech-to-text (s) | Voices | Teacher agreement | Intro: Zoom → recording | Individual attention: Zoom → recording |
|---|---|---|---|---|---|---|
| average_B435 | 38 | 36 | 4 | 0.88 | 2.25 → 3.0 | 3.17 → 1.77 |
| average_B516 | 44 | 37 | 7 | 0.82 | 3.25 → 3.0 | 2.64 → 1.67 |
| good_B435 | 44 | 35 | 5 | 0.86 | 3.0 → 2.0 | 1.70 → 0.97 |
| good_B552 | 46 | 51 | 4 | 0.81 | 2.0 → 2.25 | 2.40 → 2.52 |
| excellent_B491 | 54 | 60 | 6 | 0.83 | 3.0 → 2.25 | 3.30 → 3.02 |
| excellent_B472 | 56 | 73 | 7 | 0.83 | 3.0 → 1.75 | 3.65 → 1.47 |
| weak_B482 | 59 | 28 | 4 | 0.77 | 1.0 → 0.75 | 2.09 → 1.84 |
| weak_B558 | 46 | 52 | 8 | 0.52* | 2.25 → 2.0 | 3.81 → 1.69 |
| quality-issue_B392 | 60 | 62 | 6 | 0.89 | 1.5 → 2.5 | 3.83 → 2.31 |
| quality-issue_B441 | 89 | 69 | 8 | 0.87 | 1.5 → 1.25 | 3.67 → 1.61 |
| demo_english | 44 | 53 | 5 | 0.85 | — | — |
| demo_malayalam | 52 | 153 | 8 | 0.79 | — | — |

Teacher agreement is the share of segments where "teacher or not" matches Zoom's speaker name at the same moment.

**Speed and memory.** Speech-to-text takes 28–153 s per class; the Malayalam class is slowest. Peak GPU memory
was about 3.1 GB of 8 GB. The model is unloaded after each run. Through the web app, a 44-minute MP4 gives a full
report in 52 s.

**Finding the teacher.** The teacher's voice agrees with Zoom on 0.77–0.89 of segments in 11 of 12 classes.

\* **weak_B558.** A lesson video starts at minute 34, and its narrator had the most words. In Whisper output its
segments are shorter than Zoom's captions, so the "long captions" rule for video voices missed it, and the narrator
was taken for the teacher. Video voices are now also recognised by a large share of words, 8+ words per segment
and almost no questions:
- teachers ask 3–7 questions per 100 words
- the narrator asked 0.1.

The agreement figure stays low for a different reason. Zoom credits the shared video's audio to the teacher's own
account, so the comparison counts the narrator's segments as "teacher" on the Zoom side.

**What is weaker without a transcript.** Individual attention drops in most classes:
- Children's voices are similar, so several children share one voice group.
- A child's name can only be tied to a voice when the same voice keeps answering to it.

Counts per child are approximate, and the report says so. The teacher's own words (introduction, and the next
factors: homework and conclusion) carry over much better.

## Step 2: + introduction and rapport (2026-12-04)

| Class | Gold | Individual attention | Introduction | Score /100 | LOO label |
|---|---|---|---|---|---|
| average_B435 | Average | 3.17 | 2.25 | 69.4 | Poor |
| average_B516 | Average | 2.64 | 3.25 | 72.5 | Average |
| good_B435 | Good | 1.70 | 3.00 | 56.4 | Poor |
| good_B552 | Good | 2.40 | 2.00 | 55.7 | Poor |
| excellent_B491 | Excellent | 3.30 | 3.00 | 79.3 | Good |
| excellent_B472 | Excellent | 3.65 | 3.00 | 84.3 | Excellent |
| weak_B482 | Poor | 2.09 | 1.00 | 40.6 | Poor |
| weak_B558 | Poor | 3.81 | 2.25 | 78.5 | Good |
| quality-issue_B392 | Poor | 3.83 | 1.50 | 70.8 | Average |
| quality-issue_B441 | Poor | 3.67 | 1.50 | 68.5 | Average |

| Measure | Value |
|---|---|
| Spearman, introduction factor alone | **0.69** |
| Spearman, individual attention alone | −0.34 |
| Spearman, combined score | 0.37 |
| Exact / within one, leave-one-out | 3/10 / 7/10 (baselines 4/10 / 8/10) |

**What the introduction factor gets right.** The three classes whose notes say the teacher went straight in
without rapport score lowest:
- weak_B482: 1.0
- quality-issue_B441: 1.5
- quality-issue_B392: 1.5.

**What it misses.** weak_B558 scores 2.25. Its opening has a greeting, "How are you?" and children answering. The
reviewer still asked for "a better intro"; that is about quality, which rules cannot judge. The planned LLM factor
(step 13) is where that belongs.

**Changes made after reading the masked evidence.** These are general fixes, not tuned thresholds:
- A past-tense "today we learned" no longer counts as stating the topic, and neither does "today I covered".
- Only children known to be in the class count as "named". An unlinked `Name_NN` slot may be a player or a parent.
- The topic may be stated within 10 minutes, after a short revision.

**Privacy fix found in this step.** A child's nickname that is a common English word was left unmasked: it is
neither a Zoom name nor rare. spaCy's small English model (local, CPU) now adds the PERSON names it finds to the
mask. The nickname no longer appears in any report.

**Individual attention, corrected.** Two things changed in this step:
- spaCy created `Name_NN` slots for words that are not names, such as a chess term.
- Factor 1 counted those slots as children being called on.

It now counts only children of the class (`Student_NN`). Linked slots have already been rewritten to `Student_NN`.

**The step 1 statement does not hold.** In step 1, factor 1 seemed to put the six Average, Good and Excellent
classes in order. That depended on masking details. With the current masking:
- average_B435 has all 3 of its children called by name (3.17)
- good_B435 has 2 of 6 (1.70).

The measurement is right: the evidence quotes are real exchanges. But this behaviour does not separate the labels
on this data. The reviewer notes mention it for classes at every level.

**The combined label is still unreliable.** Individual attention rates the Poor classes high, as their reviewer notes
predict (see step 1). The next factors target what made those classes Poor:
- conclusion
- homework
- time for new joiners
- camera and background.

## Step 1: individual attention only (2026-12-04, superseded)

_Superseded by step 2: masking changed, and these factor 1 numbers and the "orders the middle six" reading no
longer hold. Kept as a record._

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
    - rapport and the introduction
    - a conclusion
    - time for new joiners
    - energy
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
