# 03-fix-chart: fix a broken Helm chart with the agent and the checks

Lesson: [Fix a Broken Helm Chart with an Agent and Tests](https://abhishekkothari.in/free-courses/ai-coding-agents-for-devops/fix-a-broken-chart-with-an-agent.html)

`break.sh` breaks a working Helm chart for the web app (podinfo, as in 02-helm-chart) in three ways. `agent-fix.sh`
then runs the checks, hands the agent the output of the first check that fails (the evidence) together with the
brief, and shows the agent's proposed fix as a diff that you accept or reject. It repeats until every check passes and
the pods are `Ready`.

| File | What it is |
| --- | --- |
| `break.sh` | Copies `reference/` to `chart/`, makes three edits to `chart/templates/deployment.yaml`, and deletes the namespace `fix-lab` on the kind cluster so that every run starts empty |
| `agent-fix.sh` | One round per failing check: runs the three checks in order, gives the agent the first failure's output and `brief.txt` in a fresh `work/`, shows the diff and asks `Accept this diff? [y/N]` |
| `reference/` | The working chart, the same as `../02-helm-chart/reference/`: the answer key |
| `brief.txt` | The brief the chart was written from: image, port, probes, replicas, resources and Service |
| `AGENTS.md` | The folder's context file: the chart rules, and how to fix (smallest change, never delete a probe, a port or a label) |
| `Makefile` | `make validate` (helm lint, helm template, then kubeconform), plus `check`, `lint` and `template`, as in 02-helm-chart. The agent may run them but not edit this file |
| `.gitignore` | Keeps `chart/`, `chart.prev/` and `work/`, which the scripts make, out of Git |

## What you need

The bench from [01-lab-setup](../01-lab-setup/README.md), with `./check.sh` there ending in `All checks passed.`:
Ollama with `qwen2.5-coder:3b`, the kind cluster `agent-lab` (kubectl context `kind-agent-lab`), Helm 4, make,
python3 and kubeconform v0.8.0. kubeconform downloads its schemas from GitHub, and the kind node pulls the podinfo
image once, so both need internet access. Both scripts pass `--context kind-agent-lab` (Helm: `--kube-context`) on
every call, so your current kubectl context does not matter.

## Ports

This lab opens no port of its own. Everything stays on 127.0.0.1:

- **Port 11434:** the agent reaches Ollama there, as in 01-lab-setup.
- **The kind API server:** Helm and kubectl reach it on 127.0.0.1 at the random port kind chose.
- **Port 9898 (optional):** the `kubectl port-forward` check below listens on 127.0.0.1 port 9898 while it runs.

## Start: break the chart

```sh
./break.sh
```

If you see `permission denied`, run `chmod +x break.sh agent-fix.sh` once. You should see three stages, each starting
with `==`, and at the end `chart/ is now broken in three places`, `namespace fix-lab is gone; agent-fix.sh creates it
again` and a `Next:` line. If a previous run left the namespace, kubectl also prints a line saying it deleted it.
`FAILED: ... is not the copy of reference/ it expected` means `reference/` was edited: restore it with
`git checkout reference`.

See the first symptom yourself (no cluster needed):

```sh
make validate
```

The lint and template steps pass, then kubeconform prints a line that ends in `missing property 'containerPort'`, the
summary `Valid: 1, Invalid: 1`, and make stops with an error.

## Fix: let the agent propose one diff per failing check

```sh
./agent-fix.sh
```

It needs Ollama and the kind cluster, and prints `namespace/fix-lab created` first. Then each round prints three
stages: `== round N: the checks on chart/` (a `PASS:` line per passing check, then the full output of the first one
that fails and `FAIL:` with its name), `== round N: the agent proposes a fix` (the agent's steps), and
`== round N: review the proposed diff` (the diff of `chart/` against the agent's copy, then `Accept this diff? [y/N]`).

The checks, in order:

1. **validate:** `make validate` on your laptop.
2. **dry-run:** `helm template web chart | kubectl apply --dry-run=server -n fix-lab -f -` on kind.
3. **rollout:** `helm upgrade --install web chart -n fix-lab`, then `kubectl rollout status deployment/web` waits up to
   90 s for every pod to be Ready, and the Service must list the Ready pods as endpoints. When it fails, the evidence
   also holds `kubectl get pods --show-labels` and the namespace's Warning events.

Read each diff, type `y` and Enter to accept it, or anything else to reject it. The model's steps and wording vary
from run to run, but a good run has three rounds with a diff each, one per breakage, and a fourth that ends with
`PASS: all three checks pass (validate, dry-run, rollout), and every pod is Ready.` The waits make the third and
fourth rounds take a minute or two.

What to reject: a diff that types a value such as `9898` into the template instead of reading it from `values.yaml`,
changes the pod labels instead of the selector, deletes a probe, or touches lines the evidence does not point to.

## Check

```sh
make validate
kubectl --context kind-agent-lab get pods -n fix-lab
diff -ru reference chart
```

You should see `PASS: kubeconform found every object valid for Kubernetes 1.37.0`, two pods whose names start with
`web-`, each `1/1` under READY and `Running` under STATUS (a pod from round 3 may show `Terminating` for a few
seconds), and no output from `diff` if the agent's fixes match the answer key exactly. Optional, check that the app answers through the Service. In one terminal:

```sh
kubectl --context kind-agent-lab port-forward -n fix-lab --address 127.0.0.1 service/web 9898:9898
```

In a second terminal, `curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9898/readyz` should print `200`.
Stop the forward with Ctrl+C.

## The three breakages (spoiler)

| Breakage | What break.sh changed | First seen in | The line that fixes it |
| --- | --- | --- | --- |
| A missing port | deleted `containerPort: {{ .Values.containerPort }}` under `- name: http` | validate: kubeconform, `missing property 'containerPort'` | `containerPort: {{ .Values.containerPort }}` |
| A bad selector | the selector's two labels became `app: {{ .Release.Name }}` | dry-run: `` `selector` does not match template `labels` `` | the two `app.kubernetes.io/...` labels under `matchLabels` |
| A wrong probe | readiness `path: /readyz` became `/ready` | rollout: pods `0/1`, `Readiness probe failed: HTTP probe failed with statuscode: 404` | `path: /readyz` |

## Stop

```sh
kubectl --context kind-agent-lab delete namespace fix-lab
rm -rf chart chart.prev work
```

Deleting the namespace removes the release, its pods, the Service and Helm's record of the release. Leave the cluster
and Ollama running for the next labs. Run `./break.sh` to start this lab again from the beginning.

## If it goes wrong

- **`FAILED: Ollama is not answering on port 11434`:** start Ollama, then run `../01-lab-setup/check.sh`.
- **`FAILED: the kind cluster agent-lab is not answering`:** run `../01-lab-setup/check.sh`, and `./setup.sh` there if
  the cluster is gone.
- **`STOP: <check> failed again after the agent's fix`:** the agent's fix did not fix it, or broke the same check
  another way. Read the evidence, fix `chart/` yourself, run `make validate`, then `./agent-fix.sh` for the rest.
- **`STOP: the agent proposed no change`, or the agent stops with `repeated the same action 3 times`:** the agent is
  stuck. Take over, or try a larger model: `MODEL=qwen2.5-coder:7b ./agent-fix.sh` (pull it first with
  `ollama pull qwen2.5-coder:7b`).
- **`rejected: chart/ is unchanged`:** you rejected the diff. Run `./agent-fix.sh` again for a new proposal, or fix the
  line yourself. To undo a diff you accepted, run `rm -rf chart && mv chart.prev chart`.
- **The rollout check fails with `ErrImagePull` or `ImagePullBackOff` in the events:** the node has no internet, or the
  image line changed. On a slow connection, give it longer: `WAIT=180s ./agent-fix.sh`.
- **The dry run says `field is immutable`:** a Deployment from an earlier run still exists in `fix-lab`. A Deployment's
  selector cannot change after it is created. Run `./break.sh` again, which deletes the namespace.
- **`Errors:` above 0 after `make validate`:** kubeconform could not download a schema, usually because there is no
  internet.
