#!/usr/bin/env bash
# Lets the course's agent fix the chart that break.sh broke, one failing check at a time. Run it here: ./agent-fix.sh
# Each round:
#   1. runs every check on chart/, in this order, and stops at the first one that fails:
#        validate  make validate: helm lint, helm template and kubeconform, on your laptop only
#        dry-run   helm template piped into a server-side dry run in the namespace fix-lab on kind-agent-lab
#        rollout   helm upgrade --install into fix-lab, then every pod must be Ready and listed by the Service
#   2. gives the agent that check's output (the evidence) and the brief, in a fresh work/ with a copy of chart/
#   3. shows the agent's change as a diff and asks you to accept or reject it
# It stops when every check passes, when you reject a diff, when the agent proposes no change, when the same check
# fails twice in a row (the agent is going round in circles), or after ROUNDS rounds. Then you take over.
# The agent never reaches the cluster: only this script does, as you would by hand.
# Another model: MODEL=qwen2.5-coder:7b ./agent-fix.sh   More steps per round: STEPS=20   A slower laptop: WAIT=180s
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT="$HERE/../01-lab-setup/agent.py"
STEPS="${STEPS:-12}"          # agent actions per round
ROUNDS="${ROUNDS:-5}"         # three breakages, one round each, plus a round in which everything passes
WAIT="${WAIT:-90s}"           # how long the rollout check waits for the pods to become Ready
CONTEXT=kind-agent-lab        # the lab cluster from 01-lab-setup, never your current context
NS=fix-lab                    # this lab's own namespace; break.sh deletes it, so every run starts empty
cd "$HERE"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

[ -f "$AGENT" ] || fail "no agent at $AGENT: clone the whole course-labs repository and run 01-lab-setup/setup.sh"
for tool in python3 make helm kubectl kubeconform curl diff; do
  command -v "$tool" >/dev/null || fail "$tool is not installed (see ../README.md, What you need)"
done
[ -f chart/Chart.yaml ] || fail "no chart/Chart.yaml: run ./break.sh first"
kubectl --context "$CONTEXT" get --raw /readyz >/dev/null 2>&1 \
  || fail "the kind cluster agent-lab is not answering: run ../01-lab-setup/check.sh"
curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
  || fail "Ollama is not answering on port 11434: start it, then run ../01-lab-setup/check.sh"
kubectl --context "$CONTEXT" get namespace "$NS" >/dev/null 2>&1 \
  || kubectl --context "$CONTEXT" create namespace "$NS"

# The checks, as you would type them, with their output. Each returns 1 if it failed.
check_validate() {
  echo "\$ make validate"
  make validate 2>&1
}

check_dry_run() {
  echo "\$ helm template web chart | kubectl apply --dry-run=server -n $NS -f -"
  { helm template web chart | kubectl --context "$CONTEXT" apply --dry-run=server -n "$NS" -f - ; } 2>&1
}

check_rollout() {
  local rc=0 ready=0 try
  echo "\$ helm upgrade --install web chart -n $NS"
  helm upgrade --install web chart --kube-context "$CONTEXT" -n "$NS" 2>&1 || return 1
  echo "\$ kubectl rollout status deployment/web -n $NS --timeout=$WAIT"
  kubectl --context "$CONTEXT" rollout status deployment/web -n "$NS" --timeout="$WAIT" 2>&1 || rc=1
  if [ "$rc" -eq 0 ]; then
    # Ready pods are not enough: the Service must list them as endpoints, or it sends traffic nowhere.
    for try in 1 2 3 4 5 6 7 8 9 10; do
      ready="$(kubectl --context "$CONTEXT" get endpointslices -n "$NS" -l kubernetes.io/service-name=web \
        -o jsonpath='{range .items[*].endpoints[*]}{.conditions.ready}{"\n"}{end}' 2>/dev/null | grep -c true || true)"
      [ "$ready" -gt 0 ] && break
      sleep 1
    done
    if [ "$ready" -gt 0 ]; then
      echo "the Service web sends traffic to $ready Ready pod(s)"
    else
      echo "FAIL: the pods are Ready, but the Service web lists none of them: its selector or targetPort matches no pod"
      rc=1
    fi
  fi
  if [ "$rc" -ne 0 ]; then
    echo "\$ kubectl get pods -n $NS --show-labels"
    kubectl --context "$CONTEXT" get pods -n "$NS" --show-labels 2>&1 || true
    echo "\$ kubectl get events -n $NS --field-selector type=Warning"
    kubectl --context "$CONTEXT" get events -n "$NS" --field-selector type=Warning 2>&1 || true
  fi
  return "$rc"
}

hint_for() {
  case "$1" in
    validate) echo "You can run this check yourself: the action run_check with the target validate." ;;
    dry-run) echo "This check needs the cluster, which you cannot reach, and your check validate passes already.
Read the error, then compare the chart with the brief and with the rules in AGENTS.md." ;;
    rollout) echo "The chart installed, but the rollout check failed. You cannot reach the cluster, and your check
validate passes already. The pods and events below say what went wrong: compare the chart with the brief." ;;
  esac
}

last=""
for round in $(seq 1 "$ROUNDS"); do
  echo "== round $round: the checks on chart/"
  failed=""
  for name in validate dry-run rollout; do
    case "$name" in
      validate) if out="$(check_validate)"; then ok=1; else ok=0; fi ;;
      dry-run) if out="$(check_dry_run)"; then ok=1; else ok=0; fi ;;
      rollout) if out="$(check_rollout)"; then ok=1; else ok=0; fi ;;
    esac
    if [ "$ok" -eq 1 ]; then
      echo "PASS: $name"
    else
      failed="$name"
      break
    fi
  done

  if [ -z "$failed" ]; then
    echo "PASS: all three checks pass (validate, dry-run, rollout), and every pod is Ready."
    echo "See them: kubectl get pods -n $NS. Compare chart/ with reference/: diff -ru reference chart"
    exit 0
  fi
  echo "$out"
  echo "FAIL: $failed"
  if [ "$failed" = "$last" ]; then
    echo "STOP: $failed failed again after the agent's fix, so the agent is going round in circles. Take over:"
    echo "the evidence above is your starting point. Fix chart/ yourself, then run make validate and ./agent-fix.sh."
    exit 1
  fi
  last="$failed"

  echo "== round $round: the agent proposes a fix for $failed (at most $STEPS steps)"
  rm -rf work
  mkdir work
  cp AGENTS.md Makefile work/
  cp -R chart work/chart
  task="The Helm chart in chart/ fails the check \"$failed\". The evidence, that check's own output, is below.
Fix chart/ so that this check passes, following AGENTS.md. Read the file the evidence points to before you change it.
Change only what the evidence points to, keep every value from the brief, and never delete a probe, a port or a label.
$(hint_for "$failed")

The brief the chart was written from:
$(cat brief.txt)

The evidence, from the check $failed:
$(printf '%s\n' "$out" | tail -c 3000)

Finish with the file and the line you changed, and why."
  status=0
  python3 "$AGENT" --dir "$HERE/work" --max-steps "$STEPS" "$task" || status=$?

  echo "== round $round: review the proposed diff"
  [ -f work/chart/Chart.yaml ] || fail "the agent left no work/chart/Chart.yaml (work/ is kept); chart/ is unchanged"
  if diff -ru chart work/chart; then
    echo "STOP: the agent proposed no change. Take over: the evidence above is your starting point."
    exit 1
  fi
  [ "$status" -eq 0 ] || echo "warning: the agent stopped before it finished, so its change may be incomplete"
  answer=""
  read -r -p "Accept this diff? [y/N] " answer || true
  case "$answer" in
    y|Y|yes)
      rm -rf chart.prev
      mv chart chart.prev
      mv work/chart chart
      echo "accepted: chart/ holds the fix, chart.prev/ the chart before it. All the checks run again." ;;
    *)
      echo "rejected: chart/ is unchanged. Fix it yourself, or run ./agent-fix.sh again for a new proposal."
      exit 1 ;;
  esac
done
echo "STOP: $ROUNDS rounds without every check passing. Take over: the last evidence above is your starting point."
exit 1
