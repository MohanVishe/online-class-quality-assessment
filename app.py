"""Gradio front end: upload a class transcript (Zoom .vtt), optionally the recording, and read the assessment.

Everything runs on this machine. Names are masked before analysis, and uploads are deleted after each run.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import gradio as gr

from cqa2 import media, pipeline, report, scoring

INTRO = """# Online class quality assessment
Upload the class transcript (Zoom `.vtt`). Add the recording too if you have it: for now it is used only to check
how much of the class the transcript covers. The class is rated **Poor, Average, Good or Excellent** from the
factors switched on in `factors.yaml`, each backed by timestamped, name-masked quotes.

Runs locally. Children and the teacher appear as `Student_NN` / `Teacher_01`; other names as `Name_NN`."""


def factor_table() -> list[list]:
    cfg = scoring.load_config()
    return [[k, "on" if v.get("enabled", True) else "off", v.get("weight", 1)] for k, v in cfg["factors"].items()]


def run(vtt_file, video_file):
    files = [f for f in (vtt_file, video_file) if f]
    try:
        if not vtt_file:
            raise gr.Error("Upload a .vtt transcript. Recordings without a transcript come in a later version.")
        text = Path(vtt_file).read_text(encoding="utf-8", errors="ignore")
        secs = media.duration_s(video_file) if video_file else None
        res = pipeline.assess(text, secs)
    except (ValueError, pipeline.PrivacyError) as e:
        raise gr.Error(str(e)) from e
    finally:
        for f in files:                       # keep nothing from the upload
            Path(f).unlink(missing_ok=True)
    out = Path(tempfile.mkdtemp()) / "assessment.json"
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    md = report.render(res)
    md_file = out.with_suffix(".md")
    md_file.write_text(md, encoding="utf-8")
    return md, res["factors"], [str(md_file), str(out)]


with gr.Blocks(title="Online class quality assessment", delete_cache=(1800, 3600)) as demo:
    gr.Markdown(INTRO)
    with gr.Row():
        with gr.Column(scale=1):
            vtt = gr.File(label="Transcript (.vtt)", file_types=[".vtt"], type="filepath")
            vid = gr.File(label="Recording (optional: .mp4)", file_types=[".mp4", ".mkv", ".webm", ".mov"],
                          type="filepath")
            btn = gr.Button("Assess the class", variant="primary")
            gr.Dataframe(factor_table(), headers=["factor", "status", "weight"], label="Factors (factors.yaml)",
                         interactive=False)
        with gr.Column(scale=2):
            with gr.Tab("Assessment"):
                out = gr.Markdown()
            with gr.Tab("Measurements"):
                meas = gr.JSON()
            dl = gr.File(label="Download report", file_count="multiple")
    btn.click(run, [vtt, vid], [out, meas, dl])

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1, max_size=8).launch(
        server_name="0.0.0.0", server_port=7860, max_file_size="2gb",
        theme=gr.themes.Default(primary_hue="green", neutral_hue="stone"))
