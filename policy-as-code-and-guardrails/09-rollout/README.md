# 09 — Audit Mode, Policy Reports, and Policy Exceptions

Roll out three Kyverno `ClusterPolicy` rules in `Audit` mode across two namespaces (`payments` and `frontend`), inspect the generated `PolicyReport` objects, fix the failing workloads, and switch the policies to `Enforce` when reports are clean. Then grant a scoped, temporary `PolicyException` to one legacy Deployment while keeping the same spec blocked everywhere else.

No cloud account is required. All manifests use pinned container image tags and run inside your local `policy-lab` `kind` cluster from `01-lab-setup/`. Container ports `80` (legacy sample apps) and `8080` (unprivileged sample apps) are used inside the cluster; no host port mapping is required.

## Files

- `audit-all.sh` — applies the sample namespaces, workloads, and three `Audit`-mode policies, then waits for the reports controller to scan them.
- `policies/require-app-label.yaml` — requires `metadata.labels.app` on every `Deployment` (`Audit` mode).
- `policies/disallow-privileged-containers.yaml` — disallows privileged containers on `Pod` / `Deployment` (`Audit` mode).
- `policies/require-requests-limits.yaml` — requires CPU and memory requests and limits on every container (`Audit` mode).
- `workloads/namespaces.yaml` — creates the `payments` and `frontend` namespaces.
- `workloads/apps.yaml` — deploys two compliant apps (`billing-api`, `web-ui`) and two non-compliant apps (`legacy-worker`, `promo-banner`).
- `workloads/fixed-apps.yaml` — updated manifests that fix `legacy-worker` and `promo-banner`.
- `exception.yaml` — grants a scoped `PolicyException` in namespace `kyverno` for `legacy-app` in `payments` only.
- `legacy-app.yaml` — a privileged Deployment in `payments` covered by `exception.yaml`.
- `legacy-app-frontend.yaml` — the same privileged Deployment spec in `frontend`, which stays rejected.

## Start

Make sure your `policy-lab` cluster is running (`kubectl get nodes`), then run:

```bash
chmod +x audit-all.sh
./audit-all.sh
```

## Check (Part 1: Audit Mode and Reports)

List policy reports across all namespaces:

```bash
kubectl get policyreports -A
```

You should see one UID-named report per resource (each Deployment and its Pod in `payments` and `frontend`) with `KIND`, resource `NAME`, `PASS`, `FAIL`, `WARN`, `ERROR`, `SKIP`, and `AGE` columns. Because the policies are cluster-wide with background scanning, rows from other namespaces—such as `lab-apps` from `01-lab-setup/` (where `bad-app` fails the label and limits rules) and `kind`'s `local-path-storage`—also appear; ignore them here or filter with `-n payments` and `-n frontend`. Wait 10–15 seconds and re-run if the reports have not appeared yet.

To inspect which specific resource failed which rule:

```bash
kubectl describe policyreport -n payments
```

To apply the fixes and confirm failures drop to zero:

```bash
kubectl apply -f workloads/fixed-apps.yaml
kubectl get policyreports -A
```

After a short rescan, you should see `FAIL` equal `0` in `payments` and `frontend` (rows from other namespaces such as `lab-apps` and `local-path-storage` remain unchanged).

## Check (Part 2: Policy Exceptions)

Enable `PolicyException` processing in the `kyverno` namespace (if not already enabled) and enforce `disallow-privileged-containers`:

```bash
helm upgrade kyverno kyverno/kyverno -n kyverno --version 3.9.2 \
  --reuse-values --set features.policyExceptions.enabled=true --set features.policyExceptions.namespace=kyverno --wait
kubectl patch clusterpolicy disallow-privileged-containers --type=merge \
  -p '{"spec":{"validationFailureAction":"Enforce"}}'
```

Apply the exception and the two legacy app manifests:

```bash
kubectl apply -f exception.yaml
kubectl apply -f legacy-app.yaml
kubectl apply -f legacy-app-frontend.yaml
```

You should see `legacy-app` created in `payments`, while `legacy-app` in `frontend` is rejected by `disallow-privileged-containers`.

To list all active exceptions with their owners and expiry dates:

```bash
kubectl get policyexceptions -n kyverno
```

## Stop

Remove the lab exception, policies, and namespaces when finished:

```bash
kubectl delete -f exception.yaml --ignore-not-found
kubectl delete -f legacy-app.yaml --ignore-not-found
kubectl delete -f policies/
kubectl delete -f workloads/namespaces.yaml
```
