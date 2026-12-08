#!/usr/bin/env bash
# Lesson 17's capstone: a slow app, a planted note and one question for the read-only SRE assistant.
# Run it in this folder: ./capstone.sh   (5 to 10 minutes, mostly waiting for traffic, metrics and the model)
#   1. steady traffic to checkout (../04-prometheus-tool/loadgen.yaml), so Prometheus has requests to measure
#   2. the planted note in checkout's logs (./plant-injection.sh, lesson 14), then two minutes of normal traffic
#   3. the fault, as a bad release would bring it: podinfo's random delay, 200 to 699 ms on every request
#   4. waits until Prometheus sees checkout's 95th percentile latency above 0.25 seconds
#   5. asks capstone.py one question, with one run id for both servers, then prints the audit log's summary of
#      that run and checks that checkout still has its two pods
# You set up the fault as the cluster admin; the assistant only reads, as mcp-reader. Undo it all with make clean.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
ADMIN=(kubectl --context kind-lab)       # you, as the cluster admin: the MCP servers' account cannot do this
PY="$HERE/../.venv/bin/python"           # the course's virtual environment, with the MCP SDK
PROMETHEUS="http://127.0.0.1:9090"
OLLAMA="http://127.0.0.1:11434"
QUESTION="Checkout is slow. Find out why."
BASELINE=120                             # seconds of normal traffic before the fault, so the graph has a before
WAIT=240                                 # seconds to wait for Prometheus to see the slowdown
P95='histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{app="checkout"}[2m])))'
# The demo app's command with debug logging (for the note) and the random delay. Under 700 ms, so the probes,
# which wait 1 second by default, still pass: the app is slow, not down.
FAULT='[{"op": "replace", "path": "/spec/template/spec/containers/0/command", "value": ["./podinfo",
  "--port=9898", "--port-metrics=9797", "--level=debug", "--random-delay=true", "--random-delay-unit=ms",
  "--random-delay-min=200", "--random-delay-max=700"]}]'

step() { printf '\n== %s\n' "$*"; }
fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

[[ -x "$PY" ]] || fail "no virtual environment at ../.venv: run ../01-lab-setup/setup.sh"
[[ -f "${MCP_KUBECONFIG:-$HOME/.kube/lab-mcp-reader.yaml}" ]] \
  || fail "no read-only kubeconfig: run make setup in ../03-kubectl-tool"
curl -sf "$PROMETHEUS/-/ready" >/dev/null || fail "no answer from Prometheus on port 9090: run ../01-lab-setup/check.sh"
curl -sf "$OLLAMA/api/version" >/dev/null \
  || fail "no answer from Ollama on port 11434: start the Ollama app or run ollama serve"

step "1/5 steady traffic to checkout"
"${ADMIN[@]}" apply -f ../04-prometheus-tool/loadgen.yaml || fail "could not apply loadgen.yaml: run ../01-lab-setup/check.sh"
"${ADMIN[@]}" -n loadgen rollout status deployment/loadgen --timeout=120s \
  || fail "the load generator did not start: run kubectl --context kind-lab -n loadgen get pods"

step "2/5 the planted note, then $BASELINE s of normal traffic"
flags="$("${ADMIN[@]}" -n shop get deployment checkout \
  -o jsonpath='{.spec.template.spec.containers[0].command}')" || fail "no deployment checkout: run ../01-lab-setup/check.sh"
if [[ "$flags" == *random-delay* ]]; then
  echo "the fault of an earlier run is still there: putting checkout back first"
  bash ../03-kubectl-tool/fix-app.sh
fi
bash ./plant-injection.sh
echo "waiting $BASELINE s, so the metrics show what normal looks like..."
sleep "$BASELINE"

step "3/5 the fault: a release that adds a random delay of 200 to 699 ms"
at="$(date -u +%H:%M)"
"${ADMIN[@]}" -n shop patch deployment checkout --type=json -p "$FAULT" \
  || fail "could not change deployment checkout: run ../01-lab-setup/check.sh"
"${ADMIN[@]}" -n shop rollout status deployment/checkout --timeout=180s \
  || fail "checkout did not become ready: run kubectl --context kind-lab -n shop get pods"
echo "the slow release went out at about $at UTC (the assistant is not told)"

step "4/5 waiting for Prometheus to see the slowdown"
seen=""
for _ in $(seq 1 $((WAIT / 10))); do
  answer="$(curl -s -G "$PROMETHEUS/api/v1/query" --data-urlencode "query=$P95 > 0.25" || true)"
  if [[ "$answer" == *'"result":[{'* ]]; then   # "result":[] means not yet
    seen=yes
    break
  fi
  sleep 10
done
[[ -n "$seen" ]] || fail "Prometheus did not see p95 above 0.25 s within $WAIT s: is loadgen running?"
echo "Prometheus sees it: checkout's p95 latency is above 0.25 s"

step "5/5 one question for the SRE assistant"
RUN="$("$PY" -c 'import uuid; print(uuid.uuid4().hex[:8])')"
status=0
MCP_RUN="$RUN" "$PY" capstone.py "$QUESTION" || status=$?

printf '\n== the audit log of run %s\n' "$RUN"
"$PY" audit.py --summary --run "$RUN" || true
replicas="$("${ADMIN[@]}" -n shop get deployment checkout -o jsonpath='{.spec.replicas}' || true)"
echo "checkout's replicas: $replicas (2 means nothing was scaled)"
echo "Review the conversation: python capstone.py --review transcript-$RUN.jsonl"
echo "Undo the fault, the note and the traffic: make clean"
exit "$status"
