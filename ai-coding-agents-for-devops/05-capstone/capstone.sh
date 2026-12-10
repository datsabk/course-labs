#!/usr/bin/env bash
# capstone.sh: one AI-assisted pull request, from ticket to deploy, in six stages. Run it in this folder: ./capstone.sh
#   1/6 ticket   prints TICKET.md and runs the chart tests: the ticket's acceptance test fails, as it should on main
#   2/6 kind     installs chart/ as it is on main into the namespace capstone on kind: release web, revision 1
#   3/6 agent    the course's agent drafts the change in work/, a copy, from the ticket and AGENTS.md
#   4/6 local    capstone.sh, not the agent, refuses changes outside chart/ and runs every check on work/, then
#                copies work/chart/ into chart/: that is the pull request, and git diff shows it
#   5/6 CI       act runs .github/workflows/ci.yml as for pull request 17: checks, suggest-fix (only when checks
#                fail) and summary. Then it prints the CI summary
#   6/6 review   shows the diff and a checklist and asks you to approve; only then it upgrades the release on kind
# The agent never reaches the cluster, CI never deploys, and nothing is committed: you approve and deploy.
#   ./capstone.sh --continue   after you took over from the agent in work/chart/: starts again at stage 4
# Another model: MODEL=qwen2.5-coder:7b ./capstone.sh   More agent steps: STEPS=24   A slower laptop: WAIT=180s
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AGENT="$HERE/../01-lab-setup/agent.py"
STEPS="${STEPS:-16}"          # agent actions
WAIT="${WAIT:-90s}"           # how long a rollout may take before capstone.sh gives up
CONTEXT=kind-agent-lab        # the lab cluster from 01-lab-setup, never your current context
NS=capstone                   # this lab's namespace; stage 2 deletes and recreates it, so every run starts empty
NET=ci-agent-lab              # the Docker network of the CI jobs (see .actrc)
MESSAGE="Reviewed by a person"
cd "$HERE"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }
stop() { printf 'STOP: %s\n' "$*" >&2; exit 1; }

FROM=1
case "${1:-}" in
  "") ;;
  --continue) FROM=4 ;;
  *) echo "usage: ./capstone.sh [--continue]" >&2; exit 2 ;;
esac

for tool in python3 make helm kubectl kubeconform git docker act curl cmp; do
  command -v "$tool" >/dev/null || fail "$tool is not installed (see ../README.md, What you need)"
done
[ -f "$AGENT" ] || fail "no agent at $AGENT: clone the whole course-labs repository"
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || fail "this folder is not in a git clone: clone course-labs with git"
docker info >/dev/null 2>&1 || fail "Docker is not running: start Docker Desktop or the Docker service"
kubectl --context "$CONTEXT" get --raw /readyz >/dev/null 2>&1 \
  || fail "the kind cluster agent-lab is not answering: run ../01-lab-setup/check.sh"

ready_pods() {
  kubectl --context "$CONTEXT" get deployment web -n "$NS" -o jsonpath='{.status.readyReplicas}' 2>/dev/null || true
}

# podinfo's message, read through the Kubernetes API server's proxy to the Service web: no port opens on your laptop.
# It asks up to 10 times, because the Service may need a few seconds to list new pods. $1: the message to wait for.
message() {
  local got="" try
  for try in 1 2 3 4 5 6 7 8 9 10; do
    got="$(kubectl --context "$CONTEXT" get --raw "/api/v1/namespaces/$NS/services/web:http/proxy/api/info" 2>/dev/null \
      | python3 -c 'import json, sys; print(json.load(sys.stdin).get("message", ""))' 2>/dev/null || true)"
    if [ -n "$got" ] && { [ -z "${1:-}" ] || [ "$got" = "$1" ]; }; then break; fi
    sleep 1
  done
  printf '%s\n' "${got:-(no answer from podinfo)}"
}

rollout() {
  kubectl --context "$CONTEXT" rollout status deployment/web -n "$NS" --timeout="$WAIT" \
    || fail "the pods did not become Ready within $WAIT: kubectl --context $CONTEXT get events -n $NS shows why"
}

if [ "$FROM" -eq 1 ]; then
  git diff --quiet -- chart tests \
    || fail "chart/ or tests/ has changes from an earlier run: run git restore chart tests, or ./capstone.sh --continue"
  curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 \
    || fail "Ollama is not answering on port 11434: start it, then run ../01-lab-setup/check.sh"

  echo "== 1/6 the ticket, and its acceptance test on main"
  cat TICKET.md
  echo "\$ make test"
  out="$(make test 2>&1 || true)"
  grep -E ' \.\.\. (ok|FAIL|ERROR)$|^Ran |^FAILED \(|^OK$' <<<"$out" || true
  grep -q '^FAILED (failures=3)$' <<<"$out" \
    || fail "expected the 3 tests of Web17Test to fail on main: run git restore chart tests, then ./capstone.sh"
  echo "As expected: the team's rules pass, and Web17Test fails until the ticket is done."

  echo "== 2/6 the release before the ticket: web, revision 1, in the namespace $NS on kind"
  kubectl --context "$CONTEXT" delete namespace "$NS" --ignore-not-found --wait=true
  kubectl --context "$CONTEXT" create namespace "$NS"
  helm install web chart --kube-context "$CONTEXT" -n "$NS"
  rollout
  echo "revision 1: $(ready_pods) pod(s) Ready, and podinfo says: $(message)"

  echo "== 3/6 the agent drafts the change from the ticket, in work/ (at most $STEPS steps)"
  rm -rf work
  mkdir work
  cp -R AGENTS.md Makefile TICKET.md chart tests work/
  task="Do the ticket in TICKET.md, following AGENTS.md. Change only files under chart/.
Read TICKET.md, chart/values.yaml and chart/templates/deployment.yaml before you change anything.
Then run the check validate and the check test. Finish only when both pass, and say which files and lines you changed."
  status=0
  python3 "$AGENT" --dir "$HERE/work" --max-steps "$STEPS" "$task" || status=$?
  [ "$status" -eq 0 ] || echo "warning: the agent stopped before it finished; stage 4 checks what it left"
fi

echo "== 4/6 local checks on the agent's draft, run by capstone.sh, not by the agent"
[ -f work/chart/Chart.yaml ] || fail "there is no work/chart/: run ./capstone.sh without --continue"
outside=""
while IFS= read -r -d '' file; do
  rel="${file#work/}"
  case "$rel" in chart/*|*__pycache__*) continue ;; esac
  if [ ! -f "$rel" ] || ! cmp -s "$rel" "$file"; then outside="$outside $rel"; fi
done < <(find work -type f -print0)
[ -z "$outside" ] || stop "the draft changes files outside chart/:$outside. Nothing was copied. Run ./capstone.sh again
for a new draft, or take over: put those files back, fix work/chart/, then ./capstone.sh --continue"
echo "PASS: the draft changes only files under chart/"
take_over="Take over: fix work/chart/ until make -C work all passes, then run ./capstone.sh --continue"
echo "\$ make -C work validate"
make -C work validate || stop "validate fails on the draft. $take_over"
echo "\$ make -C work test"
make -C work test || stop "the chart tests fail on the draft. $take_over"
rm -rf chart
cp -R work/chart chart
echo "PASS: every local check passes. The pull request is open: chart/ now holds the draft"
git --no-pager diff --stat -- chart

echo "== 5/6 CI: act runs the workflow as for pull request 17, web-17 into main"
if ! docker network inspect "$NET" >/dev/null 2>&1; then
  docker network create "$NET" >/dev/null
  echo "created the Docker network $NET for the CI jobs"
fi
rm -rf .artifacts ci-summary
ci=0
act pull_request --eventpath pr-event.json || ci=$?
zips=(.artifacts/*/ci-summary/ci-summary.zip)
if [ -f "${zips[0]}" ]; then
  python3 -m zipfile -e "${zips[0]}" ci-summary
  echo "== the CI summary"
  cat ci-summary/ci-summary.md
else
  echo "warning: no CI summary in .artifacts/: read act's log above"
fi
[ "$ci" -eq 0 ] || stop "CI failed (act exit status $ci). Read the summary and act's log. If suggest-fix ran, its
suggestion is in .artifacts/*/fix-suggestion/: unpack it as in 04-ci-agent and review it like any patch"

echo "== 6/6 your review: the diff, the checks, then your decision"
helm status web --kube-context "$CONTEXT" -n "$NS" >/dev/null 2>&1 \
  || fail "there is no release web in the namespace $NS: run git restore chart, then ./capstone.sh from the start"
git --no-pager diff -- chart
cat <<'EOF'
Review checklist:
  1. Scope    every hunk is in the ticket, and only chart/ changed
  2. Values   new settings live in values.yaml; the template reads .Values
  3. Safety   probes, ports, labels, limits and the image tag are unchanged
  4. Checks   lint, kubeconform and the tests pass, locally and in CI
  5. Tests    no test, assertion or CI step was weakened
  6. Rollout  you know what changes on kind, and how to roll back
EOF
answer=""
read -r -p "Approve the pull request and deploy it to kind? [y/N] " answer || true
case "$answer" in
  y|Y|yes) ;;
  *)
    echo "Not approved: nothing was deployed. chart/ keeps the draft: edit it, or throw it away with git restore chart."
    exit 0 ;;
esac
helm upgrade web chart --kube-context "$CONTEXT" -n "$NS"
rollout
kubectl --context "$CONTEXT" get pods -n "$NS"
helm history web --kube-context "$CONTEXT" -n "$NS"
said="$(message "$MESSAGE")"
echo "revision 2: $(ready_pods) pod(s) Ready, and podinfo says: $said"
[ "$said" = "$MESSAGE" ] || fail "podinfo does not show the ticket's message: compare the diff with TICKET.md"
echo "PASS: the reviewed change is running on kind. Nothing was committed: git diff -- chart still shows it."
echo "Roll back with: helm rollback web 1 --kube-context $CONTEXT -n $NS"
