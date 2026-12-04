# Privacy

The classes are of children. The recordings and transcripts are confidential.

## Where the data goes

- **The recordings and transcripts.**
  - They are processed on the local machine only.
  - The app keeps nothing from an upload. The uploaded files are deleted after each run, and Gradio's cache is
    purged after an hour.
- **Masking.**
  - Masking happens before any analysis.
  - Factors, reports and the downloaded JSON see only `Teacher_01`, `Student_NN`, `Media_NN` and `Name_NN`.
  - The mapping from real name to pseudonym exists in memory only, for the length of one run.
- **The leak scan.** Before a report is produced, it searches the masked text for every real name it saw:
  - the speaker names;
  - names people introduced themselves with;
  - rare capitalised words it masked.

  If it finds any, the run stops and no report is shown.
- **Other personal data.** Emails, phone numbers and URLs are masked too.
- **A last masking pass.** After the rules below, the masked lines are checked once more exactly as a prompt shows
  them (`[MM:SS] Speaker: text`): any capitalised word that is not common English, a chess word or a pseudonym part,
  and any spaCy PERSON token, is masked too. Up to three passes, until nothing is left.
- **LLM factors and the review agent.**
  - By default they use a local model (Ollama in Docker, on a private Docker network with no published port).
    Nothing leaves the machine.
  - Groq (a cloud model) is used only when chosen (`OCQA_LLM=groq`) or as a fallback (`OCQA_LLM_FALLBACK=groq`).
    It receives masked text only: before each call, the class-derived part of the request (transcript lines, factor
    summaries, evidence quotes) must pass an **outbound check**, the same test as the last masking pass, line by
    line. A request that fails is not sent; the factor says "not assessed". The fixed prompt wording is ours and is
    not class data.
  - Reviewer notes and gold labels are never put in a prompt.
  - LLM answers can be cached on disk (`OCQA_LLM_CACHE`) so evaluations repeat exactly; the cache holds masked text
    only and lives under `runs/`, outside git.
- **External services otherwise.** Nothing else is sent anywhere. The API key lives in `.env` (git-ignored) or the
  host's environment, never in the image or the repository.
- **The repository.** It contains code and synthetic test data only. `.gitignore` excludes video, audio, `.vtt`,
  `data/` and `runs/`.

## Known limits

- Names outside the roster are found by three rules:
  - spaCy's small English model (PERSON entities);
  - a rare-word rule;
  - a capitalisation rule. A word written capitalised mid-sentence (or before a comma or "?" at a sentence start)
    that never appears in lower case in the same transcript is masked if it is not a common English word
    (zipf < 4.0). This was added on 2026-12-04, after a common first name, neither rare nor recognised by spaCy,
    was found unmasked in a masked transcript.

  A name all three miss is not masked. That covers names that are also common words, such as "Mark", unless spaCy
  catches them, and names written in lower case.
- spaCy sometimes tags chess words or Malayalam words as names. They are masked too, which costs readability, not
  privacy.
- Two-letter names are not matched against the roster.
- The outbound check flags words, not meaning: a name that is also a common English word passes it, as it passes
  the masker. Words our own code writes into evidence (e.g. "Recaps") are allow-listed when they trip it.
