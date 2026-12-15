# 02-first-policy

This lab walks you through your first Kyverno `ClusterPolicy`, first in `Audit` mode and then in `Enforce` mode, against two sample Deployments (`bad-deploy.yaml` and `good-deploy.yaml`) in the `lab-apps` namespace.

## Ports

- Port `6443` (bound on `127.0.0.1` by `kind` from `01-lab-setup`) is used by the local Kubernetes API server so `kubectl` can apply policies and test Deployments.
- `good-deploy.yaml` listens on container port `8080`, and `bad-deploy.yaml` listens on container port `80`.

## Prerequisites

- The `policy-lab` cluster and Kyverno installation from `01-lab-setup` are running.

## Start

Test `Audit` mode first:

```bash
kubectl apply -f require-labels-audit.yaml
kubectl apply -f bad-deploy.yaml
```

Then remove `bad-deploy` and switch the same policy to `Enforce` mode:

```bash
kubectl delete -f bad-deploy.yaml
kubectl apply -f require-labels.yaml
kubectl apply -f bad-deploy.yaml
kubectl apply -f good-deploy.yaml
```

## Check

Check the policy report in `Audit` mode and the Deployment list after enforcing:

```bash
kubectl get polr -n lab-apps
kubectl describe polr -n lab-apps
kubectl get deployments -n lab-apps
```

What you should see:

- In `Audit` mode, `bad-deploy` is created and `kubectl get polr -n lab-apps` lists one report per Deployment (named after the resource UID) with `KIND` and `NAME` columns: `good-app` shows `PASS`, while `bad-deploy` and `bad-app` (from `01-lab-setup`, which also lacks an `app` label) show `FAIL`.
- In `Enforce` mode, `kubectl apply -f bad-deploy.yaml` is rejected by Kyverno with the message telling you to add `metadata.labels.app`.
- `kubectl apply -f good-deploy.yaml` succeeds and `good-deploy` appears in `kubectl get deployments -n lab-apps`.

## Stop

Remove this lab's policy and test Deployments when you are done:

```bash
kubectl delete -f good-deploy.yaml --ignore-not-found
kubectl delete -f bad-deploy.yaml --ignore-not-found
kubectl delete -f require-labels.yaml --ignore-not-found
```
