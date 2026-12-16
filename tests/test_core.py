"""Tests on synthetic transcripts only. No real class data is used."""
import pytest

from cqa2 import ingest, pipeline, privacy, roles, scoring
from cqa2.factors import REGISTRY
from cqa2.factors.base import FactorResult
from cqa2.factors.individual_attention import gini


def vtt(lines: list[tuple[float, str, str]]) -> str:
    out = ["WEBVTT", ""]
    for i, (t, who, text) in enumerate(lines, 1):
        a, b = t, t + 3
        f = lambda s: f"00:{int(s) // 60:02d}:{int(s) % 60:02d}.000"  # noqa: E731
        out += [str(i), f"{f(a)} --> {f(b)}", f"{who}: {text}", ""]
    return "\n".join(out)


TEACHER = "Meera Krishnan"
KIDS = ["Ishaan Kulkarni", "Diya Pillai iPad", "Kabir Desai"]


def class_vtt(minutes: int = 30) -> str:
    rows = [(0, TEACHER, "Good evening everyone, today we will learn the knight fork. Very good.")]
    t = 10
    while t < minutes * 60 - 60:
        for k in KIDS:
            first = k.split()[0]
            rows.append((t, TEACHER, f"{first}, can you tell me the best move? Your turn."))
            rows.append((t + 5, k, "Knight to f3 check."))
            t += 30
    rows.append((minutes * 60 - 30, TEACHER, "Homework: solve puzzle five. Bye everyone, see you next class."))
    return vtt(rows)


def test_parse_name_colon_and_vtag():
    cues = ingest.parse_vtt("WEBVTT\n\n1\n00:00:01.000 --> 00:00:02.500\nAnna: hello\n\n"
                            "00:00:03.000 --> 00:00:04.000\n<v Bob>hi there</v>\n")
    assert [(c.speaker, c.text) for c in cues] == [("Anna", "hello"), ("Bob", "hi there")]
    assert cues[0].end == 2.5


def test_parse_rejects_non_vtt():
    with pytest.raises(ValueError):
        ingest.parse_vtt("hello")


def test_turns_merge_same_speaker():
    cues = ingest.parse_vtt(vtt([(0, "A", "one"), (3, "A", "two"), (6, "B", "three")]))
    t = ingest.turns(cues)
    assert [x.text for x in t] == ["one two", "three"]


def test_roles_teacher_and_media_account():
    long = " ".join(["narration"] * 30)
    rows = [(i * 10, TEACHER, "Who can tell me? Very good everyone?") for i in range(20)]
    rows += [(i * 10 + 5, "Video Account", long) for i in range(20)]
    rows += [(i * 10 + 7, KIDS[0], "e4") for i in range(5)]
    r = roles.assign(ingest.parse_vtt(vtt(sorted(rows))))
    assert r.teacher == TEACHER and r.media == ["Video Account"] and r.children == [KIDS[0]]


def test_masking_pseudonyms_variants_and_chess_words():
    cues = ingest.parse_vtt(vtt([
        (0, TEACHER, "Ishaan, move the Knight. Ishan, the Queen is pinned. Diya, Nf3 or e4? Kabir's turn."),
        (5, KIDS[0], "My name is Zorvanth. Bishop takes."),
        (9, TEACHER, "zorvanth, good. Mail me at a.b@example.com or 9876543210."),
    ]))
    m = privacy.mask(cues, TEACHER, KIDS)
    text = " ".join(c.text for c in m.cues)
    assert m.leaks == []
    for name in ("Ishaan", "Ishan", "Diya", "Kabir", "Zorvanth", "zorvanth", "Meera", "example.com", "9876543210"):
        assert name not in text
    for kept in ("Knight", "Queen", "Nf3", "e4", "Bishop"):
        assert kept in text
    assert text.count("Student_01") == 2 and "Student_03's" in text
    assert m.cues[0].speaker == "Teacher_01" and m.cues[1].speaker == "Student_01"


def test_leak_scan_catches_unmasked_name():
    mk = privacy.Masker(TEACHER, KIDS)
    leaked = [ingest.Cue(0, 1, "Teacher_01", "hello Kabir")]
    assert mk.leak_scan(leaked)


def test_name_slots_link_to_the_child_who_answers():
    rows = []
    for i in range(4):
        rows += [(i * 40, TEACHER, "Zorvanth, your move?"), (i * 40 + 5, KIDS[1], "e5")]
    ctx, info = pipeline.build_context(vtt(rows) + "\n")
    assert info["masking"]["name_slots_linked_to_children"] == 1
    assert "Student_01, your move?" in ctx.cues[0].text


def test_gini():
    assert gini([5, 5, 5]) == 0
    assert gini([0, 0, 9]) > 0.6


def test_individual_attention_full_class_scores_high():
    res = pipeline.assess(class_vtt(30))
    f = res["factors"][0]
    assert f["status"] == "assessed" and f["score"] > 3.5
    assert f["metrics"]["children_named_and_answered"] == 3
    assert any(e["kind"] == "strength" for e in f["evidence"])
    assert "Ishaan" not in str(res)


def test_individual_attention_insufficient_when_too_few_children():
    rows = [(i * 60, TEACHER, "Look at this position.") for i in range(30)] + [(65, KIDS[0], "ok")]
    res = pipeline.assess(vtt(sorted(rows)))
    assert res["factors"][0]["status"] == "insufficient_evidence"
    assessed = sum(f["status"] == "assessed" for f in res["factors"])
    assert res["overall"]["assessed"] == assessed   # left out, not scored as zero


def test_common_first_name_masked_when_capitalised_mid_sentence():
    from cqa2.privacy import capitalised_names
    texts = ["So, Rohan, are you there?", "Isn't it a fork? Okay, Queen takes.", "Good, Rohan."]
    assert capitalised_names(texts) == {"rohan"}
    rows = [(i * 30, TEACHER, f"Good move {i}. Tell me the next move?") for i in range(40)]
    rows += [(5, TEACHER, "So, Rohan, are you there?"), (8, KIDS[0], "yes"), (9, KIDS[1], "ok")]
    assert "Rohan" not in str(pipeline.assess(vtt(sorted(rows))))


def test_scoring_renormalises_over_assessed_factors():
    cfg = {"labels": ["Poor", "Average", "Good", "Excellent"], "cut_points": [40, 60, 75],
           "min_factors_for_final_label": 2,
           "factors": {"a": {"weight": 10}, "b": {"weight": 30}}}
    a = FactorResult("a", "A", "assessed", 4.0, "high", "")
    b = FactorResult("b", "B", "insufficient_evidence", None, "low", "")
    out = scoring.combine([a, b], cfg)
    assert out["score"] == 100 and out["label"] == "Excellent" and out["provisional"]


def _intro(rows):
    ctx, _ = pipeline.build_context(vtt(sorted(rows)))
    return REGISTRY["introduction"]().run(ctx)


def test_introduction_warm_opening_scores_high():
    rows = [(30, TEACHER, "Hello everyone, good evening!"), (35, KIDS[0], "Good evening ma'am."),
            (40, TEACHER, "Ishaan, how are you? How was your day?"), (45, KIDS[0], "Fine."),
            (50, TEACHER, "Diya, tell me your name and which class you are in."), (55, KIDS[1], "Grade 4."),
            (60, TEACHER, "Kabir, welcome. Today we will learn the knight fork."), (66, KIDS[2], "Yes.")]
    rows += [(300 + i * 60, TEACHER, "Look at this position.") for i in range(10)]
    r = _intro(rows)
    assert r.status == "assessed" and r.score >= 3.5 and not r.metrics["straight_to_revision"]


def test_introduction_straight_into_revision_is_flagged():
    rows = [(20, TEACHER, "In the last class we did the pin, recap it now."),
            (30, KIDS[0], "Okay."), (90, TEACHER, "Next position, white to play."), (95, KIDS[1], "e4")]
    rows += [(300 + i * 60, TEACHER, "Look at this position.") for i in range(10)]
    r = _intro(rows)
    assert r.metrics["straight_to_revision"] and r.score < 1.5
    assert any(e.kind == "concern" and "revision" in e.text for e in r.evidence)


def test_introduction_not_assessed_when_start_missing():
    rows = [(700 + i * 30, TEACHER, "Hello everyone.") for i in range(5)] + [(710, KIDS[0], "Hi")]
    assert _intro(rows).status == "insufficient_evidence"


def test_ner_masks_names_outside_the_roster():
    cues = ingest.parse_vtt(vtt([(0, TEACHER, "Okay, Eddie, today we play. Paul Morphy was a great player.")]))
    text = privacy.mask(cues, TEACHER, []).cues[0].text
    assert "Eddie" not in text and "Morphy" not in text


def test_voice_groups_separate_two_synthetic_voices():
    import numpy as np

    from cqa2 import speakers

    rng = np.random.default_rng(0)
    a, b = rng.normal(size=192), rng.normal(size=192)
    E = np.stack([v + 0.3 * rng.normal(size=192) for v in [a] * 30 + [b] * 10])
    E /= np.linalg.norm(E, axis=1, keepdims=True)
    cents = speakers._groups(E, threshold=0.5, max_voices=8, min_size=3)
    assert len(cents) == 2
    assert (E[:30] @ cents[0]).mean() > 0.8 and (E[30:] @ cents[1]).mean() > 0.8


def test_recording_cues_go_through_the_same_steps():
    rows = []
    for i in range(30):
        rows.append(ingest.Cue(i * 40, i * 40 + 8, "Voice 01",
                               "Zorvanth, can you tell me the best move? Very good."))
        rows.append(ingest.Cue(i * 40 + 10, i * 40 + 12, "Voice 02", "Knight to f3."))
    ctx, info = pipeline.context_from_cues(rows, 1250)
    assert ctx.teacher == "Teacher_01" and ctx.children == ["Student_01"]
    assert info["masking"]["name_slots_linked_to_children"] == 1
    assert "Zorvanth" not in " ".join(c.text for c in ctx.cues)


def test_every_configured_factor_is_registered():
    for key in scoring.load_config()["factors"]:
        assert key in REGISTRY


def test_basic_standards_cap_and_floor():
    from cqa2 import scoring

    cfg = {"standards": {"min_score": 2.0, "factors": ["background", "introduction"]}}
    ok = [{"key": "background", "status": "assessed", "score": 3.0},
          {"key": "introduction", "status": "assessed", "score": 2.5}]
    bad = [{**ok[0], "score": 1.0}, ok[1]]
    half = [ok[1]]                                   # background not assessed (no recording)
    assert scoring.standards(ok, cfg)["gate"] == "floor"
    assert scoring.standards(bad, cfg) == {"checked": ["background", "introduction"], "failed": ["background"],
                                           "gate": "cap"}
    assert scoring.standards(half, cfg)["gate"] is None
    cuts = [50, 60, 70]
    assert scoring.label_index(40, cuts, "floor") == 1     # passes the basics: not Poor
    assert scoring.label_index(80, cuts, "cap") == 1       # fails one: Average at best
    assert scoring.label_index(40, cuts, None) == 0
