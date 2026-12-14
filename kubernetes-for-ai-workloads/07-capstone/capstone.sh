#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOAD_TEST_PY="$SCRIPT_DIR/../04-load-test/load_test.py"
INSTALL_KEDA="$SCRIPT_DIR/../05-keda/install-keda.sh"
DASHBOARD_JSON="$SCRIPT_DIR/../06-dashboards/dashboard.json"

TARGET_P95_SECONDS="${TARGET_P95_SECONDS:-6.0}"
PF_PROM_PID=""

cleanup() {
  if [ -n "$PF_PROM_PID" ] && kill -0 "$PF_PROM_PID" >/dev/null 2>&1; then
    kill "$PF_PROM_PID" >/dev/null 2>&1 || true
    wait "$PF_PROM_PID" >/dev/null 2>&1 || true
  fi
  kubectl delete job capstone-load-baseline capstone-load-spike capstone-load-post --ignore-not-found >/dev/null 2>&1 || true
  kubectl delete configmap llm-load-test --ignore-not-found >/dev/null 2>&1 || true
}
trap cleanup EXIT

start_load_job() {
  local job_name="$1"
  local users="$2"
  local requests="$3"
  kubectl delete job "$job_name" --ignore-not-found >/dev/null 2>&1 || true
  kubectl apply -f - >/dev/null <<EOF
apiVersion: batch/v1
kind: Job
metadata:
  name: ${job_name}
  namespace: default
spec:
  backoffLimit: 0
  ttlSecondsAfterFinished: 120
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: load-test
          image: python:3.12-slim
          command:
            - python3
            - /scripts/load_test.py
            - --url
            - http://llm:8080
            - --users
            - "${users}"
            - --requests
            - "${requests}"
          volumeMounts:
            - name: load-script
              mountPath: /scripts
              readOnly: true
      volumes:
        - name: load-script
          configMap:
            name: llm-load-test
EOF
}

for cmd in kubectl helm python3 curl; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: '$cmd' is required." >&2
    exit 1
  fi
done

echo "==> Step 1/6: Checking cluster connection"
kubectl cluster-info >/dev/null 2>&1 || {
  echo "ERROR: Cannot reach your kind cluster. Run labs/01-lab-setup/setup.sh first." >&2
  exit 1
}

echo "==> Step 2/6: Deploying llm Deployment and Service"
kubectl apply -f "$SCRIPT_DIR/deployment.yaml"
kubectl apply -f "$SCRIPT_DIR/service.yaml"
kubectl rollout status deployment/llm --timeout=180s

echo "==> Step 3/6: Ensuring KEDA is installed"
if ! kubectl get namespace keda >/dev/null 2>&1; then
  bash "$INSTALL_KEDA"
else
  echo "KEDA namespace already exists; skipping install."
fi

echo "==> Step 4/6: Applying ServiceMonitor, Grafana dashboard, alert rules, and ScaledObject"
kubectl apply -f "$SCRIPT_DIR/servicemonitor.yaml"

if [ -f "$DASHBOARD_JSON" ]; then
  kubectl create configmap llm-inference-dashboard \
    --from-file=llm-inference-latency.json="$DASHBOARD_JSON" \
    --namespace=monitoring \
    --dry-run=client -o yaml | kubectl apply -f -
  kubectl label configmap llm-inference-dashboard \
    --namespace=monitoring \
    grafana_dashboard="1" \
    --overwrite
else
  echo "WARNING: $DASHBOARD_JSON not found; skipping dashboard ConfigMap." >&2
fi

kubectl apply -f "$SCRIPT_DIR/alert-rule.yaml"
kubectl apply -f "$SCRIPT_DIR/scaledobject.yaml"

echo "==> Step 5/6: Creating ConfigMap for in-cluster load tests against http://llm:8080"
if [ ! -f "$LOAD_TEST_PY" ]; then
  echo "ERROR: $LOAD_TEST_PY not found." >&2
  exit 1
fi
kubectl create configmap llm-load-test \
  --from-file=load_test.py="$LOAD_TEST_PY" \
  --namespace=default \
  --dry-run=client -o yaml | kubectl apply -f -

echo "==> Running baseline load test in-cluster (2 concurrent users)"
start_load_job capstone-load-baseline 2 6
kubectl wait --for=condition=complete job/capstone-load-baseline --timeout=180s
kubectl logs job/capstone-load-baseline

echo "==> Running load spike in-cluster (6 concurrent users, 60 requests) to trigger KEDA scale-out"
start_load_job capstone-load-spike 6 60

PEAK_REPLICAS="$(kubectl get deploy llm -o jsonpath='{.status.replicas}' 2>/dev/null || echo 1)"
for i in $(seq 1 24); do
  CURRENT_REPLICAS="$(kubectl get deploy llm -o jsonpath='{.status.replicas}' 2>/dev/null || echo 1)"
  READY_REPLICAS="$(kubectl get deploy llm -o jsonpath='{.status.readyReplicas}' 2>/dev/null || echo 0)"
  SPIKE_DONE="$(kubectl get job capstone-load-spike -o jsonpath='{.status.succeeded}' 2>/dev/null || echo 0)"
  echo "   [check $i] replicas=${CURRENT_REPLICAS:-0} ready=${READY_REPLICAS:-0}"
  if [ "${CURRENT_REPLICAS:-0}" -gt "${PEAK_REPLICAS:-0}" ]; then
    PEAK_REPLICAS="$CURRENT_REPLICAS"
  fi
  if [ "${READY_REPLICAS:-0}" -ge 2 ] && [ "${SPIKE_DONE:-0}" -ge 1 ]; then
    break
  fi
  sleep 5
done

kubectl wait --for=condition=complete job/capstone-load-spike --timeout=180s || true
kubectl logs job/capstone-load-spike || true

echo "==> Step 6/6: Checking post-scale-out latency in-cluster (target p95 <= ${TARGET_P95_SECONDS}s)"
start_load_job capstone-load-post 4 8
kubectl wait --for=condition=complete job/capstone-load-post --timeout=180s
POST_OUT="$(kubectl logs job/capstone-load-post)"
echo "$POST_OUT"

POST_P95="$(echo "$POST_OUT" | awk '/^[[:space:]]*4[[:space:]]/{print $6}' | tr -d 's')"

echo "==> Checking Prometheus alert rule status (127.0.0.1:9090)"
ALERT_SUMMARY="unavailable"
if kubectl get svc -n monitoring monitoring-kube-prometheus-prometheus >/dev/null 2>&1; then
  kubectl port-forward -n monitoring --address 127.0.0.1 svc/monitoring-kube-prometheus-prometheus 9090:9090 >/dev/null 2>&1 &
  PF_PROM_PID=$!
  for i in $(seq 1 10); do
    if curl -sf http://127.0.0.1:9090/-/ready >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
  ALERT_SUMMARY="$(curl -sf http://127.0.0.1:9090/api/v1/alerts 2>/dev/null | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
    alerts = [a for a in data.get("data", {}).get("alerts", []) if a.get("labels", {}).get("service") == "llm"]
    if not alerts:
        print("OK (0 firing or pending)")
    else:
        print(", ".join(a["labels"].get("alertname", "?") + ":" + a.get("state", "?") for a in alerts))
except Exception:
    print("unavailable")
' || true)"
fi

FINAL_REPLICAS="$(kubectl get deploy llm -o jsonpath='{.status.readyReplicas}' 2>/dev/null || echo 0)"
TARGET_STATUS="PASS"
if [ -n "$POST_P95" ]; then
  TARGET_STATUS="$(python3 -c "print('PASS' if float('$POST_P95') <= float('$TARGET_P95_SECONDS') else 'ABOVE TARGET')")"
else
  TARGET_STATUS="UNKNOWN"
fi

echo ""
echo "================ Capstone Run Summary ================"
echo "Deployment         : default/llm"
echo "Peak replicas seen : ${PEAK_REPLICAS:-1}"
if [ "${PEAK_REPLICAS:-1}" -le 1 ]; then
  echo "Hint               : Scale-out did not trigger before the spike finished; check KEDA/Prometheus or rerun with more requests."
fi
echo "Ready replicas now : ${FINAL_REPLICAS:-0}"
echo "Post-scale p95     : ${POST_P95:-n/a}s (target <= ${TARGET_P95_SECONDS}s -> ${TARGET_STATUS})"
echo "Alerts (service=llm): ${ALERT_SUMMARY}"
echo "Grafana dashboard  : kubectl port-forward -n monitoring --address 127.0.0.1 svc/monitoring-grafana 3000:80"
echo "Runbook            : $SCRIPT_DIR/runbook.md"
echo "======================================================"
