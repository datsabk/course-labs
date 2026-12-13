# AI-Assisted Incident Response: labs

These are the hands-on labs for the free course
[AI-Assisted Incident Response](https://abhishekkothari.in/free-courses/ai-assisted-incident-response/index.html).
You build a small, safe incident practice ground on your own laptop: a Kubernetes cluster made with kind that runs
a small shop app you can break on purpose, Prometheus and Alertmanager watching it, and a small open model served
locally by Ollama. Then you break the app in known ways, collect the evidence an on-call engineer would look at, let
the local model triage it and check every claim it makes against that evidence, turn firing alerts into short AI
summaries, draft a timeline and a postmortem, and finish with a timed incident drill from alert to fix. Each folder
belongs to one or more lessons, and the lesson tells you which folder to open and what to try.

The model only suggests. In every lab you read the evidence, decide what to do and make the fix yourself.

Everything runs locally from open-source tools and an open model. You do not need a cloud account, an API key or a
paid service, and nothing you do here costs money. The cluster is disposable: if it gets into a state you do not
understand, delete it and create it again.

## What you need

| Tool | Why | Check that it is installed |
| --- | --- | --- |
| A terminal and git | To get the labs and run their scripts | `git --version` |
| Docker (Docker Desktop on macOS or Windows, Docker Engine on Linux) | kind runs the cluster's node as a container | `docker --version`, then `docker info` to check the daemon is running |
| Docker Compose v2 | Runs the small alert summariser service in `04-alerts` | `docker compose version` |
| kind | Creates and deletes the local Kubernetes cluster | `kind version` |
| kubectl | Reads pod status, events and logs, and applies the fixes | `kubectl version --client` |
| Helm 3 or newer | Installs Prometheus and Alertmanager with the lab's values | `helm version` |
| Ollama | Runs the small local model that triages, summarises and drafts | `ollama --version` |
| Python 3.10 or newer | The triage, verify, summariser and drafting scripts are Python | `python3 --version` |
| curl | Checks that the model, Prometheus and Alertmanager answer | `curl --version` |

Install kind from its quick start (https://kind.sigs.k8s.io/docs/user/quick-start/#installation), kubectl from the
Kubernetes docs (https://kubernetes.io/docs/tasks/tools/), Helm from https://helm.sh/docs/intro/install/ and Ollama
from https://ollama.com/download. Docker Desktop includes Docker Compose v2; on Linux, install the
`docker-compose-plugin` package. All are free, and package managers such as Homebrew, winget or apt have them. On
Windows, run everything inside WSL 2.

- **Memory:** give Docker at least 4 GB for the kind node, the shop app and the monitoring, and keep about 4 GB more
  free for the model while it answers. 16 GB of RAM in total is comfortable.
- **Disk:** about 10 GB free: the kind node image, the app and monitoring images, and the small model that
  `01-lab-setup` pulls once (a few GB; its README names it).
- **Speed:** a small model on a laptop takes several seconds to answer, and the first request after a pause is
  slower while the model loads. That is normal, and the capstone lets you measure whether the help was worth it.

## Getting the labs

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/ai-assisted-incident-response
ls
```

You should see the numbered lab folders below. You can also browse them on GitHub:
https://github.com/datsabk/course-labs/tree/main/ai-assisted-incident-response

## The lab folders

The lessons of the first two sections (AI in incidents, and giving a model the right context) need no lab folder.
The labs start with the hands-on sections, and each one builds on the cluster, monitoring and model that
`01-lab-setup` creates.

| Folder | What you build there | Lessons that use it |
| --- | --- | --- |
| `01-lab-setup/` | The practice ground: a `setup.sh` that creates the kind cluster, deploys the small shop app, installs Prometheus and Alertmanager with the lab's values, pulls the small model in Ollama, and checks that the app pods are `Running`, Prometheus answers on its port-forward and the model answers a test prompt | 8. Incident Lab Setup: a Breakable App on kind |
| `02-break-app/` | A `break.sh` with three known faults: a bad environment variable that crashes the app, a memory limit that is too low so the cart pod is OOM-killed, and a wrong image tag that cannot be pulled. You read each fault's status, events and logs by hand with kubectl, then put the app back | 9. Break an App on kind: CrashLoops, OOMKills, Bad Config |
| `03-triage/` | `triage.sh`, which collects pod status, events, logs and recent changes into one evidence bundle, redacts and trims it, and sends it to the local model with a triage prompt that asks for ranked hypotheses with evidence; and `verify.sh`, which lists each claim the model made next to the evidence line it found for it, or `NO EVIDENCE` where the model guessed | 10. Triage Pod Failures with a Local LLM and kubectl; 11. Check the AI Diagnosis: Evidence Before Action |
| `04-alerts/` | Alert rules for error rate, restarts and latency that fire for real when you break the app (`CheckoutHighErrorRate` goes from Pending to Firing), and a small Python webhook receiver for Alertmanager, started with Docker Compose, that adds recent events and metrics, asks the local model for a three-line summary (impact, likely cause, first check) and writes it to `summaries.log` with the raw alert attached | 12. Prometheus Alerts on kind: Rules That Fire for Real; 13. AI Summaries for Prometheus Alerts via a Webhook |
| `05-postmortem/` | `draft.sh`, which gathers the alerts, summaries, commands and notes from the earlier labs into one event list and asks the local model for `timeline.md` and a `postmortem.md` from a template, which you then review for accuracy and for blame | 14. AI Incident Timeline and Postmortem Drafts, Reviewed |
| `06-capstone/` | `drill.sh`, a timed incident drill: it injects a surprise fault, the alert and its AI summary arrive, you triage with the local model, verify, fix and post status updates (`status.sh`), and the script prints your time to detect, to diagnose and to recover, and keeps every result in `results.txt` so you can compare drills with and without AI (`./drill.sh --no-ai`) | 15. Capstone: Run an AI-Assisted Incident from Alert to Fix |

## How the labs work

Every lab folder has its own `README.md`. It says how to start the lab, what you should see when it works, and how
to stop it and clean up. The pattern is the same in every folder:

```sh
cd 02-break-app         # the folder the lesson names
cat README.md           # what to run, what you should see, how to clean up
./break.sh oom          # each lab's scripts are short and safe to read before you run them
```

**The practice ground.** Run `./setup.sh` in `01-lab-setup` once. It leaves the kind cluster, the shop app, the
monitoring and the local model in place for the later labs, and its README shows how to check them again when you
come back, how to reset the app after a fault (`./reset.sh`), and how to delete the cluster
(`kind delete cluster --name incident-lab`) and remove the model when you are done with the course.

**The Docker Compose lab.** `04-alerts` runs its summariser as a Docker Compose service. Start it with
`docker compose up -d summariser` as the lesson says, and stop and clean up with `docker compose down -v` in that
folder. Its README shows how Alertmanager reaches it.

Some things to know:

- **A person decides.** The model reads evidence and suggests; it never changes the cluster. Every fix in these
  labs is a command you choose to run after you have checked the model's claim against a log line, an event or a
  metric.
- **Local only.** Logs, events and alerts go only to the model on your own machine. The labs still redact before
  they send anything, because that is the habit to build for real incidents.
- **Localhost only.** Every published port listens on 127.0.0.1 only: Ollama on 11434, the kind cluster's API
  server, every `kubectl port-forward` a lab asks for (Prometheus, Alertmanager, the shop app) and the summariser's
  port in `04-alerts`.
- **Dummy values only.** No lab needs a real password, token or key. Any password in a lab file is a dummy one, and
  any token, password or email address you see in the shop app's logs is a fake value planted so that you can watch
  the redactor remove it.
- **Answers vary.** A model does not give the same answer twice, so your hypotheses, summaries and drafts will not
  match the lesson's word for word. The evidence decides whether an answer is right, and the lab READMEs say what to
  look for.

## Troubleshooting

- **`Cannot connect to the Docker daemon`:** start Docker Desktop (or `sudo systemctl start docker` on Linux) and
  check with `docker info`.
- **`connection refused` on port 11434:** Ollama is not running. Start it (open the Ollama app, or run `ollama serve`)
  and check it with `curl http://127.0.0.1:11434/api/version`.
- **`The connection to the server ... was refused` from kubectl:** the kind cluster is gone or Docker restarted.
  List clusters with `kind get clusters` and run `./setup.sh` in `01-lab-setup` again.
- **An alert never fires:** alert rules wait for their `for:` duration before they go from Pending to Firing, and
  Prometheus needs a few scrapes first. Give it a few minutes, and check the rule on the Prometheus alerts page.
- **The model's answer is slow, empty or cut off:** check that the model was pulled (`ollama list`), close other
  heavy apps, and run the script again. You do not need to trim the evidence bundle: `03-triage/bundle.py` keeps it
  under 12,000 characters by itself, and `03-triage/README.md` names the settings to change if you want to.
