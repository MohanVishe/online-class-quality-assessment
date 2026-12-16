# Production image: API + web UI. Not the dev container (.devcontainer/), which has dev tools.
# Build:  docker build -t ocqa .
# Run:    see docker-compose.yml (adds the local Ollama server on a private network).
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /bin/
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 app
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH \
    HF_HOME=/models/hf SPEAKER_MODEL=/models/campplus_en.onnx PYTHONUNBUFFERED=1 UV_HTTP_TIMEOUT=600
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project   # downloads stay in the build cache, not the image
COPY cqa2 ./cqa2
COPY app.py api.py factors.yaml README.md ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev && mkdir -p /models && chown app /models
USER app
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD curl -fs http://127.0.0.1:7860/health || exit 1
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "7860"]
