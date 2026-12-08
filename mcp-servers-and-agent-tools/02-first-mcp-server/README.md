# 02-first-mcp-server: a minimal MCP server in Python, a small agent loop, the MCP Inspector and tests

Lessons: [Build an MCP Server in Python, Step by Step](https://abhishekkothari.in/free-courses/mcp-servers-and-agent-tools/build-an-mcp-server-in-python.html)
and [Test an MCP Server with the MCP Inspector](https://abhishekkothari.in/free-courses/mcp-servers-and-agent-tools/test-an-mcp-server-with-inspector.html)

Your first MCP server, built with the official MCP Python SDK (`mcp` 2.3.0, from `01-lab-setup`). It offers one
harmless tool, one resource and one prompt. `agent.py` is a small host: it starts the server over stdio, gives its
tool to the local model in Ollama and prints every step of the agent loop. `make inspect` opens the server in the
MCP Inspector so you can call the tool by hand, and `make test` runs automated tests that call it without a model.

| File | What it is |
| --- | --- |
| `server.py` | The MCP server `lab-cluster`: the tool `list_nodes` (runs one fixed, read-only `kubectl get nodes` against the `kind-lab` context, and refuses with an error rather than return more than 100 names), the resource `lab://cluster-guide` and the prompt `explain_nodes` |
| `agent.py` | The host and agent loop: starts `server.py` as a child process, lists its tools, attaches the resource, asks the model and runs each tool call it asks for, at most 5 model replies per question |
| `Makefile` | `make inspect` starts the MCP Inspector 2.18.0 (`@modelcontextprotocol/inspector@2.18.0`, through `npx`) on `server.py`; `make test` runs `test_server.py` |
| `test_server.py` | 11 automated tests (Python's `unittest`): 3 schema tests on what `tools/list` shows, and 8 tool tests that call `list_nodes` against a fake `kubectl` with good and bad inputs, failures, a timeout and a 1,000-node cluster |

## What you need

`01-lab-setup` done and passing: run `../01-lab-setup/check.sh` and look for `All checks passed`. That gives you the
cluster `lab`, Ollama with `llama3.2:3b`, and the virtual environment `../.venv` with the MCP SDK. This folder needs
no extra Python packages. For `make inspect` you also need Node.js with `npx` (the Inspector 2.18.0 needs Node
22.23.4 or newer on the 22 line, 24.22.1 or newer on the 24 line, or 26.12.1 or newer) and a web browser. `make test`
needs neither the cluster nor Ollama.

## Ports

- **No port for the server:** `server.py` talks MCP over stdio, the standard input and output of the process that
  `agent.py` (or the Inspector) starts, so it opens no network port at all.
- **Port 11434:** `agent.py` asks the model through Ollama's API on `127.0.0.1:11434`.
- **The Kubernetes API server:** `kubectl` in `server.py` reaches it on 127.0.0.1 at the random port kind chose.
- **Port 6274:** the MCP Inspector's web page, on `127.0.0.1:6274` only, while `make inspect` runs.
- **Port 6275:** the Inspector's sandbox for MCP Apps, also on 127.0.0.1. This server has no apps, but the
  Inspector opens the port anyway.
- `make test` opens no port: the tests talk to the server in memory.

## Start

In this folder, enter the shared virtual environment, then ask a question:

```sh
. ../.venv/bin/activate
python agent.py "Which nodes are in the cluster?"
```

You should see the agent start the server, attach the guide, print the tool call to `list_nodes` and then an
answer that names `lab-control-plane`. The model's arguments and wording vary from run to run, for example:

```
agent: started server.py over stdio; its tools: list_nodes
agent: attached lab://cluster-guide as background
agent: asking llama3.2:3b: Which nodes are in the cluster?
agent: the model asks for a tool call: list_nodes {}
agent: list_nodes returned: {"result": ["lab-control-plane"]}
answer: The cluster has one node: lab-control-plane.
```

The first answer after a pause can take a minute while the model loads into memory.

## Check

See what the server offers, the way a host discovers it, without asking the model anything:

```sh
python agent.py --list
```

You should see the tool `list_nodes` with its description (the function's docstring) and its input schema as JSON,
with `role` as a string `enum` of `all`, `control-plane` and `worker` and `"default": "all"`, then the resource
`lab://cluster-guide` and the prompt `explain_nodes (arguments: audience)`.

Then use the prompt instead of typing a question:

```sh
python agent.py --prompt explain_nodes
```

You should see `agent: prompt explain_nodes gives the question`, the same tool call, and a short explanation of
the node for a new engineer.

## Test by hand: the MCP Inspector

The MCP Inspector is the MCP project's own testing tool. It acts as the host, so you call the tools yourself and
no model is involved:

```sh
make inspect
```

It runs `npx --yes @modelcontextprotocol/inspector@2.18.0 <the venv's python> server.py`. The first run downloads
the Inspector. You should see (trimmed; the token is different every run):

```
Starting MCP inspector...

MCP Inspector Web is up and running at:
 http://127.0.0.1:6274?MCP_INSPECTOR_API_TOKEN=...
...
Opening browser...
```

The page usually opens by itself; if not, open the whole address it printed, token included. Then:

1. The page starts on the **Servers** tab, with a card for your server marked **Standard I/O**. Turn on the switch
   on the card. The status should read **Connected**: the Inspector has started `server.py` as a child process.
2. Open the **Tools** tab. You should see `list_nodes`. Select it to see its description and a form for `role`,
   which offers only `all`, `control-plane` and `worker`.
3. Leave `role` on `all` and press **Execute Tool**. The **Results** panel should show `lab-control-plane`.
4. Open the **Protocol** tab and expand the `tools/call` entry. Under **Response:** you should see the raw result:
   `content` with one text block `lab-control-plane`, `structuredContent` with `{"result": ["lab-control-plane"]}`
   and `"isError": false`.
5. Back on **Tools**, turn on **Edit as JSON**, type `{"role": "master"}` and press **Execute Tool**. You should see
   a red **Tool Error** box whose text starts with `Error executing tool list_nodes: 1 validation error`. The server
   refused the value before kubectl ran.

Press Ctrl+C in the terminal to stop the Inspector; it stops `server.py` with it.

To script a call instead, the Inspector has a command-line mode that prints the result and exits, for example:

```sh
npx --yes @modelcontextprotocol/inspector@2.18.0 --cli python server.py --method tools/call --tool-name list_nodes --tool-arg role=control-plane
```

Run it with `../.venv` active, so that `python` is the venv's Python.

## Test automatically: `make test`

```sh
make test
```

It runs `python -m unittest -v` with the venv's Python. `test_server.py` imports `server.py`, connects to it in
memory with the SDK's `Client(server.mcp)` (no child process and no port) and swaps `subprocess.run` for a fake
`kubectl` that plays back a chosen answer. No model, cluster or network is needed. You should see one `... ok` line
per test, then (the time varies):

```
----------------------------------------------------------------------
Ran 11 tests in 0.412s

OK
```

A failing test prints `FAIL` or `ERROR` with the test's name and what it expected, and the last line reads
`FAILED (failures=1)` or similar. Run the tests after every change to `server.py`.

## Stop

Nothing keeps running: `agent.py` stops the server when it exits (it closes the server's stdin). If you started
`python server.py` by hand, it waits silently for a host; press Ctrl+D to close its stdin and stop it, or Ctrl+C.
Stop `make inspect` with Ctrl+C. The Inspector keeps its own settings in `~/.mcp-inspector`; delete that folder if
you want it gone when you finish the course. Type `deactivate` to leave the virtual environment. Leave the cluster
and Ollama running for the next lessons.

## If it goes wrong

- **`ModuleNotFoundError: No module named 'mcp'`:** the virtual environment is not active. Run
  `. ../.venv/bin/activate` in this folder, or run `../01-lab-setup/setup.sh` if `../.venv` does not exist.
- **`command not found: python`:** same cause. Outside the virtual environment, many systems only have `python3`.
- **`FAILED: no answer from Ollama`:** start the Ollama app, or run `ollama serve` in another terminal, then check
  with `curl http://localhost:11434/api/version`.
- **`FAILED: Ollama answered HTTP 404`:** the model is not pulled. Run `ollama pull llama3.2:3b`.
- **`list_nodes returned: ERROR: ... kubectl could not list the nodes of kind-lab`:** the cluster is not running or
  the context is missing. Start Docker, then run `../01-lab-setup/check.sh`. If you keep your kubeconfig somewhere
  else, set `KUBECONFIG` before running `agent.py`: it passes that variable on to the server.
- **The model answers without calling the tool, or names a node that does not exist:** small models do that
  sometimes. Run the question again. The tool call line shows whether the answer came from the cluster.
- **`agent: no final answer after 5 model replies`:** the model kept calling tools. Run it again; the limit is
  there so that a confused model cannot loop for ever.
- **`make: command not found`:** install make (Xcode command line tools on macOS, `sudo apt install make` on Debian
  or Ubuntu).
- **`npx: command not found`, or an `EBADENGINE` warning:** install Node.js in one of the versions under "What you
  need" and check with `node --version`.
- **`MCP Inspector PORT IS IN USE at http://127.0.0.1:6274`:** another Inspector is still running. Stop it with
  Ctrl+C in its terminal, then run `make inspect` again.
- **The page asks for a token, or every action fails with an authorisation error:** you opened the address without
  its `?MCP_INSPECTOR_API_TOKEN=...` part. Open the whole address `make inspect` printed.
- **The server card shows `Failed` or `Error`:** the Inspector could not start `server.py`. Run `make test`: if the
  tests fail with `ModuleNotFoundError: No module named 'mcp'`, run `../01-lab-setup/setup.sh` to create `../.venv`.
- **`Execute Tool` shows a Tool Error with `kubectl could not list the nodes of kind-lab`:** the cluster is not
  running. Start Docker and run `../01-lab-setup/check.sh`. `make test` still passes, because it uses a fake kubectl.
