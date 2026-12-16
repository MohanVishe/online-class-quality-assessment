from cqa2 import llm


def _fake_ollama(*_a, **_k):
    return {"rating": 3, "reason": "ok", "quotes": []}


def test_no_trace_without_langfuse_settings(monkeypatch):
    sent = []
    monkeypatch.setattr(llm, "_ollama", _fake_ollama)
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: sent.append(k))
    monkeypatch.setenv("OCQA_LLM", "ollama")
    monkeypatch.delenv("LANGFUSE_HOST", raising=False)
    monkeypatch.delenv("OCQA_LLM_CACHE", raising=False)
    llm.ask("sys", "[00:10] Teacher_01: hello", {"required": ["rating"]})
    assert sent == []


def test_trace_sends_one_generation_with_the_masked_prompt(monkeypatch):
    sent = []
    monkeypatch.setattr(llm, "_ollama", _fake_ollama)
    monkeypatch.setattr(llm.httpx, "post", lambda url, **k: sent.append((url, k)))
    monkeypatch.setenv("OCQA_LLM", "ollama")
    monkeypatch.delenv("OCQA_LLM_CACHE", raising=False)
    monkeypatch.setattr(llm, "_TRACE_DOWN", False)
    monkeypatch.setenv("LANGFUSE_HOST", "http://langfuse:3000")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    llm.TRACE.set("0" * 31 + "1")
    llm.ask("sys", "[00:10] Teacher_01: hello", {"required": ["rating"]})
    (url, k), = sent
    assert url == "http://langfuse:3000/api/public/otel/v1/traces" and k["auth"] == ("pk-test", "sk-test")
    span = k["json"]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    attrs = {a["key"]: a["value"]["stringValue"] for a in span["attributes"]}
    assert span["traceId"] == "0" * 31 + "1" and attrs["langfuse.observation.type"] == "generation"
    assert "Teacher_01: hello" in attrs["langfuse.observation.input"]
    assert '"rating": 3' in attrs["langfuse.observation.output"]


def test_stopped_langfuse_is_tried_once(monkeypatch):
    calls = []

    def down(*a, **k):
        calls.append(1)
        raise llm.httpx.ConnectError("refused")

    monkeypatch.setattr(llm, "_ollama", _fake_ollama)
    monkeypatch.setattr(llm.httpx, "post", down)
    monkeypatch.setattr(llm, "_TRACE_DOWN", False)
    monkeypatch.setenv("OCQA_LLM", "ollama")
    monkeypatch.delenv("OCQA_LLM_CACHE", raising=False)
    monkeypatch.setenv("LANGFUSE_HOST", "http://localhost:3000")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    for _ in range(3):
        llm.ask("sys", "[00:10] Teacher_01: hello", {"required": ["rating"]})
    assert calls == [1]


def test_hosted_langfuse_gets_the_outbound_check(monkeypatch):
    sent = []
    monkeypatch.setattr(llm, "_ollama", _fake_ollama)
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: sent.append(k))
    monkeypatch.setattr(llm, "_TRACE_DOWN", False)
    monkeypatch.setattr(llm, "outbound_check", lambda text: (_ for _ in ()).throw(llm.OutboundRefused("name")))
    monkeypatch.setenv("OCQA_LLM", "ollama")
    monkeypatch.delenv("OCQA_LLM_CACHE", raising=False)
    monkeypatch.setenv("LANGFUSE_HOST", "https://cloud.langfuse.com")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-test")
    llm.ask("sys", "[00:10] Teacher_01: hello", {"required": ["rating"]})
    assert sent == []
