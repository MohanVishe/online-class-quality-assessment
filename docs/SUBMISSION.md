# Approach, results and limits

**Approach.** Before any code, I researched: which factors decide the quality of a children's online class, what the
provided data can show, and how to process it without exposing anyone. Scoring a whole transcript with an LLM proved
no better than guessing, so the app checks each behaviour reviewers care about on its own: the opening, checking
understanding, homework, the recap, the 8x8 background, camera and voice energy. Rules count what can be counted,
OpenCV and Praat measure video and voice, and a local LLM judges what rules miss, like how a teacher responds to a
wrong move.

A single number cannot justify a rating. Every factor in the report shows the timestamped quotes and measurements
behind its score, and the report says when a basic standard changed the label. Reviewers see why a class got its
rating and can change weights or standards in one config file.

Privacy shaped every choice. Names become `Teacher_01` and `Student_NN` before analysis, and only open-weight models
run locally, so no personal data leaves the machine.

**What worked.** On the 10 labelled classes, scores rank with the reviewers' labels at Spearman 0.73. Held out, 6 of
10 labels are exact (guessing gets 4) and all 10 are within one label.

**What failed.** Counting children called by name pointed the wrong way; praise counts, lighting and an LLM tone
rating added no signal.

**Limitations:**
- Compute: an 8 GB GPU caps the LLM at 9B parameters, and each class takes about 4 minutes. A larger model would
  judge teaching moments better.
- Privacy: keeping data local ruled out stronger cloud models.
- Time: 24 hours left facial expression and speech emotion unbuilt, and ten labelled classes are too few to learn
  weights or test them honestly; more labelled data would fix this.
