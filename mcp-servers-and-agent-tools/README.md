# Building MCP Servers and Agent Tools: labs

These are the hands-on labs for the free course
[Building MCP Servers and Agent Tools](https://abhishekkothari.in/free-courses/mcp-servers-and-agent-tools/index.html).
You set up a small practice world on your own laptop: a Kubernetes cluster made with kind that runs a demo shop app
and Prometheus, and a local language model served by Ollama. Then you build MCP servers in Python that give an AI
agent narrow, read-only tools for kubectl and Prometheus, test them with the MCP Inspector, attack them with a
planted prompt injection, and defend them with an allow-list, input checks, human approval and an audit log. Each
folder belongs to one or more lessons, and the lesson tells you which folder to open and what to try.

Everything runs locally from open-source tools and an open model. You do not need a cloud account, an API key or any
paid service, and nothing you do here costs money. The cluster is disposable: if you break it, delete it and create
it again.

## What you need

| Tool | Why | Check that it is installed |
| --- | --- | --- |
| A terminal and git | To get the labs and run the commands | `git --version` |
| Docker (Docker Desktop on macOS or Windows, Docker Engine on Linux) | kind runs the cluster's node as a Docker container | `docker --version`, then `docker info` to check the daemon is running |
| kind | Creates and deletes the local cluster named `lab` | `kind --version` |
| kubectl | Talks to the cluster, for you and for the MCP servers | `kubectl version --client` |
| Ollama | Runs the local model that plays the agent, on http://localhost:11434 | `ollama --version` |
| Python 3.10 or newer, with `venv` and `pip` | The MCP servers, the tests and the small agent loop are Python (the official MCP Python SDK needs 3.10 or newer) | `python3 --version` and `python3 -m venv --help` |
| Node.js 22.23.4 or newer on the 22 line, 24.22.1 or newer on the 24 line, or 26.12.1 or newer, with `npx` | Runs the MCP Inspector 2.18.0 in `02-first-mcp-server` | `node --version` and `npx --version` |
| make | Runs the short commands the labs name, such as `make test` | `make --version` |
| curl | To check that Prometheus and Ollama answer | `curl --version` |
| A web browser | Opens the MCP Inspector page | open the address `make inspect` prints |

Install kind from its quick start (https://kind.sigs.k8s.io/docs/user/quick-start/#installation), kubectl from the
Kubernetes docs (https://kubernetes.io/docs/tasks/tools/), Ollama from https://ollama.com/download and Node.js from
https://nodejs.org/. All are free, and package managers such as Homebrew, winget or apt have them. On Windows, run
everything inside WSL 2. On Debian or Ubuntu, `python3 -m venv` needs the `python3-venv` package.

- **Memory:** give Docker at least 4 GB for the cluster and Prometheus, and keep about 4 GB more free for the model
  while it answers. 16 GB of RAM in total is comfortable.
- **Disk:** about 10 GB free: the kind node image, the demo app and Prometheus images, the model the setup script
  pulls (a few GB) and the Python and Node packages.
- **Speed:** a small model on a laptop takes a few seconds per reply, and the first request after a pause is slower
  while the model loads. That is normal.

## Getting the labs

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/mcp-servers-and-agent-tools
ls
```

You should see the numbered lab folders below. You can also browse them on GitHub:
https://github.com/datsabk/course-labs/tree/main/mcp-servers-and-agent-tools

## The lab folders

Do them in order: `01-lab-setup` creates the cluster, the demo app, Prometheus and the model, and every later lab
uses them. Lessons 1 to 8 explain agent tools, the Model Context Protocol and its security model; they need no lab
folder.

| Folder | What you build there | Lessons that use it |
| --- | --- | --- |
| `01-lab-setup/` | A kind cluster named `lab` with a small demo shop app and Prometheus, Ollama with a small model that supports tool calling, and a Python virtual environment with the MCP SDK, each checked by `./setup.sh` | 9. MCP Lab Setup: kind, Prometheus and a Local Model |
| `02-first-mcp-server/` | A minimal MCP server in Python with one tool, `list_nodes`, plus a resource and a prompt, run over stdio by a small agent loop that uses the local model; then the MCP Inspector (`make inspect`) and automated tests that call the tools without a model (`make test`) | 10. Build an MCP Server in Python, Step by Step; 11. Test an MCP Server with the MCP Inspector |
| `03-kubectl-tool/` | A read-only service account and kubeconfig, narrow tools for pods, events and logs with a line limit, a broken checkout app to investigate (`./break-app.sh`), and proof that the API server refuses a delete (`make prove-readonly`) | 12. A Read-Only kubectl Tool for AI Agents via MCP |
| `04-prometheus-tool/` | Instant and range query tools for the Prometheus HTTP API, a metric-list resource, guards on the time range, step, timeout and result size, steady test traffic (`make traffic`), and a question that uses the kubectl and Prometheus tools together (`python agent.py --kubectl`) | 13. A Prometheus Query Tool for AI Agents via MCP |
| `05-defenses/` | A planted instruction in a pod's logs (`./plant-injection.sh`) and an agent that falls for it with `--unsafe`; then a tool allow-list, input validation and human approval in the server, a JSON-lines audit log of every call (`make audit`), and the capstone SRE assistant (`./capstone.sh`) | 14. Prompt Injection Against Agent Tools: A Live Demo; 15. Tool Allow-Lists and Input Validation for MCP; 16. An Audit Log for Every Agent Tool Call; 17. Capstone: A Safe Read-Only SRE Assistant with MCP |

## How the labs work

Every lab folder has its own `README.md`. It says how to start the lab, what you should see when it works, and how to
stop it and clean up. Set up once, then the usual loop for a lab is:

```sh
cd 01-lab-setup
./setup.sh                          # once: cluster, demo app, Prometheus, model and Python environment
kubectl config current-context      # should print kind-lab
kubectl get pods -A                 # the demo app and Prometheus pods should be Running
cd ../02-first-mcp-server           # the folder the lesson names
. ../.venv/bin/activate             # or the environment the lab's README names; type `deactivate` to leave it
pip install -r requirements.txt     # if the lab lists its own packages
```

Then run the script or `make` target the lesson names, and compare what you see with the lab's README. When you
have finished all the labs, delete the cluster:

```sh
kind delete cluster --name lab
```

If a lab uses Docker Compose, its README says so: start it with `docker compose up -d` and stop it and delete its
volumes with `docker compose down -v`.

Some things to know:

- **Check the context.** These labs let a model call tools against a cluster. `kind create cluster` switches kubectl
  to `kind-lab`; if you also use clusters at work, run `kubectl config current-context` before every lab, and never
  point these servers at a cluster that is not your practice one.
- **Read-only by design.** From `03-kubectl-tool` on, the MCP servers use a dedicated service account that can only
  read. The point of the labs is that a mistake or an injected instruction fails at the API server, not just in your
  code.
- **The injection is on purpose.** `05-defenses` plants a malicious line in a pod's logs to show prompt injection.
  The `--unsafe` flag turns the defences off for that demo only; run the agent without it afterwards.
- **Localhost only.** Every published port listens on 127.0.0.1 only. kind publishes the cluster's API server on
  127.0.0.1, and Prometheus on 127.0.0.1:9090 (port 9090, mapped from the node's port 30090), `kubectl port-forward`
  listens on 127.0.0.1 unless you tell it otherwise (do not add `--address 0.0.0.0`), Ollama listens on
  127.0.0.1:11434, and the MCP Inspector opens on 127.0.0.1 ports 6274 and 6275.
- **No real secrets.** No lab needs an API key or a real password. Any key, token or password you see in a lab (for
  example in the audit log's redaction checks) is a dummy value made up for the exercise. Never put real credentials
  in these folders.
- **Answers vary.** A model does not give the same words every time, so your output will not match the lesson's
  exactly. The lab READMEs say what to look for.

## Troubleshooting

- **`kind create cluster` fails:** check that Docker is running with `docker info`. If the cluster already exists,
  run `kind delete cluster --name lab` and run `./setup.sh` again. If it times out, give Docker more memory.
- **`./setup.sh` says port 9090 is taken:** another program, often a Prometheus from another course, uses port 9090.
  Stop it and run `./setup.sh` again: kind needs that port free to publish Prometheus.
- **kubectl talks to the wrong cluster or says "connection refused":** run `kubectl config use-context kind-lab`. If
  the `lab-control-plane` container is not running (check with `docker ps`), delete the cluster and set it up again.
- **`connection refused` on port 11434:** Ollama is not running. Start the Ollama app (or `ollama serve`) and check it
  with `curl http://localhost:11434/api/version`.
- **The agent never calls a tool:** check that the model `./setup.sh` pulled is there with `ollama list`. Small models
  sometimes answer without a tool; run the question again.
- **`ModuleNotFoundError` in Python:** activate the virtual environment and run `pip install -r requirements.txt` in
  the lab folder.
- **`make inspect` fails:** check `node --version` (see the Node.js versions above) and that nothing else uses the
  Inspector's ports, 6274 and 6275.
