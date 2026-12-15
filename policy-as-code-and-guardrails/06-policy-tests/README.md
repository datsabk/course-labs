# 06-policy-tests

Test Kyverno `ClusterPolicy` manifests locally with the Kyverno CLI before applying them to a cluster. This lab runs entirely against YAML files on disk and does not require a running `kind` cluster.

## Ports

This lab does not open or publish any network port because `kyverno apply` and `kyverno test` evaluate local files only.

## Files

- `policies/require-labels.yaml` — Requires `metadata.labels.app` on every `Deployment`.
- `policies/require-requests-limits.yaml` — Requires CPU and memory `requests` and `limits` on every `Pod` container.
- `policies/disallow-privileged-containers.yaml` — Blocks `privileged: true` containers on every `Pod`.
- `resources/good-deploy.yaml` — Compliant `Deployment` with `app: good-deploy`.
- `resources/bad-deploy.yaml` — Non-compliant `Deployment` missing the `app` label.
- `resources/good-pod.yaml` — Compliant `Pod` with resource requests, limits, and `privileged: false`.
- `resources/bad-pod.yaml` — Non-compliant `Pod` missing requests/limits and setting `privileged: true`.
- `kyverno-test.yaml` — Kyverno CLI test suite (`cli.kyverno.io/v1alpha1`, `kind: Test`) asserting expected `pass` and `fail` outcomes.

## Start and check

1. Confirm the Kyverno CLI is installed:

   ```bash
   kyverno version
   ```

2. Run a quick check against a single manifest on disk with no cluster:

   ```bash
   kyverno apply policies/require-labels.yaml --resource resources/bad-deploy.yaml
   ```

   You should see Kyverno report `fail: 1` for `bad-deploy` against rule `check-app-label`.

3. Run the full test suite in this directory:

   ```bash
   kyverno test .
   ```

   You should see a table listing each policy, rule, and resource with `Pass` in the `RESULT` column, followed by:

   ```text
   Test Summary: 6 tests passed and 0 tests failed.
   ```

## Stop and clean up

No containers, background processes, or cluster resources are created by this lab, so there is nothing to stop. If you edit a policy or test file while experimenting, restore the original contents before moving on.
