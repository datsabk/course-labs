# Lab 07 — Rego Basics and Terraform Plans with `conftest`

This lab tests Kubernetes manifests and Terraform plan JSON files offline with `conftest` and Rego v1 policies. It runs completely locally, requires no running cluster or cloud account, and opens no network port.

## Files

- `policy/limits.rego` — Rego v1 policy in `package main` that denies any `Deployment` container missing `resources.limits`.
- `manifests/bad.yaml` — Sample `Deployment` (`bad-deploy`) that omits `resources` so the rule triggers a failure.
- `manifests/good.yaml` — Sample `Deployment` (`good-deploy`) that sets both `resources.requests` and `resources.limits` so the rule passes.
- `Makefile` — Helper targets (`plan`, `plan-destroy`, `test`, `test-destroy`, `clean`) to generate and check Terraform plan JSON (`plan-destroy` writes `plan-destroy-live.json` so it does not overwrite the `plan-destroy.json` fixture).
- `terraform/versions.tf` — Pins `hashicorp/null` (`3.3.2`) and `hashicorp/local` (`2.9.1`).
- `terraform/main.tf` — Defines one compliant resource (`null_resource.web_app`), one untagged resource (`null_resource.untagged_worker`), one resource with public exposure and an unapproved size (`null_resource.open_cache`), and a `local_file.inventory`.
- `policy/terraform/terraform.rego` — Rego v1 rules checking required tags, no public exposure, approved sizes, and protected destroys.
- `plan-destroy.json` — Sample Terraform plan JSON representing a destroy of a protected resource (`null_resource.primary_db`).

## Start

Make sure `conftest` (`v0.71.1`, installed in `01-lab-setup`) and `terraform` (`>= 1.5.0`) are available and move into this folder:

```bash
conftest --version
terraform version
cd 07-conftest
```

## Check

### 1. Kubernetes manifests (lesson 10)

Run `conftest test` against the bad manifest first, then the good manifest:

```bash
conftest test manifests/bad.yaml
conftest test manifests/good.yaml
```

For `manifests/bad.yaml`, you should see a `FAIL` line naming `manifests/bad.yaml`, namespace `main`, and the message `Container 'web' must set resource limits (spec.template.spec.containers[].resources.limits)`, followed by a summary with `1 failure, 0 exceptions` and a non-zero exit code.

For `manifests/good.yaml`, you should see no `FAIL` line, a summary with `1 passed, 0 warnings, 0 failures, 0 exceptions`, and exit code `0`.

### 2. Terraform plan JSON (lesson 11)

Generate the plan JSON and run `conftest` against the Terraform policies:

```bash
make plan
conftest test plan.json -p policy/terraform
```

You should see four `FAIL` lines: missing `owner` and `environment` tags on `null_resource.untagged_worker`, public exposure on `null_resource.open_cache`, and unapproved size `xlarge` on `null_resource.open_cache`. `null_resource.web_app` produces no failure.

To test destroy protection against the included destroy plan fixture:

```bash
conftest test plan-destroy.json -p policy/terraform
```

You should see one `FAIL` line saying `null_resource.primary_db is protected and cannot be destroyed`.

## Stop

Nothing runs in the background and no port is bound. Remove generated plan files with `make clean` if you want a tidy directory.
