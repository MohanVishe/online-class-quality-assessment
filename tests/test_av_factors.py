"""Video, voice and delivery factors on synthetic measures (no recording needed)."""
import numpy as np
from test_factors import BODY, ctx_for

from cqa2.av import AV, PITCH_STEP
from cqa2.factors.delivery import VoiceEnergy, Warmth
from cqa2.factors.presence import Background, CameraFace, Lighting
from cqa2.factors.technical import Technical

TEACHER_TIMES = [60 + i * 60 + 1 for i in range(25)]   # inside the teacher's captions in BODY


def frame(t, kind="camera", face=True, bright=90.0, branded=True):
    return {"t": t, "kind": kind, "face": face, "face_brightness": bright if face else None, "branded": branded,
            "thumb_face": None, "thumb_branded": None, "clutter": None}


def with_av(ctx, frames, pitch=None, regions=None):
    n = int(1700 / PITCH_STEP)
    ctx.av = AV(1700.0, frames, regions or [(0.0, 1700.0)],
                pitch if pitch is not None else np.zeros(n, dtype=np.float32), np.zeros(10, dtype=np.float32))
    return ctx


def test_video_factors_not_assessed_without_recording():
    ctx = ctx_for(BODY)
    for f in (Background(), CameraFace(), Lighting(), VoiceEnergy()):
        assert f.run(ctx).status == "insufficient_evidence"


def test_good_setup_scores_full():
    ctx = with_av(ctx_for(BODY), [frame(t) for t in TEACHER_TIMES])
    assert Background().run(ctx).score == 4.0
    assert CameraFace().run(ctx).score == 4.0
    assert Lighting().run(ctx).score == 4.0


def test_camera_off_no_background_dim_light():
    fr = [frame(t, "off", face=False) for t in TEACHER_TIMES[:10]]
    fr += [frame(t, bright=45.0, branded=False) for t in TEACHER_TIMES[10:]]
    ctx = with_av(ctx_for(BODY), fr)
    assert Background().run(ctx).score == 0.0
    cf = CameraFace().run(ctx)
    assert cf.score == 2.0 and any(e.kind == "concern" for e in cf.evidence)
    assert Lighting().run(ctx).score == 1.0


def test_voice_energy_flat_vs_expressive():
    n = int(1700 / PITCH_STEP)
    rng = np.random.default_rng(0)
    flat = np.full(n, 200.0, dtype=np.float32) * (1 + 0.01 * rng.standard_normal(n)).astype(np.float32)
    lively = (200.0 * 2 ** (rng.normal(0, 6, n) / 12)).astype(np.float32)
    ve = VoiceEnergy({"min_talk_min": 0.5})   # the synthetic teacher talks for about a minute
    assert ve.run(with_av(ctx_for(BODY), [], flat)).metrics["pitch_sd_semitones"] < 1
    assert ve.run(with_av(ctx_for(BODY), [], lively)).metrics["pitch_sd_semitones"] > 4.4


def test_warmth_praise_and_harsh():
    rows = BODY + [(60 * m + 30, "Ms Teacher", "Very good! Well done.") for m in range(1, 25)]
    from test_core import TEACHER
    rows = [(t, TEACHER if s == "Ms Teacher" else s, x) for t, s, x in rows]
    assert Warmth().run(ctx_for(rows)).score >= 3.2
    rows = BODY + [(60 * m + 30, TEACHER, "Be quiet. How many times do I say it?") for m in (3, 9, 15, 21)]
    r = Warmth().run(ctx_for(rows))
    assert r.score == 0.0 and r.metrics["harsh"] == 4


def test_technical_repeated_problems():
    from test_core import KIDS, TEACHER
    rows = BODY + [(300, KIDS[0], "Ma'am I can't hear you."), (320, TEACHER, "Can't hear? One second."),
                   (900, KIDS[1], "Your voice is breaking."), (1400, KIDS[2], "The screen is not visible.")]
    r = Technical().run(ctx_for(rows))
    assert r.metrics["problem_moments"] == 3 and r.score == 2.5
    assert Technical().run(ctx_for(BODY)).score == 4.0


def test_questions_are_not_praise_and_mid_class_hearing_checks_count():
    from test_core import TEACHER
    rows = BODY + [(60 * m + 30, TEACHER, "We can take this pawn, correct? Is that right?") for m in range(1, 25)]
    assert Warmth().run(ctx_for(rows)).metrics["praise_per_10min"] == 0
    rows = BODY + [(62, TEACHER, "Good evening, can you hear me?")] + \
        [(t, TEACHER, "Guys, can you hear me? Everybody?") for t in (700, 900, 1300)]
    r = Technical().run(ctx_for(rows))
    assert r.metrics["problem_moments"] == 3
