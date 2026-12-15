# 01-lab-setup

This lab builds the local practice environment for the course: a single-node `kind` cluster named `policy-lab`, Kyverno installed with Helm (`3.9.2` / app `v1.19.2`), the Kyverno CLI (`v1.19.2`), `conftest` (`v0.71.1`), and two sample Deployments (`good-app` and `bad-app`) in the `lab-apps` namespace.

We pin Kyverno chart `3.9.2` (app `v1.19.2`) because it supports both `ClusterPolicy` and the newer CEL-based `ValidatingPolicy` kinds. Kyverno `1.20.0` removed the legacy `ClusterPolicy` kind.

## Ports

- Port `6443` (bound on `127.0.0.1` by `kind`) is used by the local Kubernetes API server so `kubectl` and `helm` can talk to the cluster.

## Prerequisites

- Docker running locally
- `kind` (`v0.33.0` or compatible)
- `kubectl`
- `helm` (`v3`)
- `kyverno` CLI (`v1.19.2`) — if missing, `setup.sh` prints the install command
- `conftest` (`v0.71.1`) — if missing, `setup.sh` prints the install command

## Start

Run from this directory:

```bash
chmod +x setup.sh teardown.sh
./setup.sh
```

## Check

Verify the cluster, Kyverno controllers, webhooks, sample apps, and CLI tools:

```bash
kubectl get nodes
kubectl get pods -n kyverno
kubectl get validatingwebhookconfigurations | grep kyverno
kubectl get mutatingwebhookconfigurations | grep kyverno
kubectl get deployments -n lab-apps
kyverno version
conftest --version
```

What you should see:

- One `kind` node (`policy-lab-control-plane`) in `Ready` state.
- Four Kyverno deployments' pods in `Running` state inside the `kyverno` namespace (`kyverno-admission-controller`, `kyverno-background-controller`, `kyverno-cleanup-controller`, and `kyverno-reports-controller`).
- Kyverno webhook configurations including `kyverno-resource-validating-webhook-cfg` and `kyverno-resource-mutating-webhook-cfg`.
- Both `good-app` and `bad-app` Deployments available in the `lab-apps` namespace.
- Version lines printed by `kyverno version` and `conftest --version`.

## Stop

Delete the local cluster when you are done:

```bash
./teardown.sh
```
