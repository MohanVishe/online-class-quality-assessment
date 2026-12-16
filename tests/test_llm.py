"""LLM plumbing without any network: the outbound privacy gate and error handling."""
import httpx
import pytest

from cqa2 import llm


def _no_network(*a, **k):
    raise AssertionError("nothing may be sent")


def test_outbound_gate_refuses_a_possible_name(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(httpx, "post", _no_network)
    with pytest.raises(llm.OutboundRefused):
        llm._groq([{"role": "user", "content": "x"}], {}, "m", "[01:00] Teacher_01: Very good, Zorvathi.")


def test_pseudonyms_and_chess_words_pass_the_gate():
    assert llm.outbound_problems("[01:00] Teacher_01: Student_02, play Knight to f3. Name_04 joined.") == []


def test_network_error_becomes_not_assessed(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test")

    def down(*a, **k):
        raise httpx.ConnectTimeout("down")

    monkeypatch.setattr(httpx, "post", down)
    with pytest.raises(llm.LLMUnavailable):
        llm._groq([{"role": "user", "content": "x"}], {}, "m", "[01:00] Teacher_01: Good move.")
