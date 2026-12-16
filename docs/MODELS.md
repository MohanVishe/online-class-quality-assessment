# Models: what each one does, and why it was picked

Every model runs on your own machine. Nothing here needs an account, a key or an internet connection after the
first download. The only cloud option (Groq) is off unless you switch it on, and even then it only receives
masked text ([PRIVACY.md](PRIVACY.md)).

```mermaid
flowchart LR
    A[Zoom transcript .vtt] --> N[spaCy: find names to mask]
    R[Recording .mp4] --> W[faster-whisper: speech to text]
    R --> C[CAM++: whose voice is this?]
    R --> F[OpenCV: frames, face, brightness, backdrop]
    R --> P[Praat: pitch of the voice]
    W --> N
    C --> N
    N --> L[Gemma 4 E4B: four narrow questions]
    N --> Rules[Rules: counts with quotes]
    L --> S[Score and report]
    Rules --> S
    F --> S
    P --> S
```

## The table

| Job | Model | Size | Runs on | Used when |
|---|---|---|---|---|
| Finding names to hide | spaCy `en_core_web_sm` | small, CPU | CPU | every class |
| Speech to text | faster-whisper `large-v3-turbo` (GPU) or `small` (no GPU) | about 1.6 GB | GPU, or CPU | only when there is no Zoom transcript |
| Telling voices apart | CAM++ speaker embeddings (3D-Speaker, via sherpa-onnx) | about 30 MB | CPU | only when there is no Zoom transcript |
| Faces in video frames | OpenCV Haar cascades | ships with OpenCV | CPU | when the recording is given |
| Voice pitch | Praat (through parselmouth) | not a model: signal processing | CPU | when the recording is given |
| The four LLM factors and the second reviewer | Gemma 4 E4B (`gemma4:e4b`) through Ollama | 6.6 GB | GPU (8 GB is enough) | every class, unless the LLM is switched off |
| Optional cloud LLM | `openai/gpt-oss-120b` on Groq | – | cloud | only if `OCQA_LLM=groq` or as a fallback you switch on |

## Why each one

**Gemma 4 E4B for the LLM factors.**
- It fits an 8 GB GPU with room for an 8-minute transcript window.
- It is the one local model kept on this machine for every project, so the app adds no extra 6–7 GB download.
- Measured on the 10 labelled classes against Qwen3.5 9B, the model used before
  ([EVALUATION.md](EVALUATION.md#the-local-model-qwen35-9b--gemma-4-e4b)):

  | | Qwen3.5 9B | Gemma 4 E4B |
  |---|---|---|
  | Class score vs labels (Spearman) | 0.73 | 0.67 |
  | Opening quality alone | 0.41 | 0.76 |
  | Closing quality alone | 0.47 | 0.59 |
  | Response to wrong answers alone | 0.35 | −0.03 |

  Neither is clearly better: Qwen gives a slightly better overall ranking, Gemma reads openings and closings much
  better. With ten classes a difference of 0.06 is within noise, so the shared, smaller-footprint model stays.
- Repeatable: two classes re-run with no answer cache gave identical factor scores.
- **Other options, not measured here:** any Ollama model that fits your GPU works (`OLLAMA_MODEL=...` or
  `./install.sh --model ...`). If you have a 16 GB GPU or more, a larger model is worth trying on the wrong-answer
  factor, which is where Gemma is weakest. Run `scripts/run_eval.py` before and after and keep the better one.

**faster-whisper `large-v3-turbo` for speech to text.** It is the usual choice for accurate English speech to text
on an 8 GB GPU, and faster-whisper runs it in half precision. On the 12 classes the recording-only path picked the
same teacher as Zoom's speaker names on 77–89% of segments in 11 of them. Without a GPU the app uses `small`,
which is faster on a CPU and less accurate.

**Why not Gemma for speech to text too?** Gemma 4 E4B can take audio, and reusing it would save the Whisper
download. It does not fit this pipeline: every spoken segment needs a start and end time, because those times tell
voices apart and timestamp every piece of evidence. Gemma returns text without timings, and a 45-minute class would
have to be cut into chunks that each mix several speakers. Whisper gives timed segments, so it stays.

**Keeping the load moderate (an 8 GB GPU, 16 GB RAM).**
- Whisper runs only when there is no Zoom transcript, and it is unloaded before the LLM runs, so the two never share
  the GPU. Ollama unloads Gemma 60 seconds after its last call (`OLLAMA_KEEP_ALIVE`).
- With Gemma loaded, the GPU showed about 5.7 GB in use (measured during `scripts/eval_recording.py`).
- Video and voice measures run on the CPU, one frame about every 20 seconds.
- Disk: the LLM is 6.6 GB and the Whisper model about 1.6 GB, downloaded once. The app image was 10.5 GB because the
  installer's download cache was left inside it; the Dockerfile now keeps that cache outside the image, and the rebuilt image is 5.8 GB.
- No GPU: `./install.sh --cpu` uses Whisper `small` on the CPU. Too little memory for the LLM: `--no-llm`, and the
  four LLM factors say "not assessed".

**CAM++ for telling voices apart.** A small ONNX model that runs on the CPU with no account or token. The common
alternative, pyannote, needs PyTorch and a Hugging Face token. The weak spot is children: their voices are similar,
so several children can end up in one voice group. The report says so when a class has no transcript.

**spaCy `en_core_web_sm` for names.** Small and fast on a CPU. It is one of four name finders: Zoom's own speaker
names, a rare-word rule and a capitalised-word rule catch what it misses, and the leak scan blocks any report that
still contains a name seen in the class. The larger `en_core_web_trf` would find more names at a much higher cost;
the leak scan is the safety net that matters.

**OpenCV Haar cascades for faces.** They are built into OpenCV and fast on a CPU. They miss turned and small faces
more often than newer detectors. **Tested and not adopted: OpenCV's YuNet** (a 232 KB ONNX model, also CPU). The
whole evaluation was re-run with YuNet in place of Haar on the same frames, with everything else unchanged
(2026-12-17):

| | Haar (shipped) | YuNet |
|---|---|---|
| Camera on, face visible, alone (Spearman) | 0.28 | 0.13 |
| Backdrop, alone | 0.57 (10 classes) | 0.69 (9 classes) |
| Class score (Spearman) | 0.67 | 0.62 |
| Exact labels, held out | 5/10 | 3/10 |

Why it did worse was not measured. The frame rules (face size, the share-screen thumbnail) were tuned around Haar,
so a fair YuNet version would need its own thresholds and more labelled classes to set them. Haar stays.

**Praat for pitch.** Not a learned model: a standard phonetics tool for measuring how much the voice's pitch varies.
Only numbers are kept.

## What no model sees

- **Video frames** are read in memory, turned into numbers (face found or not, brightness, backdrop or not) and
  thrown away. No frame is saved, and no LLM sees an image. If a future version sends frames to a vision model, it
  must blur faces first and use a local model.
- **Audio** is turned into text and pitch numbers on your machine, then deleted when the run ends.
- **Real names** never reach the LLM: it only gets the masked transcript.

## Changing a model

| To change | Set | Then |
|---|---|---|
| The LLM | `OLLAMA_MODEL` (and pull it: `docker exec ollama ollama pull <name>`) | `scripts/run_eval.py`, compare with [EVALUATION.md](EVALUATION.md) |
| Speech to text | `ASR_MODEL` | `scripts/eval_recording.py` |
| The voice model | `SPEAKER_MODEL` (path to an ONNX speaker-embedding model) | `scripts/eval_recording.py` |
