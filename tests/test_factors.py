"""Factor tests on synthetic transcripts only."""

from test_core import KIDS, TEACHER, vtt

from cqa2 import pipeline
from cqa2.factors.conclusion import Conclusion
from cqa2.factors.homework import Homework
from cqa2.factors.new_joiners import NewJoiners


def ctx_for(rows, media_s=None):
    return pipeline.build_context(vtt(sorted(rows)), media_s)[0]


BODY = [(60 + i * 60, TEACHER, "Look at this position, white to play.") for i in range(25)] + [
    (65 + i * 60, KIDS[i % 3], "Knight to f3.") for i in range(25)
]


def test_homework_concrete_at_end():
    rows = BODY + [
        (1600, TEACHER, "For homework, solve five puzzles on Lichess before next class."),
        (1605, KIDS[0], "Okay ma'am."),
    ]
    r = Homework().run(ctx_for(rows))
    assert r.score == 4.0 and r.evidence[0].kind == "strength"


def test_homework_missing_scores_zero():
    r = Homework().run(ctx_for(BODY + [(1600, TEACHER, "Bye everyone.")]))
    assert r.status == "assessed" and r.score == 0.0


def test_checking_last_homework_is_not_setting_it():
    rows = BODY + [(30, TEACHER, "Did you do your homework from last class?"), (1600, TEACHER, "Bye.")]
    r = Homework().run(ctx_for(rows))
    assert r.score == 0.0 and r.metrics["homework_checked_from_last_class"] == 1


def test_past_tense_homework_is_not_setting_it():
    rows = BODY + [
        (900, TEACHER, "I have given homework, even if you did not do it."),
        (1600, TEACHER, "Last time's homework was easy. Bye."),
    ]
    assert Homework().run(ctx_for(rows)).score == 0.0
    rows = BODY + [(1600, TEACHER, "Today I am giving you homework: three puzzles.")]
    assert Homework().run(ctx_for(rows)).score > 0


def test_homework_not_assessed_when_transcript_misses_the_end():
    r = Homework().run(ctx_for(BODY, media_s=3600))
    assert r.status == "insufficient_evidence"


def test_conclusion_full():
    rows = BODY + [
        (1580, TEACHER, "So today we learned the knight fork. Any doubts?"),
        (1600, TEACHER, "In the next class we will see pins. Bye everyone, see you!"),
    ]
    r = Conclusion().run(ctx_for(rows))
    assert r.score == 4.0


def test_conclusion_abrupt_end():
    r = Conclusion().run(ctx_for(BODY))
    assert r.score == 0.0 and any(e.kind == "concern" for e in r.evidence)


def test_new_joiners_only_assessed_when_one_is_mentioned():
    assert NewJoiners().run(ctx_for(BODY)).status == "insufficient_evidence"
    rows = BODY + [
        (20, TEACHER, "We have a new student today. Can you introduce yourself?"),
        (25, KIDS[2], "My name is Zorvanth, I am in grade 4."),
    ]
    r = NewJoiners().run(ctx_for(rows))
    assert r.score == 4.0
    rows = BODY + [(20, TEACHER, "We have a new student today. Let's start the lesson.")]
    assert NewJoiners().run(ctx_for(rows)).score == 0.0


def test_new_joiner_check_in_and_late_arrival():
    rows = BODY + [(20, TEACHER, "Are you new to the class? How old are you?"), (25, KIDS[2], "Ten.")]
    assert NewJoiners().run(ctx_for(rows)).score == 1.5
    rows = BODY + [(20, TEACHER, "Okay, Student_02 has joined. Let's start.")]
    assert NewJoiners().run(ctx_for(rows)).status == "insufficient_evidence"


def test_understanding_counts_real_checks_not_logistics():
    from cqa2.factors.understanding import Understanding

    rows = BODY + [
        (60 * m, TEACHER, "Everyone, type your answer in the chat. Why did you play Nf3? Are you sure?")
        for m in range(1, 25, 3)
    ]
    assert Understanding().run(ctx_for(rows)).score == 4.0
    rows = BODY + [(60 * m, TEACHER, "I have put it in the chat box. I'll explain it. Understood?") for m in range(1, 25, 3)]
    r = Understanding().run(ctx_for(rows))
    assert r.score == 0.0 and r.metrics["general_checks"] >= 8


def test_participation_lecture_scores_low():
    from cqa2.factors.participation import Participation

    rows = [
        (60 + i * 30, TEACHER, "Now look at this position and see how the pieces work together here.") for i in range(50)
    ] + [(70, KIDS[0], "Yes."), (1550, KIDS[1], "Okay.")]
    r = Participation().run(ctx_for(rows))
    assert r.status == "assessed" and r.score <= 0.5


def test_participation_lively_class_scores_high():
    from cqa2.factors.participation import Participation

    r = Participation().run(
        ctx_for(
            [
                (60 + i * 60, TEACHER, "Look at this position. What is the best move here for white, can you find it?")
                for i in range(25)
            ]
            + [(65 + i * 60, KIDS[i % 3], "Knight takes e5.") for i in range(25)]
        )
    )
    assert r.score >= 3.0
