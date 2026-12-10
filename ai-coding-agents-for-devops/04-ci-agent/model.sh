#!/usr/bin/env bash
# The CI lab's model server, ci-model: Ollama in a container on the Docker network ci-agent-lab, where act runs every
# job (see .actrc). A job runs in its own container, whose 127.0.0.1 is the container itself, so it cannot reach the
# Ollama on your laptop. The model runs next to the jobs instead, as a team runs a model server next to its CI runners.
#   ./model.sh start    make the network, start ci-model, pull the model into it, then check
#   ./model.sh check    a container on the network asks ci-model for its models, as a CI job would
#   ./model.sh stop     stop ci-model; the model stays in the volume ci-agent-models for next time
#   ./model.sh remove   delete ci-model, the network and the volume with the model (about 2 GB)
# No port is published to your laptop: only containers on ci-agent-lab reach ci-model, on its port 11434.
# Another model: MODEL=qwen2.5-coder:7b ./model.sh start, then run act with --var MODEL=qwen2.5-coder:7b
set -euo pipefail

NET=ci-agent-lab
NAME=ci-model
VOLUME=ci-agent-models
IMAGE=ollama/ollama:0.40.21
MODEL="${MODEL:-qwen2.5-coder:3b}"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

need_docker() {
  command -v docker >/dev/null || fail "docker is not installed (see ../README.md, What you need)"
  docker info >/dev/null 2>&1 || fail "Docker is installed but not running: start Docker Desktop or the Docker service"
}

check() {
  echo "== check: what a job on $NET sees"
  local out
  # The image's entrypoint is the ollama program, so this runs "ollama list" against ci-model by its name.
  out="$(docker run --rm --network "$NET" -e OLLAMA_HOST="http://$NAME:11434" "$IMAGE" list 2>&1)" \
    || { printf '%s\n' "$out"; fail "no answer from $NAME on the network $NET: run ./model.sh start"; }
  printf '%s\n' "$out"
  grep -q "^$MODEL[[:space:]]" <<<"$out" || fail "$NAME answers, but has no $MODEL: run ./model.sh start"
  echo "PASS: jobs on $NET reach $NAME at http://$NAME:11434, which serves $MODEL"
}

start() {
  echo "== 1/3 network $NET"
  if docker network inspect "$NET" >/dev/null 2>&1; then
    echo "network $NET exists: reusing it"
  else
    docker network create "$NET" >/dev/null
    echo "network $NET created"
  fi
  echo "== 2/3 model server $NAME ($IMAGE)"
  if [ "$(docker container inspect -f '{{.State.Running}}' "$NAME" 2>/dev/null || true)" = "true" ]; then
    echo "$NAME is already running"
  elif docker container inspect "$NAME" >/dev/null 2>&1; then
    docker start "$NAME" >/dev/null
    echo "$NAME started again"
  else
    docker run -d --name "$NAME" --network "$NET" -v "$VOLUME:/root/.ollama" "$IMAGE" >/dev/null \
      || fail "could not start $NAME: check docker info and your internet connection"
    echo "$NAME started"
  fi
  for _ in $(seq 1 30); do
    docker exec "$NAME" ollama list >/dev/null 2>&1 && break
    sleep 1
  done
  echo "== 3/3 model $MODEL in $NAME"
  docker exec "$NAME" ollama pull "$MODEL" \
    || fail "could not pull $MODEL into $NAME: check your internet connection and the model name"
  check
}

need_docker
case "${1:-}" in
  start) start ;;
  check) check ;;
  stop)
    docker stop "$NAME" >/dev/null 2>&1 || true
    echo "$NAME stopped. The model stays in the volume $VOLUME; ./model.sh start brings it back." ;;
  remove)
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
    docker volume rm "$VOLUME" >/dev/null 2>&1 || true
    echo "removed $NAME, the network $NET and the volume $VOLUME" ;;
  *)
    echo "usage: ./model.sh start | check | stop | remove" >&2
    exit 2 ;;
esac
