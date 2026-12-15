# 03-pod-security

This lab enforces three Kyverno Pod Security `ClusterPolicy` manifests that block privileged containers, host namespaces, and root containers, then tests them against `privileged-pod.yaml` and `safe-pod.yaml` in the `lab-apps` namespace.

## Ports

- Port `6443` (bound on `127.0.0.1` by `kind` from `01-lab-setup`) is used by the local Kubernetes API server so `kubectl` can apply policies and test Pods.
- `safe-pod.yaml` listens on container port `8080`, and `privileged-pod.yaml` requests container port `80`.

## Prerequisites

- The `policy-lab` cluster and Kyverno installation from `01-lab-setup` are running.

## Start

Apply the three Pod Security policies and test both Pods:

```bash
kubectl apply -f policies/
kubectl apply -f privileged-pod.yaml
kubectl apply -f safe-pod.yaml
```

## Check

Check that the policies are active and that only `safe-pod` is running:

```bash
kubectl get clusterpolicy
kubectl get pods -n lab-apps
```

What you should see:

- `kubectl apply -f policies/` creates `disallow-privileged-containers`, `disallow-host-namespaces`, and `require-run-as-nonroot`.
- `kubectl apply -f privileged-pod.yaml` is rejected by Kyverno with admission webhook messages naming the `privileged` setting, host namespaces, and `runAsNonRoot`.
- `kubectl apply -f safe-pod.yaml` succeeds with `pod/safe-pod created`, and `kubectl get pods -n lab-apps` lists `safe-pod`.

## Stop

Remove this lab's Pod and policies when you are done:

```bash
kubectl delete -f safe-pod.yaml --ignore-not-found
kubectl delete -f privileged-pod.yaml --ignore-not-found
kubectl delete -f policies/ --ignore-not-found
```
