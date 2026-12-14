# 02 - Serve a Small LLM on kind

This lab deploys `llama-server` (`ghcr.io/ggml-org/llama.cpp:server-b13235`) into the `ai-lab` `kind` cluster created in `01-lab-setup`, mounts the pre-downloaded `qwen2.5-0.5b-instruct-q4_k_m.gguf` model read-only from `/models`, exposes it through a `ClusterIP` Service, and streams a prompt response from your laptop.

## Prerequisites

Complete `01-lab-setup` first so the `ai-lab` cluster is running, the `llama.cpp` image is pre-loaded, and `/models/qwen2.5-0.5b-instruct-q4_k_m.gguf` is mounted inside the node.

## Files

- `deployment.yaml` — single-replica `llm-server` Deployment with resource requests/limits, a `/health` readiness probe, and the read-only `/models` hostPath volume
- `service.yaml` — `ClusterIP` Service named `llm-server` routing port `8080` to the pod
- `ask.sh` — sends a streaming chat completion request to `/v1/chat/completions` and prints tokens as they arrive

## Start the lab

Apply the manifests in this folder:

```bash
kubectl apply -f .
```

Wait until the model finishes loading and the pod reports ready:

```bash
kubectl rollout status deploy/llm-server --timeout=120s
```

## Ports

The Service is a `ClusterIP` and is only reachable inside the cluster by default. Forward it on localhost only:

- **Model server API**: local port `8080` -> Service `llm-server` port `8080`

Run this in a separate terminal (keep it open while sending prompts):

```bash
kubectl port-forward --address 127.0.0.1 svc/llm-server 8080:8080
```

## Check it works

Check the pod status, Service, and send a test prompt:

```bash
kubectl get pods -l app=llm-server
kubectl get svc llm-server
chmod +x ask.sh
./ask.sh "What is Kubernetes?"
```

You should see:

- The `llm-server-...` pod with `1/1` in the `READY` column and `Running` in `STATUS`
- The `llm-server` Service of type `ClusterIP` listening on port `8080/TCP`
- A short streamed answer about Kubernetes printed token by token in your terminal

## Stop and clean up

Remove the Deployment and Service without deleting the `ai-lab` cluster:

```bash
kubectl delete -f .
```
