"""API tests: synthetic transcript only, LLM off (conftest)."""
from fastapi.testclient import TestClient
from test_core import KIDS, TEACHER, vtt

import api

client = TestClient(api.app)
ROWS = [(60 + i * 60, TEACHER, "Look at this position. What is the best move here for white, can you find it?")
        for i in range(25)] + [(65 + i * 60, KIDS[i % 3], "Knight takes e5.") for i in range(25)]


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok" and r.json()["llm"] == "off"


def test_assess_json_is_masked():
    r = client.post("/assess", files={"transcript": ("c.vtt", vtt(sorted(ROWS)), "text/vtt")})
    assert r.status_code == 200
    body = r.text
    assert r.json()["overall"]["label"] and TEACHER not in body and all(k not in body for k in KIDS)


def test_assess_markdown():
    r = client.post("/assess?format=md", files={"transcript": ("c.vtt", vtt(sorted(ROWS)), "text/vtt")})
    assert r.status_code == 200 and r.text.startswith("## ")


def test_needs_a_file_and_right_type():
    assert client.post("/assess").status_code == 422
    assert client.post("/assess", files={"transcript": ("c.txt", b"x", "text/plain")}).status_code == 415


def test_token(monkeypatch):
    monkeypatch.setenv("OCQA_API_TOKEN", "t0ken")
    f = {"transcript": ("c.vtt", vtt(sorted(ROWS)), "text/vtt")}
    assert client.post("/assess", files=f).status_code == 401
    assert client.post("/assess", files=f, headers={"Authorization": "Bearer t0ken"}).status_code == 200


def test_assess_html_is_escaped_and_masked():
    r = client.post("/assess?format=html", files={"transcript": ("c.vtt", vtt(sorted(ROWS)), "text/vtt")})
    assert r.status_code == 200 and r.text.startswith("<!doctype html>") and "<script" not in r.text
    assert TEACHER not in r.text and "Factors" in r.text
