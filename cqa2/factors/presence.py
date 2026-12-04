"""Factor 7: on-camera presence. Three framework lines, each its own factor, all from video frames (local OpenCV):
background (the academy's 8x8 branded backdrop), camera on and face visible, and lighting.

Only frames taken while the teacher is speaking count: Zoom speaker view then shows the teacher, either full
frame or, during a screen share, as a thumbnail at the top right. The framework treats these as basic delivery
expectations, not measures of teaching skill, so they carry low weights; a transcript alone leaves them out.

Reviewer notes they follow: "fixed 8x8 background", "no background", "face not visible", "camera sometimes off
while teaching", "sit where there is light".
"""
from __future__ import annotations

from .. import av as avmod
from .base import ClassContext, Evidence, Factor, FactorResult, mmss, register


def _teacher_frames(ctx: ClassContext) -> list[dict]:
    spans = avmod.teacher_spans(ctx)
    return [f for f in ctx.av.frames if avmod.speaking(f["t"], spans)]


def _runs(times: list[float], gap: float = 45.0) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for t in times:
        if out and t - out[-1][1] <= gap:
            out[-1][1] = t
        else:
            out.append([t, t])
    return [(a, b) for a, b in out]


class _Video(Factor):
    needs = "video"
    defaults = {"min_frames": 8}

    def frames(self, ctx: ClassContext):
        if ctx.av is None or not ctx.av.frames:
            return None, self.insufficient("No recording was given, so the video cannot be checked.")
        tf = _teacher_frames(ctx)
        if len(tf) < self.params["min_frames"]:
            return None, self.insufficient(f"Only {len(tf)} video frames fall while the teacher speaks.")
        return tf, None


@register("background")
class Background(_Video):
    title = "Appropriate 8x8 background"
    about = "checks video frames for the branded background behind the teacher"
    defaults = {**_Video.defaults, "full_share": 0.8, "min_votes": 10}

    def run(self, ctx: ClassContext) -> FactorResult:
        tf, bad = self.frames(ctx)
        if bad:
            return bad
        # full camera frames while the teacher speaks (with or without a detected face: the backdrop is judged around
        # the person) and speaker thumbnails during screen share (found by the face in them)
        votes = [(f["t"], f["branded"]) for f in tf if f["kind"] == "camera"]
        votes += [(f["t"], f["thumb_branded"]) for f in tf if f["kind"] == "share" and f.get("thumb_face")]
        if len(votes) < self.params["min_votes"]:
            return self.insufficient(f"The teacher is visible in only {len(votes)} sampled frames.")
        share = sum(v for _, v in votes) / len(votes)
        score = 4 * min(1.0, share / self.params["full_share"])
        missing = [t for t, v in votes if not v]
        ev = [Evidence(votes[0][0], "strength" if share >= 0.5 else "concern",
                       f"The academy's background is behind the teacher in {share:.0%} of {len(votes)} frames "
                       "where the teacher is visible.")]
        if missing and share < 0.9:
            ev.append(Evidence(missing[0], "note", "Frames without it: " +
                               ", ".join(f"{mmss(a)}–{mmss(b)}" if b > a else mmss(a) for a, b in _runs(missing)[:4])))
        return FactorResult(self.key, self.title, "assessed", round(score, 2), "medium",
                            f"Background kept in {share:.0%} of the teacher's frames.", ev,
                            {"background_share": round(share, 2), "frames": len(votes)})


@register("camera_face")
class CameraFace(_Video):
    title = "Teacher camera on, face visible"
    about = "checks video frames for camera-off cards and a visible face"
    defaults = {**_Video.defaults, "off_tolerance": 0.25, "face_full": 0.8}

    def run(self, ctx: ClassContext) -> FactorResult:
        tf, bad = self.frames(ctx)
        if bad:
            return bad
        p = self.params
        off = [f["t"] for f in tf if f["kind"] == "off"]
        seen = [f for f in tf if f["kind"] in ("camera", "share")]
        face = [f for f in seen if f["face"] or f.get("thumb_face")]
        off_share = len(off) / len(tf)
        face_share = len(face) / len(seen) if seen else 0.0
        score = 4 * (0.5 * max(0.0, 1 - off_share / p["off_tolerance"]) + 0.5 * min(1.0, face_share / p["face_full"]))
        ev = []
        if off:
            ev.append(Evidence(off[0], "concern" if off_share > 0.05 else "note",
                               f"Camera off while teaching in {off_share:.0%} of frames: " +
                               ", ".join(f"{mmss(a)}–{mmss(b)}" if b > a else mmss(a) for a, b in _runs(off)[:4])))
        else:
            ev.append(Evidence(tf[0]["t"], "strength", "Camera on whenever the teacher speaks."))
        ev.append(Evidence(tf[0]["t"], "strength" if face_share >= 0.6 else "concern",
                           f"Face detected in {face_share:.0%} of the frames where the teacher's video shows."))
        return FactorResult(self.key, self.title, "assessed", round(score, 2), "medium",
                            f"Camera off {off_share:.0%} of teaching frames; face visible in {face_share:.0%}.",
                            sorted(ev, key=lambda e: e.time),
                            {"camera_off_share": round(off_share, 2), "face_visible_share": round(face_share, 2),
                             "frames": len(tf)})


@register("lighting")
class Lighting(_Video):
    title = "Proper lighting"
    about = "measures how bright the teacher's face is in the video frames"
    defaults = {**_Video.defaults, "steps": [40, 55, 70, 85]}   # median face brightness (0-255) for 1..4

    def run(self, ctx: ClassContext) -> FactorResult:
        tf, bad = self.frames(ctx)
        if bad:
            return bad
        lit = sorted((f["face_brightness"], f["t"]) for f in tf if f.get("face_brightness") is not None)
        lit += [(f["thumb_brightness"], f["t"]) for f in tf if f.get("thumb_brightness") is not None]
        lit.sort()
        if len(lit) < 5:
            return self.insufficient("The teacher's face is measured in fewer than 5 frames.")
        med, t = lit[len(lit) // 2]
        score = float(sum(med >= s for s in self.params["steps"]))
        kind = "strength" if score >= 3 else "concern"
        tip = "" if score >= 3 else " Sitting facing a light source would help."
        return FactorResult(self.key, self.title, "assessed", score, "medium",
                            f"Median face brightness {med:.0f}/255.",
                            [Evidence(t, kind, f"The teacher's face has a median brightness of {med:.0f}/255 over "
                                               f"{len(lit)} frames.{tip}")],
                            {"face_brightness_median": round(med, 1), "frames": len(lit)})
