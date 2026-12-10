# AI Coding Agents for DevOps and SRE: labs

These are the hands-on labs for the free course
[AI Coding Agents for DevOps and SRE](https://abhishekkothari.in/free-courses/ai-coding-agents-for-devops/index.html).
You build a small, safe practice bench on your own laptop: a local coding model served by Ollama, a simple
open-source agent script that edits files and runs checks, and a Kubernetes cluster made with kind. Then you let the
agent generate a Helm chart and prove it with `helm lint`, `helm template`, a server-side dry run and kubeconform,
have it fix a chart that is broken on purpose, run a CI workflow locally with act in which the model proposes a fix for
a failing test as a reviewable patch, and finish with a full AI-assisted pull request workflow. Each folder belongs to
one or more lessons, and the lesson tells you which folder to open and what to try.

Everything runs locally from open-source tools and an open model. You do not need a cloud account, a GitHub account,
an API key or a paid coding agent, and nothing you do here costs money. The cluster is disposable: if you or the agent
break it, delete it and create it again. If you already use a commercial coding agent, you can point it at the same
lab folders, but no lab needs one.

## What you need

| Tool | Why | Check that it is installed |
| --- | --- | --- |
| A terminal and git | To get the labs, run the commands and read the agent's diffs | `git --version` |
| Docker (Docker Desktop on macOS or Windows, Docker Engine on Linux) | kind runs the cluster's node as a container, and act runs each CI job in one | `docker --version`, then `docker info` to check the daemon is running |
| kind | Creates and deletes the local Kubernetes cluster | `kind version` |
| kubectl | Talks to the cluster: server-side dry runs, pods and logs | `kubectl version --client` |
| Helm 4 (Helm 3.8 or newer also works) | Lints, renders and installs the charts the agent writes | `helm version` |
| kubeconform | Checks every rendered object against the Kubernetes API schema | `kubeconform -v` |
| Ollama | Runs the small local coding model that drives the agent and the CI fix suggestions | `ollama --version` |
| act | Runs the labs' GitHub Actions workflow on your laptop, with no GitHub account | `act --version` |
| make | Runs the short commands the labs name, such as `make validate` and `make test` | `make --version` |
| Python 3.10 or newer | The agent script and the small service with unit tests are Python | `python3 --version` |
| curl | To check that the local model answers | `curl --version` |

Install kind from its quick start (https://kind.sigs.k8s.io/docs/user/quick-start/#installation), kubectl from the
Kubernetes docs (https://kubernetes.io/docs/tasks/tools/), Helm from https://helm.sh/docs/intro/install/,
kubeconform from https://github.com/yannh/kubeconform, Ollama from https://ollama.com/download and act from
https://nektosact.com/installation/. All are free, and package managers such as Homebrew, winget or apt have them. On
Windows, run everything inside WSL 2.

- **Memory:** give Docker at least 4 GB for the kind node and the act jobs, and keep about 4 GB more free for the model
  while it answers. 16 GB of RAM in total is comfortable. `04-ci-agent` runs its model inside Docker, so give Docker
  about 8 GB there, or stop the kind node while you work in it (its README shows how).
- **Disk:** about 10 GB free: the kind node image, the act runner image, the coding model that `01-lab-setup` pulls
  (`qwen2.5-coder:3b`, about 2 GB) and the Python packages. `04-ci-agent` needs a few GB more: the Ollama image and
  a second copy of the model, inside Docker.
- **Speed:** a small model on a laptop takes a few seconds to answer, and the first request after a pause is slower
  while the model loads. That is normal.

## Getting the labs

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/ai-coding-agents-for-devops
ls
```

You should see the numbered lab folders below. You can also browse them on GitHub:
https://github.com/datsabk/course-labs/tree/main/ai-coding-agents-for-devops

## The lab folders

The lessons of the first two sections (how coding agents work, and working with one) need no lab folder. The labs
start with the hands-on sections, and each one builds on the bench that `01-lab-setup` creates.

| Folder | What you build there | Lessons that use it |
| --- | --- | --- |
| `01-lab-setup/` | The bench: a `setup.sh` that checks every tool, pulls the small coding model `qwen2.5-coder:3b` in Ollama, creates the kind cluster `agent-lab` and runs `check.sh` (tool versions, a `Ready` node, a one-line model reply and the agent script's self-test); the agent script `agent.py` with a practice task; and `reset.sh`, a one-command reset | 9. Coding Agent Lab Setup: Ollama, kind and Helm |
| `02-helm-chart/` | A context file and a prompt for a small web app (podinfo), `generate.sh`, which has the agent draft the Helm chart `chart/` from them, a chart a person wrote from the same brief in `reference/`, the checks that prove it: `helm lint`, `helm template`, `kubectl apply --dry-run=server` and a `make validate` target that runs kubeconform, and `fix.sh`, which feeds the failing checks' output back to the agent and shows its fix as a diff | 10. Generate a Helm Chart with AI, Step by Step; 11. Helm Lint and Template: Validate a Generated Chart; 12. Schema Checks for Helm Charts with kubeconform |
| `03-fix-chart/` | A chart that `break.sh` breaks in three ways (a bad selector, a missing port, a wrong probe), and `agent-fix.sh`, which gives the agent the failing check output and shows each proposed fix as a diff for you to accept or reject | 13. Fix a Broken Helm Chart with an Agent and Tests |
| `04-ci-agent/` | A small error-budget service with unit tests and a workflow with a `test` job and a `suggest-fix` job that you run locally with act, `suggest.py`, which asks the local model for a `fix.patch` with a short explanation, and `model.sh`, which runs that model as the container `ci-model` next to the jobs. `break-test.sh` puts one bug in the service so that a unit test fails, and you apply the model's patch with `git apply`. `guard.py`, the workflow's guard step, drops patches that touch the tests, leave `app/` or grow too big; `break-test.sh --tempt` makes the model try | 14. AI Fix Suggestions in CI: Design the Pipeline; 15. A CI Job Where AI Proposes a Fix for a Failing Test; 16. Guardrails for AI Patches in CI: Limits and Review |
| `05-capstone/` | The whole workflow in one `capstone.sh`: a ticket, the agent's chart change with the context file, local checks (lint, template, kubeconform and tests), CI with act and the guarded suggestion job, your review of the diff, and a final `helm upgrade` on kind | 17. Capstone: An AI-Assisted Pull Request Workflow |

## How the labs work

Every lab folder has its own `README.md`. It says how to start the lab, what you should see when it works, and how
to stop it and clean up. The pattern is the same in every folder:

```sh
cd 02-helm-chart        # the folder the lesson names
cat README.md           # what to run, what you should see, how to clean up
make validate           # most labs wrap their checks in short make targets
```

**The bench.** Run `./setup.sh` in `01-lab-setup` once. It leaves the local model and the kind cluster `agent-lab`
(kubectl context `kind-agent-lab`) running for the later labs, and `./check.sh` there checks them again whenever
you come back. The agent script is `01-lab-setup/agent.py`: later labs run it as `python3 ../01-lab-setup/agent.py
--dir <folder> "<task>"`, and it may only read and write files in that folder and run its `make` checks. Its README
shows how to reset everything with `./reset.sh`, and how to delete the cluster (`kind delete cluster --name
agent-lab`) and remove the model when you are done.

**The CI labs.** `04-ci-agent` and `05-capstone` run their workflow with act, which starts each job in a Docker
container on your laptop. Each CI lab folder has its own `.actrc`, the file act reads for its options, so act runs
the same way everywhere and does not ask you to pick a default runner image there. A job's container cannot reach
the Ollama on your laptop's 127.0.0.1, so `04-ci-agent` runs the model as a container, `ci-model`, on the lab's own
Docker network. `05-capstone` uses the same network, and calls `ci-model` only when its checks fail. Stop and clean up
with the commands in each lab's README.

Some things to know:

- **The agent proposes, you decide.** In every lab the agent works only inside the lab folder, shows what it changed
  as a diff, and never merges, applies to the cluster or pushes anything on its own. Read each diff before you accept
  it, and run the checks again after every change.
- **No cloud credentials.** The labs never use a cloud account, and the agent and the CI suggestion job get no
  secrets and no credentials of any kind; the `.actrc` of `04-ci-agent` and `05-capstone` does not even mount your
  Docker socket into the jobs.
  Keep your own cloud credentials out of the lab shells.
- **Localhost only.** Every published port listens on 127.0.0.1 only: Ollama on 11434, the kind cluster's API server,
  and any `kubectl port-forward` a lab asks for. The CI labs' model container `ci-model` publishes no port at all.
  The one exception: while act runs, its artifact server listens on port 34567 of your laptop's network address, so
  that the job containers can reach it, and accepts only requests that carry a key act makes when it starts.
- **Dummy passwords only.** No lab needs a real password, token or key. Any password or token you see in a lab file is
  a dummy value made up for the exercise.
- **Answers vary.** A model does not write the same code twice, so your chart, diffs and patches will not match the
  lesson's exactly. The checks decide whether a change is good, and the lab READMEs say what to look for.

## Troubleshooting

- **`Cannot connect to the Docker daemon`:** start Docker Desktop (or `sudo systemctl start docker` on Linux) and
  check with `docker info`.
- **`connection refused` on port 11434:** Ollama is not running. Start it (open the Ollama app, or run `ollama serve`)
  and check it with `curl http://127.0.0.1:11434/api/version`.
- **`The connection to the server ... was refused` from kubectl:** the kind cluster is gone or Docker restarted.
  List clusters with `kind get clusters` and run `./setup.sh` in `01-lab-setup` again.
- **The agent repeats the same fix or drifts away from the task:** stop it (Ctrl+C), reset the lab as its README
  says, and take over the fix yourself. Knowing when to stop the agent is part of the course.
- **act jobs fail before any step runs:** Docker is short of memory or disk. Free some space with
  `docker system prune` (it removes stopped containers and unused images) and raise Docker's memory limit.
