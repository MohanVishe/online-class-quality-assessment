"""Mask personal names before anything is analysed, shown or sent anywhere.

- Every Zoom speaker gets a stable pseudonym: Teacher_01, Student_01, Student_02, ...
- Every mention of a speaker's name in the text becomes that speaker's pseudonym, so "the teacher called on
  Student_03" survives as evidence. Spelling variants are matched fuzzily.
- Other likely names (self-introductions, rare capitalised words) become stable slots Name_01, Name_02, ...
  When the same child keeps answering to a slot, it is linked to that child (roles.link_names).
- Chess words and notation are never masked.
- A leak scan then searches the masked output for every roster name. Any hit stops the run.

The raw-name -> pseudonym mapping lives in memory only.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from rapidfuzz import fuzz
from wordfreq import zipf_frequency

from .ingest import UNKNOWN, Cue

CHESS = {
    "king", "queen", "rook", "bishop", "knight", "pawn", "pawns", "castle", "castling", "check", "checkmate",
    "mate", "stalemate", "board", "chess", "fianchetto", "zugzwang", "passant", "en", "gambit", "sicilian",
    "ruy", "lopez", "caro", "kann", "italian", "french", "scandinavian", "philidor", "petrov", "london",
    "giuoco", "piano", "alekhine", "pirc", "nimzo", "scotch", "evans", "fried", "liver", "lichess", "puzzle",
    "puzzles", "opening", "endgame", "middlegame", "fork", "pin", "skewer", "rank", "file", "diagonal",
}
# Words that appear in Zoom display names but are not names.
GENERIC = {
    "iphone", "ipad", "android", "galaxy", "samsung", "redmi", "oppo", "vivo", "laptop", "desktop", "phone",
    "mobile", "tablet", "user", "zoom", "admin", "guest", "host", "mom", "mum", "dad", "papa", "mummy",
    "mother", "father", "teacher", "tutor", "coach", "sir", "maam", "mam", "academy", "class", "classes",
    "online", "the", "and", "from", "for", "kids", "kid", "student", "trainer", "faculty", "team", "official",
    "x8", "eight", "s", "pc", "hp", "dell", "lenovo", "unknown", "speaker", "voice", "recap", "recaps",
}
WORD = re.compile(r"[A-Za-z][A-Za-z0-9'’]*")
SELF_NAMED = re.compile(r"\b(?:my name is|my name's|myself|this is)\s+([A-Za-z][a-z]{2,})", re.I)
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")
URL = re.compile(r"\bhttps?://\S+|\bwww\.\S+", re.I)
PHONE = re.compile(r"(?<!\d)(?:\+?\d[\s-]?){10,13}(?!\d)")
RARE = 2.6       # zipf frequency below this: not an everyday English word
FUZZY = 85       # rapidfuzz ratio for a spelling variant of a roster name


@lru_cache(maxsize=1)
def _ner():
    """spaCy's small English model (CPU, local). Optional: masking still works without it, with less recall."""
    try:
        import spacy
        return spacy.load("en_core_web_sm", disable=["parser", "lemmatizer", "tagger", "attribute_ruler"])
    except (ImportError, OSError):
        return None


def person_tokens(texts: list[str]) -> set[str]:
    """Lower-cased word tokens inside PERSON entities, excluding chess and generic words."""
    nlp = _ner()
    if nlp is None:
        return set()
    out = set()
    for doc in nlp.pipe(texts, batch_size=256):
        for ent in doc.ents:
            if ent.label_ != "PERSON":
                continue
            for tok in re.findall(r"[A-Za-z]{3,}", ent.text):
                low = tok.lower()
                if tok[0].isupper() and low not in CHESS and low not in GENERIC and _zipf(low) < 5.0:
                    out.add(low)
    return out


PSEUDO_WORDS = {"teacher", "student", "media", "name"}


def line(c) -> str:
    """One masked caption as every prompt shows it."""
    m, s = divmod(int(c.start), 60)
    return f"[{m:02d}:{s:02d}] {c.speaker}: {c.text}"


def residual_names(texts: list[str], max_zipf: float = 3.0) -> set[str]:
    """Words in (masked) text that may still be names: spaCy PERSON tokens, and capitalised words that are not
    common English, chess words or pseudonym parts."""
    caps = set()
    for s in texts:
        for w in re.findall(r"(?<![\w_'’])[A-Z][a-z]{2,}(?![\w_]|['’][a-rt-z])", s):   # not "Isn" of "Isn't"
            low = w.lower()
            if low not in CHESS and low not in GENERIC and low not in PSEUDO_WORDS and _zipf(low) < max_zipf:
                caps.add(low)
    return caps | (person_tokens(texts) - PSEUDO_WORDS)


WORD_CASE =re.compile(r"[A-Za-z]{3,}")


def capitalised_names(texts: list[str], max_zipf: float = 4.0) -> set[str]:
    """Words that look like names in this transcript: written capitalised mid-sentence (or opening a sentence right
    before a comma or "?", as in "Name, are you there?") and never written in lower case anywhere in it. Catches
    names that are common enough to pass the rarity test, e.g. many Indian and Western first names (zipf 2.9-3.3).
    Masking a non-name by mistake only costs readability, never privacy."""
    lower_seen, cands = set(), set()
    for s in texts:
        lower_seen |= {w for w in WORD_CASE.findall(s) if w.islower()}
        for m in re.finditer(r"[A-Za-z]+(?:['’][A-Za-z]+)?", s):
            w = re.sub(r"['’]s$", "", m.group(0))
            if len(w) < 3 or not w.isalpha() or not w[0].isupper() or not w[1:].islower():   # skips "Isn't"
                continue
            before = s[:m.start()].rstrip()
            sentence_start = not before or before[-1] in ".!?…"
            after = s[m.end():m.end() + 1]
            if not sentence_start or after in (",", "?"):
                cands.add(w.lower())
    return {w for w in cands - lower_seen if w not in CHESS and w not in GENERIC and _zipf(w) < max_zipf}


@lru_cache(maxsize=50_000)
def _zipf(w: str) -> float:
    return zipf_frequency(w, "en")


def _tokens(display_name: str) -> list[str]:
    toks = [t.lower() for t in re.findall(r"[A-Za-z]+", display_name)]
    return [t for t in toks if len(t) >= 3 and t not in GENERIC and t not in CHESS]


@dataclass
class Masked:
    cues: list[Cue]
    teacher: str                      # pseudonym
    children: list[str]               # pseudonyms, in order of first appearance
    leaks: list[str] = field(default_factory=list)   # count-only descriptions, never the name itself
    stats: dict = field(default_factory=dict)


class Masker:
    def __init__(self, teacher: str, children: list[str], media: list[str] = ()):
        self.alias = {teacher: "Teacher_01"}
        for i, ch in enumerate(children, 1):
            self.alias[ch] = f"Student_{i:02d}"
        for i, m in enumerate(media, 1):
            self.alias[m] = f"Media_{i:02d}"
        owners: dict[str, set[str]] = {}
        for raw, ali in self.alias.items():
            for t in _tokens(raw):
                owners.setdefault(t, set()).add(ali)
        # A token shared by two speakers (a family surname) can't point to one of them.
        self.token_alias = {t: (next(iter(a)) if len(a) == 1 else "[NAME]") for t, a in owners.items()}
        self.extra: set[str] = set()   # self-introduced names, found in a first pass
        self.slots: dict[str, str] = {}  # other names -> Name_01, Name_02, ... (stable within one class)
        self.counts = {"roster": 0, "fuzzy": 0, "other": 0}

    def _slot(self, low: str) -> str:
        if low not in self.slots:
            near = max(self.slots, key=lambda s: fuzz.ratio(low, s), default=None)
            if near and fuzz.ratio(low, near) >= FUZZY:
                self.slots[low] = self.slots[near]
            else:
                self.slots[low] = f"Name_{len(set(self.slots.values())) + 1:02d}"
        return self.slots[low]

    @staticmethod
    def _chess_like(low: str) -> bool:
        return any(fuzz.ratio(low, w) >= 80 for w in CHESS if len(w) >= 5)

    def learn_self_named(self, texts: list[str]) -> None:
        for t in texts:
            for m in SELF_NAMED.findall(t):
                w = m.lower()
                if w not in CHESS and w not in GENERIC and _zipf(w) < 3.5:
                    self.extra.add(w)

    def _word(self, m: re.Match) -> str:
        tok = m.group(0)
        base = re.sub(r"['’]s$|['’]+$", "", tok)   # "Name's" and a bare trailing apostrophe ("Name' yeah")
        suffix = tok[len(base):]
        low = base.lower()
        if any(ch.isdigit() for ch in base) or low in CHESS:
            return tok
        if low in self.token_alias:
            self.counts["roster"] += 1
            return self.token_alias[low] + suffix
        if low in self.extra or low in self.slots:
            self.counts["other"] += 1
            return self._slot(low) + suffix
        if len(low) >= 4 and _zipf(low) < RARE:
            best = max(self.token_alias, key=lambda r: fuzz.ratio(low, r), default=None)
            if best and fuzz.ratio(low, best) >= FUZZY:
                self.counts["fuzzy"] += 1
                return self.token_alias[best] + suffix
            if base[:1].isupper() and low not in GENERIC and not self._chess_like(low):
                self.counts["other"] += 1
                return self._slot(low) + suffix
        return tok

    def text(self, s: str) -> str:
        s = EMAIL.sub("[EMAIL]", s)
        s = URL.sub("[URL]", s)
        s = PHONE.sub("[PHONE]", s)
        return WORD.sub(self._word, s)

    def leak_scan(self, cues: list[Cue]) -> list[str]:
        names = set(self.token_alias) | self.extra | set(self.slots)
        hits = []
        for c in cues:
            blob = f"{c.speaker} {c.text}".lower()
            n = sum(1 for t in names if re.search(rf"\b{re.escape(t)}\b", blob))
            if n:
                hits.append(f"{c.start:.0f}s: {n} roster name(s)")
        return hits


def mask(cues: list[Cue], teacher: str, kids: list[str], media: list[str] = ()) -> Masked:
    mk = Masker(teacher, kids, media)
    mk.learn_self_named([c.text for c in cues])
    mk.extra |= person_tokens([c.text for c in cues]) - set(mk.token_alias)
    mk.extra |= {w for w in capitalised_names([c.text for c in cues])   # a roster variant keeps its own pseudonym
                 if w not in mk.token_alias and not any(fuzz.ratio(w, r) >= FUZZY for r in mk.token_alias)}
    for c in cues:             # first pass learns every name slot, so a later lower-case mention is masked too
        mk.text(c.text)
    mk.counts = dict.fromkeys(mk.counts, 0)
    out = [c.with_(speaker=mk.alias.get(c.speaker, UNKNOWN), text=mk.text(c.text)) for c in cues]
    # Last pass: anything in the masked text that still looks like a name (the same test the outbound check for
    # cloud models uses) is masked too, so reports and anything sent out pass one standard.
    # Lines are checked exactly as prompts show them ("[MM:SS] Speaker: text"); repeat until nothing changes.
    for _ in range(3):
        residual = residual_names([line(c) for c in out]) - set(mk.token_alias) - mk.extra
        if not residual:
            break
        mk.extra |= residual
        mk.counts = dict.fromkeys(mk.counts, 0)
        out = [c.with_(speaker=mk.alias.get(c.speaker, UNKNOWN), text=mk.text(c.text)) for c in cues]
    leaks = mk.leak_scan(out)
    return Masked(out, "Teacher_01", [mk.alias[k] for k in kids], leaks,
                  {**mk.counts, "speakers": len(mk.alias), "other_name_slots": len(set(mk.slots.values()))})
