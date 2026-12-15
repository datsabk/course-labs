# Lab 08 — Policy Checks in a CI Pipeline

This lab runs a GitHub Actions workflow locally with `act` to check a Kubernetes `Deployment` manifest (with the Kyverno CLI `v1.19.2`) and a Terraform plan JSON file (with `conftest` `0.71.1`) on every pull request. It requires no cloud account and no paid service.

## Ports

This lab does not open or publish any network port. All checks run inside short-lived Docker containers managed by `act` and evaluate local files only.

## Files

- `.github/workflows/policy-checks.yml` — GitHub Actions workflow with `lint`, `unit-tests`, `kyverno-check`, `conftest-check`, and the `policy-check` summary gate job.
- `policies/require-labels.yaml` — `ClusterPolicy` requiring `metadata.labels.app` on every `Deployment`.
- `policies/disallow-privileged-containers.yaml` — `ClusterPolicy` blocking `privileged: true` containers.
- `policies/tests/good-deploy.yaml` and `policies/tests/bad-deploy.yaml` — Unit-test fixtures for `kyverno-test.yaml`.
- `kyverno-test.yaml` — Kyverno CLI test suite (`cli.kyverno.io/v1alpha1`, `kind: Test`).
- `policy/terraform/terraform.rego` — Rego v1 rules checking required tags, public exposure, approved sizes, and protected destroys.
- `manifests/deployment.yaml` — Sample Kubernetes `Deployment` (`web-api`), compliant by default.
- `terraform/plan.json` — Sample Terraform plan JSON (`null_resource.web_app`), compliant by default.
- `make-bad-change.sh` — Introduces policy violations into both files.
- `fix-change.sh` — Restores both files to compliant versions.

## Start

Make sure Docker is running and `act` is installed (for example `brew install act` on macOS, or follow the install guide on https://nektosact.com/ for Linux and Windows), then move into this folder. The first run downloads the `catthehacker/ubuntu:act-22.04` runner image, which is large and takes a moment:

```bash
docker info >/dev/null && echo "Docker ready"
act --version
cd 08-ci
```

## Check

1. Introduce intentional violations in both the Deployment and the Terraform plan:

   ```bash
   ./make-bad-change.sh
   ```

2. Run the pull request workflow locally with `act` (on Apple Silicon Macs, add `--container-architecture linux/amd64`):

   ```bash
   act pull_request -P ubuntu-latest=catthehacker/ubuntu:act-22.04
   ```

   You should see `lint` and `unit-tests` succeed, while `kyverno-check` fails with the missing `app` label and `privileged` mode messages, `conftest-check` fails with missing `owner` tag, `public_access`, and unapproved size `xlarge` messages, and `policy-check` fails because upstream jobs failed.

3. Restore the compliant files and re-run the workflow:

   ```bash
   ./fix-change.sh
   act pull_request -P ubuntu-latest=catthehacker/ubuntu:act-22.04
   ```

   You should see all five jobs (`lint`, `unit-tests`, `kyverno-check`, `conftest-check`, and `policy-check`) report success with exit code `0`.

## Stop

`act` removes or stops short-lived job containers when a run ends, and no background service or port stays running. To reclaim disk space from the runner image later, run `docker image rm catthehacker/ubuntu:act-22.04`.
