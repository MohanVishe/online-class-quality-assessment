# Online class quality assessment

Rates a recorded online class for children **Poor, Average, Good or Excellent**. Every rating comes with
timestamped, name-masked quotes from the class. It runs on your own machine: the transcript is parsed and masked
locally, and nothing is sent anywhere.

It was built for live online chess classes recorded on Zoom. Input:
- the recording (`.mp4`) alone, or
- Zoom's automatic transcript (`.vtt`), with or without the recording.

With a transcript, Zoom's speaker names tell who is who. With only a recording:
- speech is transcribed locally with faster-whisper (`large-v3-turbo` on an NVIDIA GPU, `small` on CPU);
- voices are told apart by their sound, with CAM++ speaker embeddings via sherpa-onnx;
- the result then goes through exactly the same steps as a Zoom transcript.

## How it works

```
Zoom .vtt ─► parse captions ─► who is who ─► mask names ─► leak scan ─► factors ─► score ─► report
                               teacher,       Teacher_01,    0 real names    each 0–4     weighted,
                               children,      Student_NN,    allowed in      with quoted  0–100, label
                               video account  Name_NN        the output      evidence
```

- **Who is who.** The teacher is the speaker who talks most and makes the teacher's moves: questions, "very good",
  "homework". An account that plays lesson videos speaks in long captions with few questions. It is set aside as
  `Media_01`, so it is neither the teacher nor a child.
- **Masking.**
  - Every speaker gets a pseudonym, and every mention of their name becomes the same pseudonym. So "the teacher
    called on Student_03" stays visible as evidence.
  - Spelling variants are matched fuzzily.
  - spaCy's small English model (local, CPU) finds person names that are not Zoom names, such as nicknames.
  - Other names become `Name_01`, `Name_02`, ... When the same child keeps answering to `Name_04`, that name is linked
    to that child. Children are often called by a nickname, not their Zoom name.
  - Chess words and notation (Knight, Queen, Nf3, e4) are never masked.
  - A leak scan searches the output for every real name it saw. One hit, and no report is produced.
- **Factors.** These are the evaluation criteria, listed in `factors.yaml`. You can switch each one on or off, change
  its weight, or change its parameters there.
  - A factor without enough evidence is marked "not assessed". It is never counted as a failure.
  - Factors are added one at a time. See [docs/APPROACH.md](docs/APPROACH.md).

## Factors so far

| Factor | What it measures | Input |
|---|---|---|
| Individual attention | Children called by name who answered; named exchanges per 10 min; how evenly turns are spread (Gini); children never called on | transcript |
| Introduction and rapport | In the opening minutes: greeting, asking how the children are, introductions, children named and answering, topic stated; flags going straight into revision | transcript |

With fewer than 3 factors, the label is shown as provisional.

## Run it

Needs Docker. Everything runs in the dev container (`.devcontainer/`).

```bash
docker build -f .devcontainer/Dockerfile -t ocqa-dev .devcontainer
docker run --rm -it --gpus all -p 7860:7860 -v "$PWD":/workspace -w /workspace \
  -v "/path/to/class recordings":/data/recordings:ro -v "$PWD/../runs":/data/runs ocqa-dev bash
uv sync
uv run python app.py                                   # web app on http://localhost:7860
uv run python scripts/assess.py --vtt class.vtt --recording class.mp4   # one class, with its transcript
uv run python scripts/assess.py --recording class.mp4                  # one class, recording only
uv run python scripts/eval_recording.py                # recording-only path vs Zoom transcripts
uv run python scripts/run_eval.py                      # all labelled classes: scores, leave-one-out
uv run pytest -q                                       # tests (synthetic transcripts only)
```

Or open the folder in VS Code and choose **Reopen in Container**.

`--gpus all` is needed only for fast speech-to-text on recordings without a transcript. Without a GPU, the app
uses a smaller model on the CPU. The models are downloaded once, on first use:
- Whisper, about 1.6 GB;
- CAM++, about 30 MB.

## Add a factor

1. Write `cqa2/factors/<name>.py`: a class decorated with `@register("<name>")` whose `run(ctx)` returns a
   `FactorResult`, either a score from 0 to 4 with evidence or `insufficient(...)`.
2. Import it in `cqa2/factors/__init__.py`.
3. Add it to `factors.yaml` with a weight and its parameters.
4. Add tests, then run `scripts/run_eval.py` and record the result in `docs/EVALUATION.md`.

## Layout

| Path | What |
|---|---|
| `app.py` | Gradio web app |
| `cqa2/ingest.py` | VTT parsing, speaker turns, transcript coverage |
| `cqa2/roles.py` | Teacher, children, video accounts; linking `Name_NN` to children |
| `cqa2/privacy.py` | Masking and the leak scan |
| `cqa2/factors/` | One file per factor, plus the shared interface in `base.py` |
| `cqa2/scoring.py`, `report.py` | Weighted score and label; the Markdown report |
| `scripts/` | Command-line assessment, evaluation, structure probes (counts only) |
| `docs/` | Approach, evaluation results, privacy |

## Data

The class recordings and transcripts are confidential. They are never in this repository: `.gitignore` excludes
video, audio, `.vtt`, `data/` and `runs/`. Tests use synthetic transcripts only.
