# Online class quality assessment

Rates a recorded online class for children **Poor, Average, Good or Excellent**. Every rating comes with
timestamped, name-masked quotes from the class. It runs on your own machine: the transcript is parsed and masked
locally, and the LLM factors use a local model through Ollama. A cloud model (Groq) is used only if you switch it
on, and then it receives masked text that has passed an outbound name check.

It was built for live online chess classes recorded on Zoom. Input:
- the recording (`.mp4`) alone, or
- Zoom's automatic transcript (`.vtt`), with or without the recording.

With a transcript, Zoom's speaker names tell who is who. With only a recording:
- speech is transcribed locally with faster-whisper (`large-v3-turbo` on an NVIDIA GPU, `small` on CPU)
- voices are told apart by their sound, with CAM++ speaker embeddings via sherpa-onnx
- the result then goes through exactly the same steps as a Zoom transcript.

## Install and run (one command)

**You need:**
- Docker with Compose v2.24 or newer, running. On Windows: Docker Desktop with WSL 2.
- About 15 GB of free disk: the app image, the local LLM (6.6 GB) and the speech models.
- Optional: an NVIDIA GPU with the NVIDIA Container Toolkit, or Docker Desktop's GPU support on Windows. Without one,
  everything runs on the CPU, more slowly.

```bash
git clone https://github.com/MohanVishe/online-class-quality-assessment.git
cd online-class-quality-assessment
./install.sh            # on Windows: run this in a WSL (Ubuntu) terminal or Git Bash
```

`install.sh` checks Docker, uses the GPU if Docker can reach one, builds the app, starts a local Ollama container,
pulls the model and waits until the app answers. Then open **http://127.0.0.1:7870**, upload a class recording
(`.mp4`) and/or its Zoom transcript (`.vtt`), and press **Assess the class**. A live panel shows each step.

| Option | What it does |
|---|---|
| `./install.sh --cpu` | No GPU: CPU only (adds `docker-compose.cpu.yml`) |
| `./install.sh --no-llm` | Skip the local LLM; the four LLM factors then say "not assessed" |
| `./install.sh --model <name>` | Another Ollama model (default `gemma4:e4b`) |
| `OCQA_PORT=8080 ./install.sh` | Another port (default 7870) |
| `OCQA_SAMPLES=/path/to/reports ./install.sh` | Show saved assessments (`*.json`) in a **Past assessments** tab |

**Stop:** `docker compose -p ocqa down`. **Start again:** `./install.sh` (fast once built). **Logs:**
`docker compose -p ocqa logs -f app`. **Remove everything:** `docker compose -p ocqa down --rmi local` and
`docker volume rm ollama ocqa-models`.

**Sharing it:** the app listens on 127.0.0.1 only. To give someone a link, set `OCQA_API_TOKEN` (protects the JSON
API) and put a tunnel in front, for example `docker run -d --network ocqa-net cloudflare/cloudflared tunnel --url
http://ocqa-app:7860`. Anyone with the link can use the upload page.

**If something fails:**
- "Docker is installed but not running": start Docker Desktop and run `./install.sh` again.
- GPU errors on start: run `./install.sh --cpu`.
- The LLM factors say "not assessed": check `docker exec ollama ollama list` (or `docker compose -p ocqa logs
  ollama`) and that the model finished downloading.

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

## Factors

Factors marked *context* have weight 0: they appear in the report with their evidence but do not move the score,
because on the labelled classes they showed no signal or pointed the wrong way ([EVALUATION.md](docs/EVALUATION.md)).

| Factor | What it measures | Input |
|---|---|---|
| Individual attention *(context)* | Children called by name who answered. Named exchanges per 10 min. How evenly turns are spread (Gini). Children never called on | transcript |
| Introduction and rapport | In the opening minutes: greeting, asking how the children are, introductions, children named and answering, topic stated. Flags going straight into revision | transcript |
| Homework | Homework set, made concrete, near the end, children respond. Checking old homework does not count | transcript |
| Conclusion | In the last minutes: recap, asking for doubts, the next class, goodbye | transcript |
| New joiners | When a new child is mentioned: invited to introduce themselves, or only asked a quick question | transcript |
| Checks for understanding | Whole-class responses, reasoning prompts ("why?", "what if?"), follow-ups ("are you sure?") per 10 min. A bare "understood?" earns nothing | transcript |
| Warmth *(context)* | Praise and encouragement per 10 min, kind handling of mistakes, harsh remarks | transcript |
| Technical readiness | Moments where sound, video, screen or connection problems are raised. Silences over a minute | transcript (+ audio) |
| Backdrop | A branded backdrop behind the teacher (the detector looks for a light logo on a dark ground) | video frames |
| Camera on, face visible | Camera-off cards and face detection while the teacher speaks | video frames |
| Lighting *(context)* | Median brightness of the teacher's face | video frames |
| Voice energy | Pace (words per minute of teacher speech) and pitch variation of the teacher's voice | audio |
| Children's share of talk | Children's share of all words. The longest stretch with no child speaking | transcript |
| Opening quality (LLM) | Greeting, rapport and engaging the children before teaching, in the first 8 minutes | transcript + LLM |
| Closing quality (LLM) | Recap, checking learning, next steps and a warm goodbye, in the last 8 minutes | transcript + LLM |
| Pleasant, patient tone (LLM) *(context)* | Wording, praise and patience in three 5-minute samples across the class | transcript + LLM |
| Responds to wrong answers (LLM) | After a wrong answer, whether the teacher guides with a hint, explains why, or only gives the right move | transcript + LLM |

The video and voice factors need the recording. With a transcript alone they are "not assessed", and the other
weights are renormalised. Frames are analysed with OpenCV and pitch with Praat (parselmouth), both locally on the
CPU, and only numbers are kept. With fewer than 3 assessed factors, the label is shown as provisional.

**How the LLM is used.** It never scores a class. Each LLM factor asks one narrow question about one part of the
masked transcript and gets a 0–4 rating with quotes. Code then looks every quote up in the transcript, and a rating
with no quote found there is dropped. Without an LLM these factors are "not assessed".

**Second reviewer.** After scoring, an LLM reads every factor's result and evidence. It marks the factors whose
evidence looks thin, and gives its own label, strengths and improvements. The report shows this next to the score,
and it never changes the score.

## Results

Ten labelled classes (2 Excellent, 2 Good, 2 Average, 4 Poor), local model Gemma 4 E4B. Full tables and how to
reproduce them: [docs/EVALUATION.md](docs/EVALUATION.md). A review of the method and the code:
[REVIEW.md](REVIEW.md).

- **The score ranks the classes the right way.** Spearman 0.67 with the labels (permutation p = 0.02). With ten
  classes the 95% interval is wide: 0.05 to 0.95.
- **It does not predict the exact label reliably.** Held out, exact labels land between 3 and 6 of 10 depending on
  which choices are refitted inside the fold. Always guessing the most common label gets 4.
- **"Within one label" is set by the basic-standards rule,** not by the score: the rule alone is within one label
  for all ten classes.
- **Single factors agree with the labels best:** the LLM's opening rating (0.76), the rule-based introduction
  (0.74), the LLM's closing rating (0.59) and the backdrop (0.57).

The weights and the basic-standards rule were chosen while looking at these ten classes. Read the label as a first
indication and the evidence as the result.

**Basic standards.** The backdrop, camera and face, technical readiness and the opening are also standards
(`standards:` in `factors.yaml`). Failing one caps the label at Average; passing all four floors it at Average. The
report says when this changed the label.

**Language.** The rules and the LLM prompts read English only. When fewer than 90% of a transcript's words are
everyday English, the label is marked provisional and the report says the tool could not read the class.

**Scripts.** `run_eval.py` (all classes, leave-one-out), `honest_eval.py` (baselines, the rule alone, refitting
inside each fold), `compare_report.py` (per-class breakdown), `rank_factors.py` (each factor alone and removed),
`what_if.py` (weight changes), `calibrate.py` (fitted weights, nested leave-one-out),
`eval_recording.py` (recording-only path against Zoom transcripts).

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

For the LLM factors, run Ollama in Docker on a network the app can reach, and pull a model:

```bash
docker network create ocqa-net
docker run -d --gpus all --name ollama --network ocqa-net -v ollama:/root/.ollama ollama/ollama
docker exec ollama ollama pull gemma4:e4b
# then start the dev container with --network ocqa-net and set OLLAMA_BASE_URL=http://ollama:11434 in .env
```

Settings are environment variables, all listed in `.env.example`.

## Deploy (API and web UI)

`api.py` serves the API and the web UI from one process. `Dockerfile` builds the production image, and
`docker-compose.yml` runs it next to the Ollama container. Only port 7870 on 127.0.0.1 is published.

```bash
docker compose -p ocqa up -d --build      # add --profile ollama on a machine without the ollama container
curl -s http://127.0.0.1:7870/health
curl -s -F transcript=@class.vtt -F recording=@class.mp4 "http://127.0.0.1:7870/assess?format=html" > report.html
```

| Endpoint | What |
|---|---|
| `GET /health` | Status, the LLM backend and model, the factors switched on |
| `POST /assess` | Multipart `transcript` (.vtt) and/or `recording`. Returns JSON, or `?format=md` / `?format=html` |
| `/` | The web UI: upload, read the report, download HTML, Markdown and JSON |
| `/docs` | OpenAPI page |

When `OCQA_API_TOKEN` is set, `/assess` needs `Authorization: Bearer <token>`. Set it before exposing the port
beyond your own machine. The server processes one class at a time and deletes each upload when its run ends.

`--gpus all` is needed only for fast speech-to-text on recordings without a transcript. Without a GPU, the app
uses a smaller model on the CPU. The models are downloaded once, on first use:
- Whisper, about 1.6 GB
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
| `app.py`, `api.py` | Gradio web app. FastAPI server that mounts it |
| `cqa2/ingest.py` | VTT parsing, speaker turns, transcript coverage |
| `cqa2/roles.py` | Teacher, children, video accounts. Linking `Name_NN` to children |
| `cqa2/privacy.py` | Masking and the leak scan |
| `cqa2/factors/` | One file per factor, plus the shared interface in `base.py` |
| `cqa2/llm.py` | Ollama and Groq calls, the outbound name check, quote verification |
| `cqa2/review.py` | The second reviewer |
| `cqa2/scoring.py`, `report.py`, `report_html.py` | Weighted score and label. The Markdown and HTML reports |
| `scripts/` | Command-line assessment, evaluation (`run_eval.py`), factor ranking (`rank_factors.py`), local model benchmark (`bench_llm.py`) |
| `install.sh` | One-command install: Docker checks, GPU or CPU, build, local LLM, health check |
| `Dockerfile`, `docker-compose.yml`, `docker-compose.cpu.yml` | Production image, local deployment, CPU-only override |
| `docs/` | Approach, evaluation results, privacy |

## Data

The class recordings and transcripts are confidential. They are never in this repository: `.gitignore` excludes
video, audio, `.vtt`, `data/` and `runs/`. Tests use synthetic transcripts only.
