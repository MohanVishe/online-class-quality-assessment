# Privacy: what happens to a class recording

The classes are of children, so the recordings and transcripts are treated as confidential.

**In one line:** everything runs on your own machine, names are replaced before any analysis, and nothing leaves
the machine unless you switch on the cloud option, which then only gets masked text that passed a name check.

```mermaid
flowchart TD
    U[You upload .vtt and/or .mp4] --> M[Mask names on your machine<br/>Teacher_01, Student_03, Name_07]
    M --> X{Leak scan:<br/>any real name left?}
    X -- yes --> Stop[Stop. No report.]
    X -- no --> F[Factors and local LLM<br/>on your machine]
    F --> Rep[Report: masked quotes and numbers]
    F -. only if you switch it on .-> G{Outbound check<br/>on the exact text}
    G -- passes --> Cloud[Cloud LLM gets masked text]
    G -- fails --> NA[Not sent. Factor says 'not assessed'.]
    U --> Del[Uploads deleted when the run ends]
```

## Each kind of input

**Transcript (`.vtt`)**

| Step | What happens |
|---|---|
| Read | Captions and Zoom speaker names, in memory |
| Masked | Teacher → `Teacher_01`, children → `Student_NN`, video accounts → `Media_NN`, other names → `Name_NN`. Emails, phone numbers and links too |
| Checked | Leak scan: one real name left in the output and no report is produced |
| Sent anywhere | Masked text to the local LLM. To a cloud LLM only if you switch it on, and only after the outbound check |
| Kept | Nothing. The name-to-pseudonym map exists only during the run |

**Audio (inside the `.mp4`)**

| Step | What happens |
|---|---|
| Read | Extracted to a temporary file |
| Turned into | Text (faster-whisper, only if there is no transcript), voice groups (CAM++), pitch and loudness numbers (Praat) |
| Sent anywhere | No. Audio never leaves the machine and no LLM hears it |
| Kept | Nothing. The temporary file is deleted when the run ends |

**Video frames (inside the `.mp4`)**

| Step | What happens |
|---|---|
| Read | One downscaled frame about every 20 seconds, in memory |
| Turned into | Numbers only: face found or not, face brightness, backdrop present or not, camera on or off |
| Sent anywhere | No. No model sees an image |
| Kept | Nothing. Frames are not saved |

Because no image is stored or sent, there is nothing to blur. If a future version sends frames to a vision model,
it must blur faces first and use a local model.

## How names are found

Four finders work together, then a last pass and a scan:
1. **Zoom speaker names**, matched in the text even when spelled differently.
2. **spaCy** (a small local English model) for person names that are not Zoom names, such as nicknames.
3. **A rare-word rule**: capitalised words that are not everyday English.
4. **A capitalisation rule**: a word always written with a capital mid-sentence that is not a common English word
   (this catches common first names that the other rules miss).

Chess words and notation (Knight, Queen, Nf3, e4) are never masked. When the same child keeps answering to
`Name_04`, that name is linked to that child, because children are often called by a nickname.

**Last pass and leak scan.** The masked lines are checked again exactly as a prompt shows them, up to three times.
Then the output is searched for every real name seen in the class. One hit, and the run stops.

## Using a cloud LLM safely

By default the LLM factors run on a local model (Ollama, on a private Docker network with no published port). If
your machine cannot run one, you can let a cloud model answer instead: `OCQA_LLM=groq`, or `OCQA_LLM_FALLBACK=groq`
to use it only when the local model fails.

Before every cloud call, the exact class-derived text in the request (transcript lines, factor summaries, quotes)
goes through the **outbound check**, the same test as the masker's last pass. If it finds a word that might be a
name, the request is not sent and that factor says "not assessed". Labels are never put in a prompt.

## Optional tracing (Langfuse)

If you set `LANGFUSE_HOST` and its keys, every LLM call is recorded as a trace (prompt, answer, which quotes were
kept). Traces hold masked text only. Point it at a Langfuse you run yourself. A hosted Langfuse is a cloud service,
so each trace first goes through the same outbound check as a cloud LLM call, and one that fails is not sent.
If Langfuse is not reachable, tracing switches itself off for the rest of the run instead of slowing it down.

## Known limits

- A name that is also a common English word (such as "Mark") or written in lower case can slip past the finders
  unless spaCy catches it. The outbound check has the same blind spot.
- Two-letter names are not matched against the roster.
- spaCy sometimes takes a chess word or a Malayalam word for a name. It is masked anyway: that costs readability,
  not privacy.

## The repository

Code and synthetic test data only. `.gitignore` excludes video, audio, `.vtt`, `data/` and `runs/`. Secrets live in
`.env` (git-ignored) or the host's environment.
