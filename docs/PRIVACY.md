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
- **External services.**
  - Nothing is sent to any external service.
  - If a cloud model is ever enabled for speed, it receives masked text only, after the leak scan passes. It is off
    by default.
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
