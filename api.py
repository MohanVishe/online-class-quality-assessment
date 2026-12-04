"""HTTP API and web UI in one server.

    GET  /health          liveness, which LLM backend is configured, enabled factors
    POST /assess          multipart: `transcript` (.vtt) and/or `recording` (.mp4 ...); returns the assessment JSON
                          (?format=md or ?format=html for the report)
    /                     the Gradio UI (app.py)

Auth: when OCQA_API_TOKEN is set, /assess needs `Authorization: Bearer <token>`; when OCQA_UI_USER and
OCQA_UI_PASSWORD are set, the web UI asks for them. One class is processed at a time
(the GPU and the local LLM are shared); uploads are deleted as soon as the run ends.

    uvicorn api:app --host 0.0.0.0 --port 7860
"""
from __future__ import annotations

import hmac
import os
import shutil
import tempfile
from pathlib import Path

import gradio as gr
from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse

from app import RUN_LOCK, demo
from cqa2 import llm, media, pipeline, report, report_html, scoring

MAX_BYTES = int(os.environ.get("OCQA_MAX_UPLOAD_MB", "2048")) * 1024 * 1024
VIDEO = {".mp4", ".mkv", ".webm", ".mov", ".m4a", ".wav"}

app = FastAPI(title="Online class quality assessment", version="0.1.0",
              description="Rates a recorded online class Poor / Average / Good / Excellent with timestamped, "
                          "name-masked evidence. Local-first.")


def auth(authorization: str | None = Header(default=None)) -> None:
    token = os.environ.get("OCQA_API_TOKEN")
    if not token:
        return
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(given.encode(), token.encode()):
        raise HTTPException(401, "Missing or wrong bearer token.")


@app.get("/health")
def health() -> dict:
    cfg = scoring.load_config()
    return {"status": "ok", "llm": llm.backend() if llm.available() else "off",
            "llm_model": llm.model_name() if llm.available() else None,
            "factors": [k for k, v in cfg["factors"].items() if v.get("enabled", True)]}


def _save(up: UploadFile, folder: Path, allowed: set[str]) -> Path:
    ext = Path(up.filename or "").suffix.lower()
    if ext not in allowed:
        raise HTTPException(415, f"Unsupported file type {ext or '(none)'}; expected one of {sorted(allowed)}.")
    dst = folder / f"upload{ext}"
    with dst.open("wb") as f:
        n = 0
        while chunk := up.file.read(1 << 20):
            n += len(chunk)
            if n > MAX_BYTES:
                raise HTTPException(413, "File too large.")
            f.write(chunk)
    return dst


def _run(vtt: Path | None, rec: Path | None) -> dict:
    with RUN_LOCK:
        if vtt:
            secs = media.duration_s(str(rec)) if rec else None
            return pipeline.assess(vtt.read_text(encoding="utf-8", errors="ignore"), secs,
                                   recording=str(rec) if rec else None)
        return pipeline.assess_recording(str(rec))


@app.post("/assess", dependencies=[Depends(auth)])
def assess(transcript: UploadFile | None = File(default=None), recording: UploadFile | None = File(default=None),
                 format: str = Query("json", pattern="^(json|md|html)$")):
    if not transcript and not recording:
        raise HTTPException(422, "Send a `transcript` (.vtt), a `recording`, or both.")
    tmp = Path(tempfile.mkdtemp(prefix="ocqa-"))
    try:
        vtt = _save(transcript, tmp, {".vtt"}) if transcript else None
        rec = _save(recording, tmp, VIDEO) if recording else None
        try:
            res = _run(vtt, rec)   # a plain def: FastAPI runs it in a worker thread
        except pipeline.PrivacyError as e:
            raise HTTPException(422, f"Stopped by the privacy check: {e}") from e
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if format == "html":
        return HTMLResponse(report_html.page(res))
    return PlainTextResponse(report.render(res), media_type="text/markdown") if format == "md" else res


_ui_auth = ((os.environ["OCQA_UI_USER"], os.environ["OCQA_UI_PASSWORD"])
            if os.environ.get("OCQA_UI_USER") and os.environ.get("OCQA_UI_PASSWORD") else None)
app = gr.mount_gradio_app(app, demo.queue(default_concurrency_limit=1, max_size=8), path="/",
                          max_file_size="2gb", auth=_ui_auth)   # sign-in for the UI when the link is public
