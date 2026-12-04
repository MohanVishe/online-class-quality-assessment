#!/usr/bin/env bash
# One-command install: builds the app image, starts a local Ollama, pulls the model, and waits until the app answers.
#
#   ./install.sh                 GPU if Docker can use one, otherwise CPU
#   ./install.sh --cpu           force CPU (no NVIDIA GPU needed; slower)
#   ./install.sh --no-llm        skip the local LLM (the four LLM factors then say "not assessed")
#   ./install.sh --model NAME    another Ollama model (default qwen3.5:9b, about 6.6 GB)
#
# Needs Docker with Compose v2.24 or newer. On Windows, run it in WSL or Git Bash with Docker Desktop running.
# Optional environment: OCQA_PORT (default 7870), OCQA_API_TOKEN, OCQA_SAMPLES (folder of saved assessments).
set -euo pipefail
cd "$(dirname "$0")"

CPU=0
LLM=1
MODEL="${OLLAMA_MODEL:-qwen3.5:9b}"
PORT="${OCQA_PORT:-7870}"
while [ $# -gt 0 ]; do
  case "$1" in
    --cpu) CPU=1 ;;
    --no-llm) LLM=0 ;;
    --model) MODEL="$2"; shift ;;
    -h|--help) sed -n 2,10p "$0"; exit 0 ;;
    *) echo "Unknown option: $1 (see ./install.sh --help)"; exit 1 ;;
  esac
  shift
done

say() { printf '\n==> %s\n' "$*"; }

command -v docker >/dev/null || { echo "Docker is required: https://docs.docker.com/get-docker/"; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker is installed but not running. Start Docker and run this again."; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required."; exit 1; }

if [ "$CPU" = 0 ]; then
  say "Checking for an NVIDIA GPU in Docker"
  if docker run --rm --gpus all busybox true >/dev/null 2>&1; then
    echo "GPU found."
  else
    echo "No GPU available to Docker: installing in CPU mode (slower; see README)."
    CPU=1
  fi
fi

FILES=(-f docker-compose.yml)
[ "$CPU" = 1 ] && FILES+=(-f docker-compose.cpu.yml)
PROFILE=()
OWN_OLLAMA=0
export OLLAMA_MODEL="$MODEL"
if [ "$LLM" = 0 ]; then
  export OCQA_LLM=off
else
  docker volume create ollama >/dev/null           # the model store, kept between installs
  if [ -n "$(docker ps -q -f name='^ollama$')" ]; then
    echo "Using the Ollama container already running."
  else
    PROFILE=(--profile ollama)
    OWN_OLLAMA=1
  fi
fi

say "Building and starting the app (the first build downloads a few GB and takes several minutes)"
docker compose -p ocqa "${FILES[@]}" "${PROFILE[@]}" up -d --build

if [ "$LLM" = 1 ]; then
  if [ "$OWN_OLLAMA" = 1 ]; then
    OLLAMA=(docker compose -p ocqa "${FILES[@]}" "${PROFILE[@]}" exec -T ollama)
  else
    docker network connect ocqa-net ollama 2>/dev/null || true
    OLLAMA=(docker exec ollama)
  fi
  say "Pulling the local model $MODEL (once; about 6.6 GB for the default)"
  for _ in $(seq 1 30); do "${OLLAMA[@]}" ollama list >/dev/null 2>&1 && break; sleep 2; done
  "${OLLAMA[@]}" ollama pull "$MODEL"
fi

say "Waiting for the app to answer on port $PORT"
for _ in $(seq 1 120); do
  if curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
    echo
    curl -s "http://127.0.0.1:$PORT/health"; echo
    say "Ready: open http://127.0.0.1:$PORT and upload a class recording (.mp4) and/or its Zoom transcript (.vtt)."
    exit 0
  fi
  sleep 5
done
echo "The app did not answer within 10 minutes. Check the logs: docker compose -p ocqa logs app"
exit 1
