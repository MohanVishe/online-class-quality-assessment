# AI interaction history

How AI assistants were used in this project, with the prompts that steered the work.

## Assistants and models

| Where | What | Used for |
|---|---|---|
| Before the build | AI deep-research reports (kept outside this repository) | Surveys of open-source tools for analysing classes, a privacy-first local architecture, and an evaluation framework drawn from the reviewers' notes |
| Development | Claude Code (Claude Opus) in the terminal, working inside a dev container | Design, all code, tests, evaluation runs, debugging, documentation |
| Development | Code map of the repository (Graphify, code only, built offline) | Finding the callers of a function before changing it |
| Inside the app | Qwen3.5 9B through Ollama, local GPU | The four LLM factors and the second reviewer |
| Inside the app, optional | `openai/gpt-oss-120b` on Groq | The same, only when switched on, with masked text that passes the outbound name check |

No recording, transcript or reviewer note was given to a cloud assistant. Claude Code read masked transcripts and
counts only. During one debugging step a real first name showed up in a window of masked text it printed. The masker
was fixed the same hour with the capitalised-names rule (see `PRIVACY.md`).

## The prompts

Verbatim, apart from local paths. Answers to the assistant's setup questions are summarised after them.

**1. Brief (00:48).** The full brief, abridged here to its rules:

> Act as a senior AI engineer. Review the provided research documents and dataset, then independently design,
> build, test, and deliver a working application.
> 1. Study before implementation […]
> 2. Start simple and build incrementally: Create a working MVP first. Prioritise the most important
>    teaching-quality factors that can be extracted reliably and evaluated easily. […]
> 3. Text-first approach: Start with the existing WebVTT transcripts. […]
> 4. Privacy is essential: Process data locally wherever possible. Mask personal names and sensitive information
>    while maintaining consistent speaker identities, such as `Teacher_01` and `Student_01`. Do not send raw
>    recordings or transcripts to external services without explicit approval. […]
> 5. Hardware constraints: The available NVIDIA GPU has approximately 8 GB VRAM. […] Benchmark performance on the
>    actual machine.
> 6. Evaluation quality: […] Every evaluation should be supported by transcript evidence and timestamps. Do not
>    invent evidence or penalise a factor simply because the transcript does not contain enough information to
>    assess it.
> 7. Keep the system modular: Make evaluation factors independently configurable […]
>
> Use the labelled recordings to assess and improve evaluation quality. Do not overfit to the small dataset.

**Setup answers.** A separate GitHub repository; build locally without sending anything to the cloud. If data is
ever sent to a cloud model, mask it first. Ollama runs in Docker. The assistant reads masked text only. Later: "you
can go with masking first and then give it to groq if slm are lagging."

**2. (01:37)** Commit, start factor 2

**3. (01:51)** commit , mp4 next , then go with other factor commits one it is done.

**4. (02:39)** go with all the remaining important factors

**5. (03:13)**
> go with other also which are in not built section :
> 1. we can have other factors if needed check and add them .
> 2. arrange them in order of if they are acutally usefull in detection if not we will reduce or remove them
> 3. An LLM-based factor : lets work on them install ollama or use groq key which we have after masking so we can
>    get proper detials
> 4. analysis all the different factores though llm agent.
>
> Fix the pending . test and deploy api then we will work on reviewing code .

Notes added while that ran: "deepreseach and go with best mode for this task." Also: "check this reseach it also
contain models if any good fit you can check and use for here".

**6. (09:17)** Now add proper report to show. Test the complete applicaiton . push on github repo open . also test
for other data. Update code with /code-map , review with /ponytail , update documentation details /unslop
/slopmonster

**7. (09:42)** continue : once done complete all the pending requirements and docs .

**8.** A screenshot of the Good B435 class rated Poor (42.0), and:

> 1. Document Processing Transparency: When documents are uploaded through the UI, immediately show that processing
> has started. Display the current processing stage and explain what the system is doing at each step. Keep the
> process transparent so users know what is happening instead of seeing no feedback.
> 2. Review Evaluation Weights and Strictness: I tested a document that should receive a Good rating, but the system
> classified it as Poor. The required details are being extracted correctly, so the issue appears to be with our
> evaluation logic. Review the evaluation weights, scoring factors, and strictness to understand why the score is
> lower than expected.
> 3. Test the Entire Dataset and Calibrate Evaluation: Run the evaluation against all documents in the provided
> dataset. Compare the model's predictions with the actual expected scores/ratings for each document. Generate a
> detailed report showing: document name, extracted information, model-predicted rating, actual expected rating,
> score breakdown by evaluation factor, differences and possible reasons for incorrect ratings. Based on the
> results, adjust the evaluation weights, factors, and scoring thresholds to improve accuracy.
> 4. Final Validation and Reporting: Repeat the evaluation after making adjustments. Continue testing and
> fine-tuning until the predicted ratings are reasonably aligned with the expected ratings. Once the evaluation is
> working correctly, share the updated evaluation weights, scoring configuration, and a final comparison report
> with the results.

What came of it: [EVALUATION.md](EVALUATION.md) step 13 and [COMPARISON.md](COMPARISON.md).

## What came out of it, and what went wrong

The full record of every step, with numbers, is in [EVALUATION.md](EVALUATION.md). The turning points:

- **A transcript-only overall score was no better than guessing** in an earlier attempt, so this build scores the
  reviewers' own criteria one factor at a time, each with quoted evidence.
- **Masking was fixed three times** after the leak checks found gaps: names that are common English words, a
  contraction read as a name ("Isn" from "Isn't"), and a trailing apostrophe.
- **The cloud check first refused every request.** It flagged short words. It now uses the same test as the masker's
  last pass, line by line, on the class-derived text only.
- **Groq's free daily quota ran out** during a full evaluation, so evaluation and deployment use the local
  Qwen3.5 9B. It was benchmarked on this machine against Qwen3.5 4B and Qwen3 8B.
- **Code review** (the `ponytail-review` skill) found that a network error to Groq could crash a whole assessment,
  and that one reviewer call sent LLM-written text without the outbound check. Both were fixed and are covered by
  tests in `tests/test_llm.py`.

## Why the raw logs are not attached

The full session logs hold tool output from the confidential class data: masked transcript windows and per-class
measurements. The challenge rules forbid exposing the recordings, so only the prompts and the decision record above
are published. A redacted export can be shared privately on request.
