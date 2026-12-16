"""LLM access for the LLM factors and the review agent. Masked text only.

Backends (env OCQA_LLM): "ollama" (local, default), "groq", or "off".
- Ollama: OLLAMA_BASE_URL and OLLAMA_MODEL. Temperature 0, fixed seed, JSON schema output, explicit context size.
- Groq: GROQ_API_KEY and GROQ_MODEL. Used only when chosen, or as a fallback (OCQA_LLM_FALLBACK=groq) when the
  local server fails. Before anything is sent, the exact payload must pass `outbound_check`: the masker's leak scan
  only knows the names it found, so an outbound send gets its own check, and a payload that fails is not sent.

The model never scores a class. It answers narrow questions; code checks its quotes against the transcript and
turns its answer into a score. Answers are cached by prompt hash (OCQA_LLM_CACHE) so evaluations repeat exactly.
"""
from __future__ import annotations

import contextvars
import difflib
import hashlib
import json
import os
import re
import time
import uuid
from pathlib import Path

import httpx

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv is optional at runtime; env vars still work
    pass

SEED = 7
PSEUDONYM = re.compile(r"^(Teacher|Student|Media|Name)_\d{2}$")


class LLMUnavailable(RuntimeError):
    """No LLM configured or reachable; LLM factors report "not assessed"."""


class OutboundRefused(RuntimeError):
    """The payload failed the outbound privacy check and was not sent."""


def backend() -> str:
    return os.environ.get("OCQA_LLM", "ollama").strip().lower() or "ollama"


def model_name() -> str:
    b = backend()
    if b == "groq":
        return os.environ.get("GROQ_MODEL") or "openai/gpt-oss-120b"
    return os.environ.get("OLLAMA_MODEL") or "gemma4:e4b"


def available() -> bool:
    b = backend()
    if b == "off":
        return False
    if b == "groq":
        return bool(os.environ.get("GROQ_API_KEY"))
    return bool(os.environ.get("OLLAMA_BASE_URL")) or os.environ.get("OCQA_LLM_FALLBACK") == "groq"


# ---------------------------------------------------------------- outbound privacy check (Groq only)
def outbound_problems(text: str) -> list[str]:
    """Words that might be a name and are not a pseudonym (same test as the masker's last pass). Counts only."""
    from .privacy import residual_names

    left = residual_names(text.splitlines())   # line by line, as the masker's last pass checks them
    return [f"{len(left)} word(s) that may be names"] if left else []


def outbound_check(text: str) -> None:
    probs = outbound_problems(text)
    if probs:
        raise OutboundRefused("Not sent to the cloud model: " + "; ".join(probs) + ".")


# ---------------------------------------------------------------- optional tracing (Langfuse)
# One trace per assessment (pipeline sets TRACE), one generation per LLM call. Off unless LANGFUSE_HOST, _PUBLIC_KEY
# and _SECRET_KEY are set. Masked text only; point it at a Langfuse you run yourself. A failure never stops a run.
TRACE: contextvars.ContextVar[str | None] = contextvars.ContextVar("ocqa_trace", default=None)
_TRACE_DOWN = False   # set after the first connection failure, so a stopped Langfuse costs one short wait, not one per call


def _local_host(url: str) -> bool:
    """This machine or a container on its Docker network (a name with no dot)."""
    from urllib.parse import urlparse

    h = urlparse(url).hostname or ""
    return h in ("localhost", "127.0.0.1", "::1", "host.docker.internal") or "." not in h


def _trace(name: str, model: str, messages: list[dict], out: dict | None, t0: float, cached: bool, error: str = ""):
    """Send one LLM call to Langfuse as an OpenTelemetry span (OTLP/HTTP JSON, the format Langfuse v4 takes)."""
    global _TRACE_DOWN
    host, pk, sk = (os.environ.get(k) for k in ("LANGFUSE_HOST", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"))
    if not (host and pk and sk) or _TRACE_DOWN:
        return
    if not _local_host(host):   # a hosted Langfuse is a cloud service: same name check as a cloud LLM call
        try:
            outbound_check(json.dumps([messages[1:], out], ensure_ascii=False))
        except OutboundRefused:
            return
    attrs = {"langfuse.trace.name": "ocqa assessment", "langfuse.observation.type": "generation",
             "gen_ai.request.model": model, "langfuse.observation.model.name": model,
             "langfuse.observation.input": json.dumps(messages, ensure_ascii=False),
             "langfuse.observation.output": json.dumps(out, ensure_ascii=False),
             "langfuse.observation.metadata.backend": backend(), "langfuse.observation.metadata.cached": str(cached)}
    if error:
        attrs |= {"langfuse.observation.level": "ERROR", "langfuse.observation.status_message": error}
    span = {"traceId": TRACE.get() or uuid.uuid4().hex, "spanId": uuid.uuid4().hex[:16], "name": name, "kind": 1,
            "startTimeUnixNano": str(int(t0 * 1e9)), "endTimeUnixNano": str(int(time.time() * 1e9)),
            "attributes": [{"key": k, "value": {"stringValue": v}} for k, v in attrs.items()]}
    body = {"resourceSpans": [{"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "ocqa"}}]},
                               "scopeSpans": [{"scope": {"name": "ocqa"}, "spans": [span]}]}]}
    try:
        httpx.post(f"{host.rstrip('/')}/api/public/otel/v1/traces", json=body, auth=(pk, sk), timeout=3)
    except httpx.TransportError:
        _TRACE_DOWN = True
    except httpx.HTTPError:
        pass


# ---------------------------------------------------------------- calls
def _cache_path(key: str) -> Path | None:
    d = os.environ.get("OCQA_LLM_CACHE")
    return Path(d) / f"{key}.json" if d else None


def _ollama(messages: list[dict], schema: dict, num_ctx: int, model: str) -> dict:
    base = os.environ.get("OLLAMA_BASE_URL")
    if not base:
        raise LLMUnavailable("OLLAMA_BASE_URL is not set.")
    body = {"model": model, "messages": messages, "stream": False, "format": schema, "think": False,
            "keep_alive": os.environ.get("OLLAMA_KEEP_ALIVE", "60s"),
            "options": {"temperature": 0, "seed": SEED, "num_ctx": num_ctx}}
    try:
        r = httpx.post(f"{base.rstrip('/')}/api/chat", json=body, timeout=600)
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise LLMUnavailable(f"Local model server error: {e}") from e
    return json.loads(r.json()["message"]["content"])


def _groq(messages: list[dict], schema: dict, model: str, payload: str) -> dict:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise LLMUnavailable("GROQ_API_KEY is not set.")
    outbound_check(payload)   # the class-derived text in the request; the fixed prompt wording is ours
    msgs = [*messages[:-1], {"role": messages[-1]["role"], "content": messages[-1]["content"]
                             + "\n\nAnswer with JSON only, matching this schema:\n" + json.dumps(schema)}]
    for attempt in range(4):
        try:
            r = httpx.post("https://api.groq.com/openai/v1/chat/completions", timeout=180,
                           headers={"Authorization": f"Bearer {key}"},
                           json={"model": model, "messages": msgs, "temperature": 0, "seed": SEED,
                                 "response_format": {"type": "json_object"}})
        except httpx.HTTPError as e:
            raise LLMUnavailable(f"Groq unreachable: {type(e).__name__}") from e
        if r.status_code == 429 and attempt < 3:
            time.sleep(float(r.headers.get("retry-after", 5)) + 1)
            continue
        if r.status_code >= 400:
            try:
                err = r.json().get("error", {})
                detail = f'{err.get("code") or err.get("type")}: {str(err.get("message"))[:120]}'
            except ValueError:
                detail = ""
            raise LLMUnavailable(f"Groq error {r.status_code} {detail}")
        return json.loads(r.json()["choices"][0]["message"]["content"])
    raise LLMUnavailable("Groq rate limit")


def ask(system: str, user: str, schema: dict, num_ctx: int = 8192, payload: str | None = None) -> dict:
    """One narrow question; JSON answer. `payload` is the class-derived part of `user` (masked transcript lines,
    evidence); it is what the outbound check tests before a cloud call. Raises LLMUnavailable / OutboundRefused."""
    payload = user if payload is None else payload
    b = backend()
    if b == "off":
        raise LLMUnavailable("The LLM is switched off (OCQA_LLM=off).")
    model = model_name()
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    key = hashlib.sha256(json.dumps([b, model, messages, schema, num_ctx], sort_keys=True).encode()).hexdigest()[:32]
    cp = _cache_path(key)
    name = (schema.get("required") or ["answer"])[0]
    t0 = time.time()
    if cp and cp.exists():
        out = json.loads(cp.read_text(encoding="utf-8"))
        _trace(name, model, messages, out, t0, cached=True)
        return out
    try:
        out = _groq(messages, schema, model, payload) if b == "groq" else _ollama(messages, schema, num_ctx, model)
    except LLMUnavailable as e:
        if b != "ollama" or os.environ.get("OCQA_LLM_FALLBACK") != "groq":
            _trace(name, model, messages, None, t0, cached=False, error=str(e)[:200])
            raise
        fb = os.environ.get("GROQ_MODEL") or "openai/gpt-oss-120b"
        cp = _cache_path(hashlib.sha256(json.dumps(["groq", fb, messages, schema, num_ctx], sort_keys=True)
                                        .encode()).hexdigest()[:32])   # cached as the model that answered
        try:
            out = _groq(messages, schema, fb, payload)
        except (LLMUnavailable, OutboundRefused) as e2:
            _trace(name, fb, messages, None, t0, cached=False, error=str(e2)[:200])
            raise
        model = fb
    if cp:
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    _trace(name, model, messages, out, t0, cached=False)
    return out


# ---------------------------------------------------------------- transcript windows and quote checks
def fmt_line(c) -> str:
    from .privacy import line

    return line(c)


def window_text(cues, start_s: float, end_s: float, max_chars: int = 14000) -> str:
    lines = [fmt_line(c) for c in cues if start_s <= c.start < end_s]
    text = "\n".join(lines)
    return text[:max_chars]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]+", " ", (s or "").lower())).strip()


def verify_quote(quote: str, cues, near_s: float | None = None, slack_s: float = 90) -> tuple[bool, float | None]:
    """A quote counts only if it is (almost) verbatim in the masked transcript. Returns (ok, time of the line)."""
    q = _norm(quote)
    if len(q) < 6:
        return False, None
    cands = [c for c in cues if near_s is None or abs(c.start - near_s) <= slack_s] or list(cues)
    for c in cands:
        t = _norm(c.text)
        if q in t:
            return True, c.start
        m = difflib.SequenceMatcher(None, q, t, autojunk=False).find_longest_match(0, len(q), 0, len(t))
        if m.size >= max(12, 0.8 * len(q)):
            return True, c.start
    return False, None


def parse_mmss(s) -> float | None:
    m = re.match(r"\[?(\d{1,3}):(\d{2})\]?", str(s or "").strip())
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None
