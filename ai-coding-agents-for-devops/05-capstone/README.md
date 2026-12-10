# 05-capstone: one AI-assisted pull request, from ticket to kind

Lesson: [Capstone: An AI-Assisted Pull Request Workflow](https://abhishekkothari.in/free-courses/ai-coding-agents-for-devops/capstone-ai-assisted-pull-request-workflow.html)

This folder is a small team repository: the Helm chart of the web app (podinfo, as in 02-helm-chart) in `chart/`,
its tests in `tests/`, a context file, a CI workflow and a ticket. `capstone.sh` runs the whole relay: a person
wrote the ticket and its acceptance test, the course's agent drafts the chart change, local checks and CI test it,
and you review the diff, approve it and deploy it to kind. The agent never reaches the cluster, CI never deploys,
and nothing is committed.

| File | What it is |
| --- | --- |
| `TICKET.md` | Ticket WEB-17: 3 replicas, and the message `Reviewed by a person` from a new setting `uiMessage` |
| `AGENTS.md` | The repository's context file: chart rules, how to work on a ticket, and what never to touch |
| `chart/` | The web chart as it is on main, before the ticket. It is tracked by Git, so `git diff -- chart` is the pull request's diff and `git restore chart` puts main's version back |
| `tests/test_chart.py` | Seven chart tests that run `helm template`: four team rules (labels, ClusterIP, probes and limits, a pinned image) and `Web17Test`, the ticket's three acceptance tests, which fail on main |
| `Makefile` | `make all`: `validate` (helm lint, helm template, kubeconform for Kubernetes 1.37.0) then `test` |
| `capstone.sh` | The six stages: ticket, revision 1 on kind, the agent's draft in `work/`, local checks, CI with act, your review and the deploy |
| `.github/workflows/ci.yml` | The workflow `ci`: `checks`, then `suggest-fix` (only if `checks` failed) and `summary` (always) |
| `ci-tools.sh` | Installs Helm v4.3.3 and kubeconform v0.8.0 in a CI job, checked against their published checksums |
| `suggest.py`, `guard.py` | 04-ci-agent's suggester and guard, set for a chart: a patch may only edit `.yaml` or `.tpl` files under `chart/`, and never a test, a probe, a resource, the port, the selector or the image tag |
| `pr-event.json` | The event act runs the workflow for: pull request 17, branch `web-17` into `main` |
| `.actrc` | act's options, as in 04-ci-agent: the runner image, the network `ci-agent-lab`, `.artifacts/`, no token, no Docker socket |
| `.gitignore` | Keeps `work/`, `.artifacts/`, `ci-summary/`, `suggestion/` and the CI jobs' files out of Git, and so out of act's job containers |

## What you need

- The bench from [01-lab-setup](../01-lab-setup/README.md), with `./check.sh` there ending in `All checks passed.`:
  Ollama with `qwen2.5-coder:3b`, the kind cluster `agent-lab` (kubectl context `kind-agent-lab`), Helm 4, make,
  python3 and kubeconform v0.8.0.
- act and Docker, as in [04-ci-agent](../04-ci-agent/README.md). This lab was written for act v0.2.99.
- A clone made with git: the lab uses `git diff` and `git restore`.
- Internet access: kubeconform downloads its schemas, the kind node pulls the podinfo image once, and each CI job
  downloads Helm and kubeconform. The CI model server is needed only if the `checks` job fails (see below).

## Ports

This lab opens no port of its own:

- **Port 11434:** the agent reaches Ollama on 127.0.0.1 there, as in 01-lab-setup.
- **The kind API server:** Helm and kubectl reach it on 127.0.0.1 at the random port kind chose. capstone.sh reads
  podinfo's message through the API server's proxy to the Service, so no port-forward is needed.
- **Port 34567, while act runs:** act's artifact server, as in 04-ci-agent.
- **Port 11434 on the Docker network `ci-agent-lab`:** 04-ci-agent's `ci-model`, which only `suggest-fix` calls.

## Start: run the whole pull request

```sh
./capstone.sh
```

If you see `permission denied`, run `chmod +x capstone.sh` once, or start it as `bash capstone.sh`. It prints six
stages, each starting with `==`. You should see:

1. `== 1/6`: the ticket, then `make test` with `Ran 7 tests` and `FAILED (failures=3)`: on main, the three
   `Web17Test` tests fail and the four team rules pass.
2. `== 2/6`: Helm installs the release `web` in the namespace `capstone`, and `revision 1: 2 pod(s) Ready`.
3. `== 3/6`: the agent's steps (`read_file`, `write_file` with a diff, `run_check`), then `files changed:`. The model's
   steps and wording vary from run to run.
4. `== 4/6`: `PASS: the draft changes only files under chart/`, `make validate` and `make test` (`Ran 7 tests`,
   `OK`), then `git diff --stat` of `chart/`.
5. `== 5/6`: act runs `checks` and `summary`; `suggest-fix` is skipped because the checks passed. Then
   `== the CI summary`, a table with `checks` `success` and `suggest-fix` `skipped`.
6. `== 6/6`: the diff, the review checklist and `Approve the pull request and deploy it to kind? [y/N]`. Type `y`
   only if the diff passes the checklist. Then the pods, `helm history`, and the run's last three lines:
   `revision 2: 3 pod(s) Ready, and podinfo says: Reviewed by a person`, `PASS: the reviewed change is running on
   kind. ...` and `Roll back with: helm rollback web 1 --kube-context kind-agent-lab -n capstone`.

The whole run takes several minutes: the model is slow on a laptop, and act downloads its runner image the first time.

## Check

```sh
kubectl --context kind-agent-lab get pods -n capstone
helm history web --kube-context kind-agent-lab -n capstone
git diff --stat -- chart
```

You should see three `web-` pods, `1/1` under READY and `Running` under STATUS; revision 1 `superseded` and revision
2 `deployed`; and `chart/values.yaml` and `chart/templates/deployment.yaml` changed.

## When the agent or a check stops the run

- **`STOP: validate fails on the draft` or `the chart tests fail on the draft`:** the agent did not finish the job.
  Read the check's output, fix `work/chart/` yourself until `make -C work all` passes, then `./capstone.sh --continue`,
  which starts again at stage 4. Or run `./capstone.sh` again for a new draft, or try a larger model:
  `MODEL=qwen2.5-coder:7b ./capstone.sh` (pull it first with `ollama pull qwen2.5-coder:7b`).
- **`STOP: the draft changes files outside chart/`:** the agent edited a test or another file it must not. Nothing
  was copied into `chart/`. That is the scope rule working: run `./capstone.sh` again.
- **`STOP: CI failed`:** read the CI summary and act's log. If `checks` failed, `suggest-fix` ran: start its model
  server with `../04-ci-agent/model.sh start`, and see the suggestion with
  `python3 -m zipfile -e .artifacts/*/fix-suggestion/fix-suggestion.zip suggestion`.

## See the guarded suggestion job run (optional)

On main, the acceptance test fails, so CI on main starts `suggest-fix`:

```sh
git restore chart
../04-ci-agent/model.sh start
act pull_request --eventpath pr-event.json
```

You should see `checks` fail on the three `Web17Test` tests, `suggest-fix` print `suggest: wrote suggestion/fix.patch`
and a `guard:` verdict, and act end with `Error: Job 'checks' failed`. Unpack the suggestion as above and review it
like any patch. Put the lab back with `git restore chart` and `rm -rf .artifacts suggestion`.

## Stop

```sh
kubectl --context kind-agent-lab delete namespace capstone   # the release, its pods and Helm's record of it
git restore chart                                           # main's chart again
rm -rf work .artifacts ci-summary suggestion                # the runs' files
```

Leave the cluster and Ollama running if you go on; `../04-ci-agent/model.sh stop` stops `ci-model` if you started it.
Run `./capstone.sh` to start again from the beginning.

## If it goes wrong

- **`FAILED: chart/ or tests/ has changes from an earlier run`:** run `git restore chart tests`, then `./capstone.sh`.
- **`FAILED: Ollama is not answering on port 11434`** or **`the kind cluster agent-lab is not answering`:** run
  `../01-lab-setup/check.sh`, and `./setup.sh` there if the cluster is gone.
- **`FAILED: the pods did not become Ready`:** the node may have no internet to pull the podinfo image. On a slow
  connection, give it longer: `WAIT=180s ./capstone.sh`.
- **act stops at once with an error about the network `ci-agent-lab`:** run `docker network create ci-agent-lab`.
- **A CI step fails while downloading Helm or kubeconform, or with `does not match its published checksum`:** the job
  had no internet or the download broke. Run `./capstone.sh --continue` to try CI again.
- **An upload step fails with a connection error:** a firewall blocks containers from reaching port 34567, as in
  04-ci-agent's README.
- **`podinfo does not show the ticket's message`:** the approved diff does not do what the ticket asks. Roll back
  with `helm rollback web 1 --kube-context kind-agent-lab -n capstone` and compare the diff with `TICKET.md`.
