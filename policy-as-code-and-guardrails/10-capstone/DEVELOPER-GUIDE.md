# Platform Guardrails: One-Page Developer Guide

Our cluster uses ten small, agreed-upon guardrails to catch risky misconfigurations early—on your laptop, in pull requests, and at deploy time. No surprise blocks.

## The Ten Rules

1. **Require `app` label** (`Deployment`) — Add `metadata.labels.app` so alerts, costs, and on-call ownership stay clear.
2. **Disallow privileged containers** (`Pod`) — Never set `securityContext.privileged: true`.
3. **Disallow host namespaces** (`Pod`) — Leave `hostPID`, `hostIPC`, and `hostNetwork` unset or `false`.
4. **Require `runAsNonRoot`** (`Pod`) — Set `runAsNonRoot: true` at the Pod or container level.
5. **Require CPU and memory requests and limits** (`Pod`) — Every container must declare both `requests` and `limits` for `cpu` and `memory`.
6. **Restrict image registries** (`Pod`) — Pull images only from approved registries (`docker.io/nginxinc/*` or `ghcr.io/example-org/*`).
7. **Disallow the mutable `latest` tag** (`Pod`) — Pin a specific version tag (for example, `1.28-alpine`) or digest.
8. **Verify image signatures** (`Pod`, rollout reference) — Production images must carry a valid signature from the CI signing key.
9. **Generate default-deny `NetworkPolicy`** (`Namespace`) — New namespaces receive a baseline `default-deny` policy automatically; add explicit allow rules for required traffic.
10. **Terraform plan checks** (CI only) — Every created/updated resource requires `owner` and `environment` tags, no public exposure, approved sizes (`small`, `medium`, `large`), and no destroy of `protected` resources.

## Test Before You Open a Pull Request

```bash
kyverno test .
kyverno apply policies/*.yaml --resource workloads/my-app.yaml
conftest test terraform/plan.json -p policy/terraform
```

If a check fails, read the message line: it names the exact field and shows what value to add.

## Need a Temporary Exception?

1. Do **not** disable the policy or ask an admin to bypass admission.
2. Open a pull request adding a scoped `PolicyException` under the `kyverno` namespace with:
   - exact `policyName` and `ruleNames` (include `autogen-*` rules for Deployments),
   - exact `namespace` and resource `name`,
   - label `owner-team`, plus annotations `policies.kyverno.io/ticket` and `policies.kyverno.io/expires` (30–90 days max).
3. Platform or security approvers review and merge. Exceptions do not auto-renew.

## Help

- Policy source and tests: this repository's `policies/` and `policy/` folders.
- Questions or false positives: open an issue or pull request against the policies repo with the failing resource YAML attached.
