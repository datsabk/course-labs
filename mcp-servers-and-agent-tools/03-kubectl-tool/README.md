# 03-kubectl-tool: a read-only kubectl MCP server, a broken app to investigate, and proof it cannot write

Lesson: [A Read-Only kubectl Tool for AI Agents via MCP](https://abhishekkothari.in/free-courses/mcp-servers-and-agent-tools/read-only-kubectl-mcp-tool.html)

The MCP server in `02-first-mcp-server` used your own admin kubeconfig. This one gets its own identity: a service
account, `mcp-reader`, that may only read pods, pod logs and events in the namespaces `shop` and `monitoring`. Its
four narrow tools let the local model investigate a crashing pod, with output trimmed to fit the model's context.
Then you prove that a delete with the server's credentials fails at the Kubernetes API server, whatever the code does.

| File | What it is |
| --- | --- |
| `rbac.yaml` | Namespace `mcp`, service account `mcp-reader`, ClusterRole `mcp-pod-reader` (`get`, `list`, `watch` on `pods`, `pods/log` and `events`) and a RoleBinding for it in `shop` and in `monitoring` |
| `setup.sh` | `make setup`: applies `rbac.yaml` as you, checks with `kubectl auth can-i --as` what the account may do, then writes a kubeconfig holding a 4-hour token for it |
| `server.py` | The MCP server `lab-kubectl`: `list_pods`, `describe_pod`, `get_recent_events` and `get_pod_logs` (at most 200 lines), every call as the context `lab-mcp-reader` |
| `agent.py` | The host and agent loop: starts `server.py` with the read-only kubeconfig, asks the model and runs its tool calls, at most 8 model replies per question |
| `break-app.sh` | Breaks `checkout` the way a bad release would: `--port=9898` becomes `--port=98980` |
| `fix-app.sh` | Puts `checkout` back by applying `../01-lab-setup/demo-app.yaml` again |
| `prove-readonly.sh` | `make prove-readonly`: plain kubectl with the server's kubeconfig lists pods, then tries a real delete |
| `test_server.py` | `make test`: 13 tests (Python's `unittest`) with a fake kubectl: schemas, commands, bad inputs, trimming, hidden values |
| `Makefile` | `make setup`, `make prove-readonly`, `make test`, `make inspect` (the MCP Inspector 2.18.0) and `make clean` |

## What you need

`01-lab-setup` done and passing: run `../01-lab-setup/check.sh` and look for `All checks passed`. That gives you the
cluster `lab` with the context `kind-lab`, Ollama with `llama3.2:3b`, and `../.venv` with the MCP SDK 2.3.0. No extra
Python packages. `make inspect` also needs Node.js and a browser, as in `02-first-mcp-server`.

## Ports

- **No port for the server:** `server.py` talks MCP over stdio, so it opens no network port.
- **Port 11434:** `agent.py` asks the model through Ollama's API on `127.0.0.1:11434`.
- **The Kubernetes API server:** kubectl reaches it on 127.0.0.1 at the random port kind chose. `setup.sh` copies
  that address from kind's entry in your kubeconfig.
- **Ports 6274 and 6275:** the MCP Inspector, on 127.0.0.1 only, while `make inspect` runs.

## Start

In this folder (if a script says `permission denied`, run `chmod +x *.sh` once):

```sh
make setup
```

You should see three stages (trimmed; your path differs):

```
== 1/3 read-only account mcp-reader
namespace/mcp created
serviceaccount/mcp-reader created
clusterrole.rbac.authorization.k8s.io/mcp-pod-reader created
rolebinding.rbac.authorization.k8s.io/mcp-reader-pod-reader created
rolebinding.rbac.authorization.k8s.io/mcp-reader-pod-reader created

== 2/3 what the API server lets mcp-reader do
yes  list pods -n shop
yes  get pods --subresource=log -n shop
yes  list events -n monitoring
no   delete pods -n shop
no   get secrets -n shop
no   list pods -n kube-system

== 3/3 token and kubeconfig
token for mcp-reader, asked for 4h (the API server may choose another lifetime)
wrote /home/you/.kube/lab-mcp-reader.yaml (context lab-mcp-reader)
the read-only kubeconfig works: as system:serviceaccount:mcp:mcp-reader it lists 2 pods in shop
```

The kubeconfig lives in `~/.kube`, outside the repository, readable only by you. Set `MCP_KUBECONFIG` to put it
elsewhere; the Makefile, the scripts and `agent.py` all read that variable. Run `make setup` again when the token
expires.

## Investigate a crashing pod

Break the app, then ask the agent:

```sh
./break-app.sh
. ../.venv/bin/activate
python agent.py "Why is the checkout pod failing?"
```

`break-app.sh` waits until the new pod crash-loops. You should see two old pods still `Running` and one new pod in
`CrashLoopBackOff` (names and times vary):

```
NAME                        READY   STATUS             RESTARTS     AGE
checkout-7d9c6b5f4-8kq2m    1/1     Running            0            20m
checkout-7d9c6b5f4-tw5xr    1/1     Running            0            20m
checkout-85b7f6c9d8-lp4zn   0/1     CrashLoopBackOff   1 (8s ago)   15s
```

Then the agent's steps. You should see tool calls to `list_pods`, `get_recent_events` and `get_pod_logs` (sometimes
`describe_pod` too), then an answer that names `--port=98980`. Each result is shown cut to 160 characters; the model
gets all of it. For example (trimmed; the order, arguments and wording vary):

```
agent: started server.py over stdio as mcp-reader; its tools: list_pods, describe_pod, get_recent_events, get_pod_logs
agent: asking llama3.2:3b: Why is the checkout pod failing?
agent: the model asks for a tool call: list_pods {"namespace": "shop"}
agent: list_pods returned: {"result": [{"pod": "checkout-7d9c6b5f4-8kq2m", "status": "Running", ...
agent: the model asks for a tool call: get_recent_events {"namespace": "shop"}
agent: get_recent_events returned: {"result": [...
agent: the model asks for a tool call: get_pod_logs {"pod": "checkout-85b7f6c9d8-lp4zn"}
agent: get_pod_logs returned: {"level":"info", ... "msg":"Starting podinfo", ... "port":"98980"} ...
answer: The pod checkout-85b7f6c9d8-lp4zn keeps crashing: its log says "HTTP server crashed" with "listen tcp:
address 98980: invalid port". The setting --port=98980 is the cause; ports only go up to 65535, so it should be 9898.
```

When you are done, repair the app (you should see `Fixed: checkout is back to --port=9898 with two ready pods.`):

```sh
./fix-app.sh
```

## Check

Prove the account cannot write, with no `server.py` involved:

```sh
make prove-readonly
```

You should see (your pod name differs):

```
== 1/2 as mcp-reader, read: list the checkout pods
allowed: mcp-reader can list pods, for example checkout-7d9c6b5f4-8kq2m
== 2/2 as mcp-reader, write: delete that pod
$ kubectl --context lab-mcp-reader -n shop delete pod checkout-7d9c6b5f4-8kq2m --wait=false
Error from server (Forbidden): pods "checkout-7d9c6b5f4-8kq2m" is forbidden: User "system:serviceaccount:mcp:mcp-reader" cannot delete resource "pods" in API group "" in the namespace "shop"
PASSED: the API server refused the delete. This account cannot write, whatever server.py's code does.
```

Run the automated tests (no model, cluster or network needed). You should see 13 lines ending in `... ok`, then
`Ran 13 tests in ...` and `OK`:

```sh
make test
```

`python agent.py --list` prints each tool's description and input schema: `pod` has the Kubernetes name `pattern`
and `"maxLength": 253`, `namespace` is an `enum` of `shop` and `monitoring`, and `tail_lines` runs from 1 to 200.
`make inspect` opens the same server in the MCP Inspector, as in `02-first-mcp-server`.

## Stop

Nothing keeps running: `agent.py` stops the server when it exits. Run `./fix-app.sh` if you broke the app. Keep the
account and its kubeconfig for the next labs. To remove them, run `make clean`, which deletes everything in
`rbac.yaml` (namespace `mcp` included) and the kubeconfig file.

## If it goes wrong

- **`FAILED: no read-only kubeconfig at ...`:** run `make setup` first.
- **A tool returns `ERROR: ... You must be logged in to the server` or `Unauthorized`:** the token expired. Run
  `make setup` again.
- **`FAILED: mcp-reader should get 'no' for: ...`:** another binding gives the account more rights. Find it with
  `kubectl --context kind-lab get rolebindings,clusterrolebindings -A -o wide | grep mcp-reader` and delete it.
- **`FAILED: the lab cluster is not ready` or `context "kind-lab" does not exist`:** start Docker, then run
  `../01-lab-setup/check.sh`. If you set `KUBECONFIG` to the read-only file in your shell, unset it: `setup.sh` and
  the break and fix scripts need your admin context.
- **`FAILED: no checkout pod reached CrashLoopBackOff`:** run `kubectl --context kind-lab -n shop get pods` and wait;
  the image may still be starting. Run `./break-app.sh` again; it is safe to repeat.
- **The model answers without calling a tool, or names a pod that does not exist:** small models do that sometimes.
  Ask again. A wrong pod name comes back as an error that says to call `list_pods`.
- **`agent: no final answer after 8 model replies`:** the model kept calling tools. Ask again.
- **`ModuleNotFoundError: No module named 'mcp'`:** run `. ../.venv/bin/activate`, or `../01-lab-setup/setup.sh`.
