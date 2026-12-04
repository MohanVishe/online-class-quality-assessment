"""Gradio front end: upload a class recording and/or its Zoom transcript (.vtt) and read the assessment.

Everything runs on this machine. Names are masked before analysis, and uploads are deleted after each run.
"""
from __future__ import annotations

import json
import os
import queue
import tempfile
import threading
import time
from html import escape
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


SAMPLES = Path(os.environ.get("OCQA_SAMPLES_DIR", "/samples"))   # saved assessments (JSON), mounted at run time
EXPECTED = {"excellent": "Excellent", "good": "Good", "average": "Average", "weak": "Poor (Weak)",
            "quality-issue": "Poor (Quality issue)", "demo": "not labelled"}


def past_assessments() -> dict[str, dict]:
    if not SAMPLES.is_dir():
        return {}
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(SAMPLES.glob("*.json"))}


def past_table(past: dict) -> list[list]:
    rows = []
    for name, res in past.items():
        o = res["overall"]
        rows.append([name, EXPECTED.get(name.rsplit("_", 1)[0], "-"), o["label"], o["score"],
                     scoring.standards_note(o) or "-"])
    return rows


def factor_table() -> list[list]:
    cfg = scoring.load_config()
    return [[k, "on" if v.get("enabled", True) else "off", v.get("weight", 1)] for k, v in cfg["factors"].items()]


STATUS_CSS = """<style>
.ocqa-status{font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;border:1px solid rgba(127,127,127,.25);
 border-radius:12px;padding:16px 20px;margin-bottom:12px}
.ocqa-status .hd{display:flex;justify-content:space-between;font-weight:500;margin-bottom:8px}
.ocqa-status .clock{font-family:ui-monospace,Menlo,Consolas,monospace;opacity:.7}
.ocqa-status ol{list-style:none;margin:0;padding:0}
.ocqa-status li{display:grid;grid-template-columns:56px 1fr;gap:8px;padding:2px 0;opacity:.6}
.ocqa-status li.now{opacity:1;font-weight:500}
.ocqa-status li .t{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px;padding-top:2px}
.ocqa-status .bar{height:4px;border-radius:2px;background:rgba(127,127,127,.2);margin:8px 0 12px;overflow:hidden}
.ocqa-status .bar b{display:block;height:100%;background:#2f6b4f;transition:width .3s ease}
</style>"""


def status_html(steps: list[tuple[float, str]], elapsed: float, state: str, share: float | None = None) -> str:
    """The live panel: what is running now, and every step so far with the time it started."""
    head = {"running": "Assessing the class", "done": "Done", "error": "Stopped"}[state]
    rows = "".join(
        f'<li class="{"now" if state == "running" and i == len(steps) - 1 else ""}"><span class="t">'
        f'{int(t) // 60:02d}:{int(t) % 60:02d}</span><span>{escape(m)}</span></li>' for i, (t, m) in enumerate(steps))
    bar = f'<div class="bar"><b style="width:{100 * share:.0f}%"></b></div>' if share is not None else ""
    return (f'{STATUS_CSS}<div class="ocqa-status"><div class="hd"><span>{head}</span><span class="clock">'
            f"{int(elapsed) // 60:02d}:{int(elapsed) % 60:02d}</span></div>{bar}<ol>{rows}</ol></div>")


def _share(steps: list[tuple[float, str]]) -> float | None:
    """Progress through the factors, read from the "Factor i of n" steps; None before they start."""
    for _, m in reversed(steps):
        if m.startswith("Factor ") and " of " in m:
            i, n = m[7:].split(":")[0].split(" of ")
            return int(i) / int(n)
    return None


def _work(vtt_file, video_file, log) -> dict:
    log("Waiting for the previous class to finish" if RUN_LOCK.locked() else "Starting")
    with RUN_LOCK:
        return _assess(vtt_file, video_file, log)


def _assess(vtt_file, video_file, log) -> dict:
    if vtt_file:
        text = Path(vtt_file).read_text(encoding="utf-8", errors="ignore")
        secs = media.duration_s(video_file) if video_file else None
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
    t0 = time.monotonic()
    steps: list[tuple[float, str]] = []
    yield status_html([(0, "Upload received; processing starts")], 0, "running"), gr.update(), gr.update(), None, None
    while True:
        try:
            msg = q.get(timeout=1)
        except queue.Empty:            # nothing new: tick the clock so the page shows it is still working
            yield status_html(steps, time.monotonic() - t0, "running", _share(steps)), *(gr.update(),) * 4
            continue
        if msg is None:
            break
        steps.append((time.monotonic() - t0, msg))
        yield status_html(steps, time.monotonic() - t0, "running", _share(steps)), *(gr.update(),) * 4
    if "err" in box:
        steps.append((time.monotonic() - t0, box["err"]))
        yield status_html(steps, time.monotonic() - t0, "error"), *(gr.update(),) * 4
        raise gr.Error(box["err"])
    res = box["res"]
    out = Path(tempfile.mkdtemp()) / "assessment.json"
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    md_file = out.with_suffix(".md")
    md = report.render(res)
    md_file.write_text(md, encoding="utf-8")
    html_file = out.with_suffix(".html")
    html_file.write_text(report_html.page(res), encoding="utf-8")
    steps.append((time.monotonic() - t0, f"Report ready: {res['overall']['label']}"))
    yield (status_html(steps, time.monotonic() - t0, "done", 1.0), report_html.render_html(res), md, res,
           [str(html_file), str(md_file), str(out)])


with gr.Blocks(title="Online class quality assessment", delete_cache=(1800, 3600)) as demo:
    gr.Markdown(INTRO)
    with gr.Tab("Assess a class"), gr.Row():
        with gr.Column(scale=1):
            vid = gr.File(label="Recording (.mp4)", file_types=[".mp4", ".mkv", ".webm", ".mov", ".m4a", ".wav"],
                          type="filepath")
            vtt = gr.File(label="Zoom transcript (.vtt, optional)", file_types=[".vtt"], type="filepath")
            btn = gr.Button("Assess the class", variant="primary")
            gr.Dataframe(factor_table(), headers=["factor", "status", "weight"], label="Factors (factors.yaml)",
                         interactive=False)
        with gr.Column(scale=2):
            status = gr.HTML()
            with gr.Tab("Report"):
                rep = gr.HTML()
            with gr.Tab("Plain text"):
                out = gr.Markdown()
            with gr.Tab("Measurements"):
                meas = gr.JSON()
            dl = gr.File(label="Download report", file_count="multiple")
    btn.click(run, [vtt, vid], [status, rep, out, meas, dl])

    PAST = past_assessments()
    if PAST:
        with gr.Tab(f"Past assessments ({len(PAST)})"):
            gr.Markdown("The sample classes, already assessed with the current settings. The expected rating is the "
                        "reviewers' label from the dataset. Pick a class to read its full report.")
            gr.Dataframe(past_table(PAST), headers=["class", "expected", "predicted", "score", "basic standards"],
                         interactive=False, wrap=True)
            pick = gr.Dropdown(list(PAST), label="Class", value=None)
            with gr.Tab("Report"):
                past_rep = gr.HTML()
            with gr.Tab("Plain text"):
                past_md = gr.Markdown()
            with gr.Tab("Measurements"):
                past_meas = gr.JSON()
            past_dl = gr.File(label="Download report", file_count="multiple")
            comparison = Path(__file__).parent / "docs" / "COMPARISON.md"
            if comparison.exists():
                with gr.Accordion("Comparison report: predicted vs expected, factor by factor, for every class",
                                  open=False):
                    gr.Markdown(comparison.read_text(encoding="utf-8"))

            def show_past(k):
                if not k:
                    return "", "", None, None
                res = PAST[k]
                d = Path(tempfile.mkdtemp())
                files = {d / f"{k}.html": report_html.page(res), d / f"{k}.md": report.render(res),
                         d / f"{k}.json": json.dumps(res, indent=1)}
                for p, text in files.items():
                    p.write_text(text, encoding="utf-8")
                return report_html.render_html(res), report.render(res), res, [str(p) for p in files]

            pick.change(show_past, pick, [past_rep, past_md, past_meas, past_dl])

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1, max_size=8).launch(
        server_name="0.0.0.0", server_port=7860, max_file_size="2gb",
        theme=gr.themes.Default(primary_hue="green", neutral_hue="stone"))
