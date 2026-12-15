# 05-mutate-generate

This lab applies a Kyverno mutate `ClusterPolicy` that adds default labels, `allowPrivilegeEscalation: false`, and baseline CPU/memory requests to Pods, plus a generate `ClusterPolicy` (and its aggregated RBAC `ClusterRole`) that creates a `default-deny` `NetworkPolicy` in every newly created namespace.

## Ports

- Port `6443` (bound on `127.0.0.1` by `kind` from `01-lab-setup`) is used by the local Kubernetes API server so `kubectl` can apply policies, namespaces, and Pods.
- `minimal-pod.yaml` uses container port `8080`.

## Prerequisites

- The `policy-lab` cluster and Kyverno installation from `01-lab-setup` are running.
- You have deleted enforcing policies from earlier labs (especially `04-images-and-limits`, which requires `limits`) so `minimal-pod.yaml` is only evaluated by this lab's policies.

## Start

Apply the aggregated `ClusterRole` for the Kyverno background controller first (because `kubectl apply -f policies/` processes files alphabetically and would apply `generate-default-networkpolicy.yaml` before `rbac-networkpolicy.yaml`), then apply the policies, wait for them to report ready, create the `team-a` namespace, and deploy `minimal-pod.yaml`:

```bash
kubectl apply -f policies/rbac-networkpolicy.yaml
kubectl apply -f policies/
kubectl wait --for=condition=Ready clusterpolicy/mutate-pod-defaults clusterpolicy/generate-default-networkpolicy --timeout=60s
kubectl create namespace team-a
kubectl apply -f minimal-pod.yaml
```

## Check

Verify that Kyverno generated the `default-deny` `NetworkPolicy` inside `team-a` and mutated `minimal-pod`:

```bash
kubectl get networkpolicy -n team-a
kubectl get pod minimal-pod -n team-a -o yaml
```

What you should see:

- `kubectl get networkpolicy -n team-a` lists `default-deny` (give the background controller a few seconds if it does not appear immediately). Current `kind` releases (since v0.24) enforce `NetworkPolicy` through `kindnet` and `kube-network-policies`, so `default-deny` blocks all ingress and egress traffic—including DNS—for Pods in `team-a` until you add explicit allow rules.
- `kubectl get pod minimal-pod -n team-a -o yaml` includes `managed-by: kyverno` and `environment: dev` under `metadata.labels`, `allowPrivilegeEscalation: false` under `securityContext`, and `cpu: 50m` and `memory: 64Mi` under `resources.requests`.

## Stop

Remove the namespace (which also deletes `minimal-pod` and `default-deny`) and the policies when you are done:

```bash
kubectl delete namespace team-a --ignore-not-found
kubectl delete -f policies/ --ignore-not-found
```
