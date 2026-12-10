# 02-helm-chart: a Helm chart drafted by the agent

Lessons:

- [Generate a Helm Chart with AI, Step by Step](https://abhishekkothari.in/free-courses/ai-coding-agents-for-devops/generate-a-helm-chart-with-ai.html)
- [Helm Lint and Template: Validate a Generated Chart](https://abhishekkothari.in/free-courses/ai-coding-agents-for-devops/helm-lint-and-template-validation.html)
- [Schema Checks for Helm Charts with kubeconform](https://abhishekkothari.in/free-courses/ai-coding-agents-for-devops/schema-checks-for-helm-with-kubeconform.html)

The course's agent writes a Helm chart for a small web app from a short brief, and you install the draft on the
kind cluster to see whether it works first time. The app is [podinfo](https://github.com/stefanprodan/podinfo), an
open-source demo web server: image `ghcr.io/stefanprodan/podinfo:7.0.0`, HTTP on port 9898, a liveness check on
`/healthz` and a readiness check on `/readyz`. Lessons 11 and 12 use this folder too, to validate the chart.

| File | What it is |
| --- | --- |
| `generate.sh` | Makes `work/` with only `AGENTS.md` and the `Makefile`, runs `../01-lab-setup/agent.py` there with `prompt.txt`, then moves the draft to `chart/` and lists its files |
| `fix.sh` | Runs `helm lint` and `helm template` piped into a server-side dry run on `chart/`; if one fails, gives the agent a copy of the chart, the brief and the error text in a fresh `work/`, shows the diff of its fix and runs the checks again |
| `prompt.txt` | The brief: the app's image and tag, port, probes, replicas, CPU and memory, the Service, the order of the files, the check and the report |
| `AGENTS.md` | The folder's context file: four files only, settings in `values.yaml`, names, labels, a pinned tag, resources, probes and the check |
| `Makefile` | `make check` (`helm lint`, then `helm template` must render), `make lint`, `make template` and `make validate` (`check`, then kubeconform). The agent runs `check`; it may not edit this file |
| `reference/` | A chart a person wrote from the same brief and rules, to compare with the draft, or to use if the agent cannot finish one |
| `.gitignore` | Keeps `work/`, `chart/` and `chart.prev/`, which `generate.sh` and `fix.sh` make, out of Git |

## What you need

The bench from [01-lab-setup](../01-lab-setup/README.md), with `./check.sh` there ending in `All checks passed.`:
Ollama with `qwen2.5-coder:3b`, the kind cluster `agent-lab` (kubectl context `kind-agent-lab`), Helm 4, make and
kubeconform v0.8.0. The kind node needs internet access once, to pull the podinfo image, and `make validate` on
every run.

## Ports

This lab opens no port of its own. Everything stays on 127.0.0.1:

- **Port 11434:** the agent reaches Ollama there, as in 01-lab-setup.
- **The kind API server:** Helm and kubectl reach it on 127.0.0.1 at the random port kind chose.
- **Port 9898 (optional):** the `kubectl port-forward` check below listens on 127.0.0.1 port 9898 while it runs.

## Start: let the agent draft the chart

```sh
./generate.sh
```

If you see `permission denied`, run `chmod +x generate.sh` once, or start it as `bash generate.sh`. You should see
three stages, each starting with `==`. In stage 2 the agent prints one block per step: the action, its reason
(`why:`), the diff of each file it writes, and the result of each `make check`. A good run ends like this (the
model's steps and wording vary from run to run):

```
files changed: chart/Chart.yaml, chart/values.yaml, chart/templates/deployment.yaml, chart/templates/service.yaml
== 3/3 hand the draft over
chart/ now holds the agent's draft:
chart/Chart.yaml
chart/templates/deployment.yaml
chart/templates/service.yaml
chart/values.yaml
The agent finished. Read every file, then install it: helm install web ./chart
```

Running `./generate.sh` again writes a new draft and keeps the previous one as `chart.prev/`.

## Read the draft

Read every file in `chart/` before you install it. These two commands show which settings the templates read from
`values.yaml`, and which of the brief's values were typed straight into a template instead:

```sh
grep -rho '\.Values\.[A-Za-z0-9_.]*' chart/templates | sort -u
grep -rnE 'podinfo|7\.0\.0|9898|50m|250m|64Mi|128Mi' chart/templates
```

Run them on `reference/templates` instead and the first prints eight settings, from `.Values.containerPort` to
`.Values.service.type`, while the second prints nothing. Each line the second prints for your draft is a hard-coded
value, with its file and line number.

## Check: install the draft on kind

```sh
helm install web ./chart
kubectl get pods
```

`helm install` prints the release: `NAME: web`, `NAMESPACE: default`, `STATUS: deployed`, `REVISION: 1` and
`DESCRIPTION: Install complete`. It returns once Kubernetes has accepted the objects, without waiting for the pods,
so run `kubectl get pods` again after a minute. You should see two pods whose names start with `web-`, each `1/1`
under READY and `Running` under STATUS. `1/1` means the readiness probe passed.

Optional: check that the app answers. In one terminal:

```sh
kubectl port-forward --address 127.0.0.1 service/web 9898:9898
```

It prints `Forwarding from 127.0.0.1:9898 -> 9898` and keeps running. In a second terminal,
`curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9898/readyz` should print `200`. Stop the forward with
Ctrl+C.

To try `reference/` instead, run `make check CHART=reference` and `helm install web ./reference`.

## Validate: lint, render and dry-run the chart (lesson 11)

Run these with no release installed (`helm uninstall web` first), and check that kubectl points at the lab:
`kubectl config current-context` should print `kind-agent-lab`.

```sh
helm lint ./chart
helm template web ./chart
helm template web ./chart | kubectl apply --dry-run=server -f -
```

You should see:

- `helm lint`: `==> Linting ./chart`, the message `[INFO] Chart.yaml: icon is recommended` (an icon is optional) and
  `1 chart(s) linted, 0 chart(s) failed`. `[ERROR]` lines and `Error: 1 chart(s) linted, 1 chart(s) failed` mean the
  chart would not install.
- `helm template`: the plain YAML, the Service first and then the Deployment, each after a `# Source:` line. Compare
  it with `prompt.txt`. `helm template web ./chart --set replicaCount=3 | grep 'replicas:'` should print
  `replicas: 3`; if it still says 2, the template typed the number in.
- The server dry run: `service/web created (server dry run)` and `deployment.apps/web created (server dry run)`.
  Nothing is saved: `kubectl get deployments` still prints `No resources found in default namespace.`

## Feed the errors back: fix.sh (lesson 11)

`fix.sh` needs a failing check. If your draft passes all three, plant a mistake the first two cannot see: in
`chart/values.yaml` (or wherever your draft wrote it), change the memory limit `128Mi` to `128MB`. `helm lint` still
passes, and the dry run prints `Error from server (BadRequest): error when creating "STDIN": Deployment in version
"v1" cannot be handled as a Deployment: quantities must match the regular expression ...`. Then:

```sh
./fix.sh
```

If you see `permission denied`, run `chmod +x fix.sh` once. It needs Ollama and the kind cluster, like
`generate.sh`. You should see four stages: `== 1/4` the checks and their errors, `== 2/4` the agent's steps,
`== 3/4` the diff of what it changed (the chart before is kept as `chart.prev/`), and `== 4/4` the checks again,
ending in `PASS: all checks pass now.` Read the diff before you keep it: `128M` passes too, but it is not the
brief's `128Mi`. To undo the agent's change, run `rm -rf chart && mv chart.prev chart`.

If all checks pass at the start, it prints `All checks passed: there is no error to feed back.` and stops.

## Schema check: make validate (lesson 12)

`make validate` runs `make check`, then pipes `helm template web chart` into kubeconform, which checks every field and
type against the Kubernetes 1.37.0 schema (`KUBE_VERSION` in the `Makefile`). It needs no cluster but downloads the
schemas from GitHub. You should see `check`'s `PASS:` line, then:

```
helm template web chart | kubeconform -strict -summary -kubernetes-version 1.37.0
Summary: 2 resources found parsing stdin - Valid: 2, Invalid: 0, Errors: 0, Skipped: 0
PASS: kubeconform found every object valid for Kubernetes 1.37.0
```

Plant a made-up field: add `memoryLimit: 128Mi` below `image:` in `chart/templates/deployment.yaml`, indented like it.
`make check` passes; `make validate` stops with `Invalid: 1` and a line ending
`at '/spec/template/spec/containers/0': additional properties 'memoryLimit' not allowed`. Delete the line afterwards.

For the agent, add this line under `## Checks` in `AGENTS.md` (both scripts copy that file next to the agent):
`- Before you finish, also run the target validate and fix what it reports.` With the field planted, `./fix.sh`
should then show a step `run_check validate` and end with `PASS: all checks pass now.`

## Stop

```sh
helm uninstall web
```

It prints `release "web" uninstalled` and deletes the Deployment, its pods and the Service. Leave the cluster and
Ollama running for the next lessons. To install a new draft over the old one, use `helm upgrade web ./chart` instead
of uninstalling.

## If it goes wrong

- **`FAILED: Ollama is not answering on port 11434`:** start Ollama, then run `../01-lab-setup/check.sh`.
- **The agent stops after 20 steps, or because it repeated an action 3 times:** the loop went wrong. Run
  `./generate.sh` again, give it more room with `STEPS=30 ./generate.sh`, or use a larger model with
  `MODEL=qwen2.5-coder:7b ./generate.sh` (pull it first with `ollama pull qwen2.5-coder:7b`).
- **`FAILED: the agent wrote no chart/Chart.yaml`:** look in `work/` for what it wrote instead. After two failed runs,
  copy the person's chart and carry on: `rm -rf chart && cp -R reference chart`.
- **`Error: INSTALLATION FAILED: cannot reuse a name that is still in use`:** the release `web` exists. Use
  `helm upgrade web ./chart`, or `helm uninstall web` first.
- **`Error: INSTALLATION FAILED:` with any other message:** Helm could not render a template, or the cluster rejected
  an object. Lesson 11 shows how to find the cause with `helm lint`, `helm template` and a server-side dry run.
- **`ErrImagePull` or `ImagePullBackOff`:** the image name or tag in the draft is wrong, or the node has no internet.
  `kubectl describe pod <pod-name>` shows the image it tried under Events.
- **`Running` but `0/1` for minutes, or `CrashLoopBackOff`:** a probe checks the wrong port or path. Compare the
  probes with the brief and look under Events in `kubectl describe pod <pod-name>`.
- **`CreateContainerConfigError`:** often `runAsNonRoot: true` in the draft. podinfo's image runs as the user `app`,
  a name rather than a number, so Kubernetes cannot verify that it is not root and refuses to start the container.
- **The dry run prints a word other than `created`:** the objects already exist, because the release `web` is still
  installed. Run `helm uninstall web`, then the dry run again.
- **`error: no objects passed to apply`:** `helm template` failed, so kubectl got no YAML. The error above it says why.
- **`FAILED: the kind cluster agent-lab is not answering` from `fix.sh`, or kubectl says the connection was refused:** run
  `../01-lab-setup/check.sh`, and `./setup.sh` there if the cluster is gone.
- **`fix.sh` prints `(no changes: the agent changed nothing in chart/)`, or the same error survives two runs:** the
  agent is stuck. Fix `chart/` yourself, or try a larger model: `MODEL=qwen2.5-coder:7b ./fix.sh`.
- **`kubeconform: command not found`:** install it from [../README.md](../README.md#what-you-need).
- **`Errors:` above 0 after `make validate`:** the line above the summary says why. `could not find schema for
  Deployment`: 1.37.0 has no such `apiVersion`, such as `extensions/v1beta1`. A failed download: no internet.
