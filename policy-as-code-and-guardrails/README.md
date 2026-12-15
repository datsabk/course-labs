# Policy as Code and Kubernetes Guardrails — Companion Labs

These folders hold the local lab files for the free course **Policy as Code and Kubernetes Guardrails**. Every lab runs on your own machine with no cloud account and no paid service.

## Lab folders

- [`01-lab-setup/`](01-lab-setup/README.md) — Creates a local `kind` cluster named `policy-lab`, installs Kyverno with Helm, checks the Kyverno CLI and `conftest`, and deploys the `good-app` and `bad-app` sample Deployments.
- [`02-first-policy/`](02-first-policy/README.md) — Applies a `ClusterPolicy` requiring the `app` label in `Audit` and `Enforce` modes, tested against `bad-deploy.yaml` and `good-deploy.yaml`.
- [`03-pod-security/`](03-pod-security/README.md) — Enforces Pod Security `ClusterPolicy` rules blocking privileged containers, host namespaces, and root containers, tested against `privileged-pod.yaml` and `safe-pod.yaml`.
- [`04-images-and-limits/`](04-images-and-limits/README.md) — Enforces `ClusterPolicy` rules requiring CPU/memory requests and limits, allowing only trusted image registries, and blocking the `latest` tag, tested with `./test-bad-examples.sh`.
- [`05-mutate-generate/`](05-mutate-generate/README.md) — Applies a mutate `ClusterPolicy` that adds default Pod labels, `allowPrivilegeEscalation: false`, and resource requests, plus a generate `ClusterPolicy` that creates a `default-deny` `NetworkPolicy` in every new namespace (`team-a`).
- [`06-policy-tests/`](06-policy-tests/README.md) — Tests three `ClusterPolicy` manifests offline with `kyverno apply` and `kyverno test .` against good and bad `Deployment` and `Pod` fixtures.
- [`07-conftest/`](07-conftest/README.md) — Tests Rego v1 policies offline with `conftest test`: Kubernetes manifests against `policy/limits.rego`, and Terraform plan JSON (with local `null` and `local` providers) against `policy/terraform/terraform.rego`.
- [`08-ci/`](08-ci/README.md) — Runs a GitHub Actions pull-request workflow locally with `act`, executing lint, `kyverno test`, `kyverno apply`, and `conftest test` before a required `policy-check` gate job.
- [`09-rollout/`](09-rollout/README.md) — Rolls out three Kyverno `ClusterPolicy` rules in `Audit` mode across the `payments` and `frontend` namespaces with `./audit-all.sh`, reads `PolicyReport` counts, and applies `workloads/fixed-apps.yaml` to drive failures to zero.
- [`10-capstone/`](10-capstone/README.md) — Brings together a ten-policy starter guardrail set with Kyverno CLI unit tests, Terraform `conftest` checks, a simulated bad vs good PR check, and a live `Audit` to `Enforce` rollout via `./capstone.sh`.
