from cqa2.ingest import Cue
from cqa2.pipeline import ENGLISH_MIN, english_share


def test_english_share_separates_english_from_other_languages():
    en = [Cue(0, 2, "T", "Good evening everyone, how are you today? Let us look at the puzzle.")]
    other = [Cue(0, 2, "T", "ningal ellavarum sughamano, enthanu vishesham, nammal ippol thudangam")]
    assert english_share(en) >= ENGLISH_MIN
    assert english_share(other) < ENGLISH_MIN
    assert english_share([]) is None
