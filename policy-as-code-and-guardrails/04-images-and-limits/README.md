# 04-images-and-limits

This lab enforces three Kyverno `ClusterPolicy` manifests that require CPU and memory requests and limits, restrict images to trusted registries, and block the `latest` tag, then tests them against three bad Pod manifests and one good Pod manifest in the `lab-apps` namespace.

## Ports

- Port `6443` (bound on `127.0.0.1` by `kind` from `01-lab-setup`) is used by the local Kubernetes API server so `kubectl` can apply policies and test Pods.
- Each Pod manifest in `examples/` uses container port `8080`.

## Prerequisites

- The `policy-lab` cluster and Kyverno installation from `01-lab-setup` are running.
- You have removed the enforcing policies from earlier labs if you want to isolate this lab's output (optional).

## Start

Make sure the test script is executable and run it from this folder:

```bash
chmod +x test-bad-examples.sh
./test-bad-examples.sh
```

The script applies the three policies in `policies/`, waits for each policy to report ready, submits each bad manifest in `examples/` to verify Kyverno rejects it, and submits `examples/good-pod.yaml` to verify Kyverno accepts it.

## Check

Check that the policies are active and only `good-pod` is running:

```bash
kubectl get clusterpolicy
kubectl get pods -n lab-apps
```

What you should see:

- `examples/bad-no-limits.yaml` is rejected with a message requiring CPU and memory requests and limits.
- `examples/bad-untrusted-registry.yaml` is rejected with a message saying images must come from an approved registry (`docker.io/nginxinc/*` or `ghcr.io/example-org/*`).
- `examples/bad-latest-tag.yaml` is rejected with a message blocking mutable `latest` tags.
- `examples/good-pod.yaml` is accepted with `pod/good-pod created`, and `kubectl get pods -n lab-apps` lists `good-pod`.

## Stop

Remove this lab's Pod and policies when you are done:

```bash
kubectl delete -f examples/good-pod.yaml --ignore-not-found
kubectl delete -f policies/ --ignore-not-found
```
