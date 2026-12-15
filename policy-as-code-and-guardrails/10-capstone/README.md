# 10 — Capstone: A Guardrail Set for a Real Platform Team

Bring together every piece of the course into one working starter guardrail set: Kubernetes Kyverno policies, offline CLI unit tests, Terraform `conftest` checks, a simulated CI pull-request check, and a cluster rollout from `Audit` mode to zero violations and `Enforce`.

No cloud account is required. All manifests use pinned container image tags and run locally with `kyverno`, `conftest`, and your `policy-lab` `kind` cluster from `01-lab-setup/`. Container port `80` (non-compliant sample app) and container port `8080` (compliant unprivileged sample app) are used inside the cluster; no host port mapping is required.

## Files

- `capstone.sh` — runs the end-to-end capstone workflow: policy unit tests, Terraform `conftest` checks, bad vs good pull-request check, and (when `policy-lab` is running) `Audit` rollout, `PolicyReport` inspection, remediation, and `Enforce`.
- `DEVELOPER-GUIDE.md` — a one-page plain-English guide explaining the starter rules, how to test locally, and how to request a scoped exception.
- `kyverno-test.yaml` — Kyverno CLI test manifest verifying good and bad `Deployment` and `Pod` fixtures offline.
- `policies/` — the starter Kyverno `ClusterPolicy` manifests (set to `Audit` mode for safe initial rollout), including labels, Pod security, limits, trusted registries, disallowing the `latest` tag, and generating a default `NetworkPolicy`.
- `policies/tests/` — good and bad Kubernetes fixtures used by `kyverno test .`.
- `examples/verify-image-signatures.yaml` — reference Kyverno `verifyImages` policy showing how to enforce signed images with a Cosign public key once you have a signed registry.
- `policy/terraform/terraform.rego` — Rego v1 Terraform plan checks (required tags, no public exposure, approved sizes, no destroy of protected resources).
- `terraform/plan-bad.json` and `terraform/plan-good.json` — illustrative Terraform plan JSON fixtures using the local `null_resource` provider.
- `workloads/namespaces.yaml`, `workloads/bad-app.yaml`, `workloads/good-app.yaml` — sample cluster namespace and workloads demonstrating audit findings before and after fixes.

## Start

Make sure `kyverno` (`v1.19.2`) and `conftest` (`0.71.1`) are installed, and start your `policy-lab` `kind` cluster if you want to run the live cluster rollout step. Then run:

```bash
chmod +x capstone.sh
./capstone.sh
```

## Check

When `./capstone.sh` finishes, you should see:

1. `kyverno test .` passes every unit test case for both good and bad resources.
2. `conftest test terraform/plan-good.json -p policy/terraform` exits `0`, and `terraform/plan-bad.json` fails with clear messages explaining which tags or settings to fix.
3. The simulated CI check rejects `workloads/bad-app.yaml` and accepts `workloads/good-app.yaml`.
4. If your `policy-lab` cluster is running, `PolicyReport` output in namespace `capstone-app` moves from `FAIL` findings to `FAIL` count `0` after `workloads/good-app.yaml` is applied, and the policies patch cleanly to `Enforce`.

You can also inspect the reports manually at any time:

```bash
kubectl get policyreports -n capstone-app
kubectl describe policyreport -n capstone-app
```

## Stop

Remove the capstone namespace and policies from your cluster when finished:

```bash
kubectl delete -f workloads/namespaces.yaml --ignore-not-found
kubectl delete -f policies/ --ignore-not-found
```
