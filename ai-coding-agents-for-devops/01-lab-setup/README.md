# 01-lab-setup: the bench for every later lab

Lesson: [Coding Agent Lab Setup: Ollama, kind and Helm](https://abhishekkothari.in/free-courses/ai-coding-agents-for-devops/coding-agent-lab-setup.html)

One script sets up the practice bench on your laptop: a small coding model served by Ollama, a throwaway kind
cluster named `agent-lab`, and the course's own agent script, `agent.py`. It checks each piece and prints the
version of every tool, so a problem shows up here and not halfway through a later lab.

| File | What it is |
| --- | --- |
| `setup.sh` | The setup: checks the tools, creates or reuses the cluster, pulls the model, makes `work/`, then runs `check.sh`. Safe to run again |
| `check.sh` | The checks alone: tool versions, a `Ready` node, a one-line reply from the model and the agent's self-test. Changes nothing |
| `reset.sh` | Deletes the cluster and `work/`, then runs `setup.sh` again: a clean bench in one command. Keeps the model |
| `kind-config.yaml` | The cluster: one node, `kindest/node:v1.37.0` pinned by digest, API server on 127.0.0.1 |
| `agent.py` | The course's small coding agent: asks the model for one action at a time and carries it out (Python standard library only). Later labs run it as `python3 ../01-lab-setup/agent.py` |
| `walls.py` | What the agent may touch: one folder, no Makefiles, `AGENTS.md` or hidden files, only `make` with an allowed target, no kubeconfig. Its self-test proves each wall |
| `practice/` | A tiny task for the agent: `deployment.yaml` (one replica), `AGENTS.md` (the folder's rules) and a `Makefile` with a `check` target |
| `.gitignore` | Keeps `work/`, the agent's copy of `practice/`, out of Git |

## What you need

The tools in [the course labs README](../README.md#what-you-need), with Docker running and at least 4 GB of memory
for it. This lab was written for kind v0.33.0 (its default node image runs Kubernetes v1.37.0, so use kubectl 1.36,
1.37 or 1.38), Helm 4.3, kubeconform v0.8.0, Ollama 0.40 and Python 3.10 or newer. `check.sh` prints a warning,
not an error, when kind, kubectl or Helm is another version. The first run downloads the kind node image and the
model `qwen2.5-coder:3b`, a coding model of about 2 GB.

## Ports

Everything listens on 127.0.0.1, so only your own machine can reach it:

- **Port 11434:** Ollama's API. Ollama binds 127.0.0.1 port 11434 by default; `agent.py` talks to it there.
- **The Kubernetes API server:** kind publishes it on 127.0.0.1 at a random free port. `kubectl cluster-info
  --context kind-agent-lab` shows it.

No other port is opened. The agent script opens none: it only calls Ollama.

## Start

Start Ollama first (open the Ollama app, or run `ollama serve` in another terminal). Then, in this folder:

```sh
./setup.sh
```

If you see `permission denied`, the files lost their execute bit on the way to you: run
`chmod +x setup.sh check.sh reset.sh` once, or start it as `bash setup.sh`. To use a larger, better coding model
if you have 16 GB of memory, run `MODEL=qwen2.5-coder:7b ./setup.sh` (about 5 GB), and `export MODEL=qwen2.5-coder:7b`
in every shell where you run the labs.

The first run takes several minutes, mostly downloads. You should see four stages, each starting with `==`
(trimmed here; kind also prints small icons):

```
== 1/4 tools
found docker (running), kind, kubectl, helm, kubeconform, ollama, python3, make and curl

== 2/4 kind cluster agent-lab
Creating cluster "agent-lab" ...
 ✓ Ensuring node image (kindest/node:v1.37.0)
 ...
Set kubectl context to "kind-agent-lab"
Switched to context "kind-agent-lab".

== 3/4 local model qwen2.5-coder:3b
pulling manifest
...
success

== 4/4 practice folder
work/ created: a fresh copy of practice/ for the agent to edit
```

Then `check.sh` runs; its output is in the next section. The last line should be `All checks passed.`

## Check

Run the checks on their own whenever you come back to the course, for example after a reboot:

```sh
./check.sh
```

You should see this (your Docker version, node age, timing and the model's wording differ):

```
== check 1/4: tool versions
docker       29.1.3
kind         v0.33.0
kubectl      v1.37.0
helm         v4.3.3
kubeconform  v0.8.0
== check 2/4: kind node
NAME                      STATUS   ROLES           AGE   VERSION
agent-lab-control-plane   Ready    control-plane   3m    v1.37.0
== check 3/4: local model
ollama 0.40.21 at http://127.0.0.1:11434
qwen2.5-coder:3b replied in 6 s: The lab model is ready.
== check 4/4: agent script
  ok    writes a file inside the folder
  ok    refuses a path outside the folder
  ok    refuses to read outside the folder
  ok    refuses to edit the Makefile
  ok    refuses a check that is not allowed
  ok    runs make check with no kubeconfig
agent self-test: 6 of 6 guard checks passed
All checks passed. Reset the lab any time with ./reset.sh
```

A `warning:` line under the versions means the lab may behave slightly differently; a `FAILED:` line names the
piece to fix.

## Run the agent

The agent works in `work/` only. First see the check fail, then give the agent the task:

```sh
make -C work check
python3 agent.py --dir work "Change replicas from 1 to 2 in deployment.yaml, then run the check."
```

The first command prints `FAIL: spec.replicas is not 2` and an error from make. The agent then prints one block per
step: the action, the model's reason (`why:`), the diff of every file it writes, and the check's result. You should
see a step `run_check check` whose output says `PASS`, then `finish` with a summary and `files changed:
deployment.yaml`. The model's steps and wording vary from run to run. Review the change yourself:

```sh
diff -u practice/deployment.yaml work/deployment.yaml
```

Add `--ask` to approve or refuse every write before it happens. If the agent stops with `repeated the same action
3 times` or after 15 steps, that is the loop going wrong: run `./reset.sh` or `rm -rf work && cp -R practice work`,
and try again or make the change yourself.

## Reset

```sh
./reset.sh
```

It deletes the cluster and `work/`, prints `Deleting cluster "agent-lab" ...`, and runs `setup.sh` again, so you
should see the same four stages and `All checks passed.` at the end. The model is not downloaded again.

## Stop

Leave the cluster and Ollama running while you work through the course. Ollama unloads the model from memory after
5 minutes without requests, so you need not stop it. When you have finished the course, remove everything:

```sh
kind delete cluster --name agent-lab   # the cluster
ollama rm qwen2.5-coder:3b             # the model (about 2 GB)
rm -rf work                            # the agent's working copy
```

`kind delete cluster` also removes the `kind-agent-lab` context from your kubeconfig.

## If it goes wrong

- **`FAILED: <tool> is not installed`:** install it from the links in [../README.md](../README.md#what-you-need),
  open a new terminal so it is on your `PATH`, and run `./setup.sh` again.
- **`FAILED: Docker is installed but not running`:** start Docker Desktop (macOS, Windows) or the Docker service
  (Linux), check with `docker info`, and run `./setup.sh` again.
- **`FAILED: kind could not create the cluster`:** Docker is usually short of memory. Give it at least 4 GB, run
  `kind delete cluster --name agent-lab`, then `./setup.sh` again.
- **`FAILED: Ollama is not answering on port 11434`:** start the Ollama app, or run `ollama serve` in another
  terminal, and check with `curl http://127.0.0.1:11434/api/version`.
- **Check 3 is slow or times out:** the first answer after a pause waits while the model loads into memory. Close
  other heavy programs and run `./check.sh` again.
- **`model: Ollama answered HTTP …` with an error about the model:** the model is not pulled, or `MODEL` names
  another one. Run `ollama pull qwen2.5-coder:3b` (or your `MODEL`), then `./check.sh`.
- **After a reboot, check 2 fails:** start Docker; if `docker ps -a` shows `agent-lab-control-plane` stopped, run
  `docker start agent-lab-control-plane`, then `./check.sh`. If it still fails, run `./reset.sh`.
