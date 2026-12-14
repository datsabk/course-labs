# Runbook: LLM Inference Service (`default/llm`)

## Service overview
- **Deployment / Service:** `default/llm` on port `8080`
- **Model server:** `llama-server` (`ghcr.io/ggml-org/llama.cpp:server-b13235`) serving `qwen2.5-0.5b-instruct-q4_k_m.gguf`
- **Autoscaler:** KEDA `ScaledObject/llm-autoscaler` (`minReplicaCount: 1`, `maxReplicaCount: 3`, threshold `2` active/queued requests)
- **Dashboard:** Grafana `LLM Inference Latency & Throughput` (port `3000`)
- **Alerts:** `LLMHighTimePerToken` (> `0.25s`/token for `2m`), `LLMPodRestarting` (any restart in `10m`)

## First 5 minutes when an alert fires
1. Check pod health and replicas:
   `kubectl get deploy llm`
   `kubectl get pods -l app=llm`
2. Check autoscaler state:
   `kubectl get scaledobject llm-autoscaler`
   `kubectl describe scaledobject llm-autoscaler`
3. Check recent pod restarts or OOMKills:
   `kubectl describe pod -l app=llm | tail -n 30`
4. Check Prometheus scrape and alert state (port `9090`):
   `kubectl port-forward -n monitoring --address 127.0.0.1 svc/monitoring-kube-prometheus-prometheus 9090:9090`

## Common incidents and safe actions
- **Slow tokens, replicas stuck at `maxReplicaCount`:** Raise `maxReplicaCount` in `scaledobject.yaml` if node memory and CPU allow, or lower the server's `--n-predict` (`-n`) cap, ask callers to send a smaller `max_tokens`, or rate-limit callers.
- **KEDA shows `Ready: False` or no scaling:** Verify `ServiceMonitor/llm` exists and Prometheus returns values for `llamacpp:requests_processing`.
- **Pod in `CrashLoopBackOff` / `OOMKilled` (exit code `137`):** Lower `--ctx-size` or raise `resources.limits.memory`. Do not remove the `startupProbe`.
- **Bad rollout after model/flag change:** Roll back immediately with `kubectl rollout undo deployment/llm`.

## Escalation
- Page the platform on-call if `LLMHighTimePerToken` stays firing for more than 15 minutes or all replicas fail readiness checks.
- Attach: Grafana screenshot, output of `kubectl get pods -l app=llm`, and the last 50 lines of `kubectl logs -l app=llm --tail=50`.
