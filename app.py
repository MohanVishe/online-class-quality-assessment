"""Gradio front end: upload a class recording and/or its Zoom transcript (.vtt) and read the assessment.

Everything runs on this machine. Names are masked before analysis, and uploads are deleted after each run.
"""
from __future__ import annotations

import json
import queue
import tempfile
import threading
from pathlib import Path

import gradio as gr

from cqa2 import media, pipeline, report, report_html, scoring

RUN_LOCK = threading.Lock()   # one class at a time: the GPU and the local LLM are shared (api.py uses it too)

INTRO = """# Online class quality assessment
Upload the class **recording** (`.mp4`), its **Zoom transcript** (`.vtt`), or both. With a transcript, its
speaker names are used and the recording only sets the class length. With a recording alone, speech is transcribed
on this machine and voices are told apart by their sound (about 1–2 minutes for an hour of class on a GPU).

The class is rated **Poor, Average, Good or Excellent** from the factors switched on in `factors.yaml`, each backed
by timestamped quotes. Names are masked before analysis: `Teacher_01`, `Student_NN`, other names `Name_NN`."""


def factor_table() -> list[list]:
    cfg = scoring.load_config()
    return [[k, "on" if v.get("enabled", True) else "off", v.get("weight", 1)] for k, v in cfg["factors"].items()]


def _work(vtt_file, video_file, log) -> dict:
    with RUN_LOCK:
        return _assess(vtt_file, video_file, log)


def _assess(vtt_file, video_file, log) -> dict:
    if vtt_file:
        text = Path(vtt_file).read_text(encoding="utf-8", errors="ignore")
        secs = media.duration_s(video_file) if video_file else None
        log("Reading the Zoom transcript")
        return pipeline.assess(text, secs, recording=video_file or None, log=log)
    return pipeline.assess_recording(video_file, log=log)


def run(vtt_file, video_file):
    if not vtt_file and not video_file:
        raise gr.Error("Upload a recording (.mp4) or a Zoom transcript (.vtt).")
    q: queue.Queue = queue.Queue()
    box: dict = {}

    def worker():
        try:
            box["res"] = _work(vtt_file, video_file, q.put)
        except (ValueError, pipeline.PrivacyError) as e:
            box["err"] = str(e)
        except Exception as e:  # noqa: BLE001 - shown to the user instead of a stack trace
            box["err"] = f"Processing failed: {type(e).__name__}"
        finally:
            for f in (vtt_file, video_file):          # keep nothing from the upload
                if f:
                    Path(f).unlink(missing_ok=True)
            q.put(None)

    threading.Thread(target=worker, daemon=True).start()
    lines: list[str] = []
    while (msg := q.get()) is not None:
        lines.append(f"- {msg}")
        yield gr.update(), "\n".join(lines), None, None
    if "err" in box:
        raise gr.Error(box["err"])
    res = box["res"]
    out = Path(tempfile.mkdtemp()) / "assessment.json"
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    md_file = out.with_suffix(".md")
    md = report.render(res)
    md_file.write_text(md, encoding="utf-8")
    html_file = out.with_suffix(".html")
    html_file.write_text(report_html.page(res), encoding="utf-8")
    yield report_html.render_html(res), md, res, [str(html_file), str(md_file), str(out)]


with gr.Blocks(title="Online class quality assessment", delete_cache=(1800, 3600)) as demo:
    gr.Markdown(INTRO)
    with gr.Row():
        with gr.Column(scale=1):
            vid = gr.File(label="Recording (.mp4)", file_types=[".mp4", ".mkv", ".webm", ".mov", ".m4a", ".wav"],
                          type="filepath")
            vtt = gr.File(label="Zoom transcript (.vtt, optional)", file_types=[".vtt"], type="filepath")
            btn = gr.Button("Assess the class", variant="primary")
            gr.Dataframe(factor_table(), headers=["factor", "status", "weight"], label="Factors (factors.yaml)",
                         interactive=False)
        with gr.Column(scale=2):
            with gr.Tab("Report"):
                rep = gr.HTML()
            with gr.Tab("Plain text"):
                out = gr.Markdown()
            with gr.Tab("Measurements"):
                meas = gr.JSON()
            dl = gr.File(label="Download report", file_count="multiple")
    btn.click(run, [vtt, vid], [rep, out, meas, dl])

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1, max_size=8).launch(
        server_name="0.0.0.0", server_port=7860, max_file_size="2gb",
        theme=gr.themes.Default(primary_hue="green", neutral_hue="stone"))
