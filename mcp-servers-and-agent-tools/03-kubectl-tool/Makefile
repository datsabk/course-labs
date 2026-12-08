# Lab 03-kubectl-tool. Run these in this folder:
#   make setup           give the MCP server its own read-only identity: rbac.yaml, a token and a kubeconfig
#   make prove-readonly  try a real delete with the server's kubeconfig and watch the API server refuse it
#   make test            run test_server.py: automated tests with a fake kubectl, no model and no cluster
#   make inspect         open the MCP Inspector on server.py: a web page on 127.0.0.1 port 6274 (Ctrl+C stops it)
#   make clean           delete the read-only account, its role, its bindings and its kubeconfig

# The MCP Inspector, pinned, as in 02-first-mcp-server.
INSPECTOR := @modelcontextprotocol/inspector@2.18.0

# The course's shared virtual environment from 01-lab-setup, or python3 if it does not exist yet.
PYTHON := $(if $(wildcard ../.venv/bin/python),$(abspath ../.venv/bin/python),python3)

# Where setup.sh writes the read-only kubeconfig: outside the repository, never committed.
# Set MCP_KUBECONFIG in your shell to use another path; the scripts and agent.py read the same variable.
MCP_KUBECONFIG ?= $(HOME)/.kube/lab-mcp-reader.yaml
export MCP_KUBECONFIG

.PHONY: setup prove-readonly test inspect clean

setup:
	bash ./setup.sh

prove-readonly:
	bash ./prove-readonly.sh

test:
	$(PYTHON) -m unittest -v

# The server gets KUBECONFIG pointing at the read-only file, as agent.py does, so it acts as mcp-reader.
inspect:
	npx --yes $(INSPECTOR) -e KUBECONFIG=$(MCP_KUBECONFIG) $(PYTHON) server.py

clean:
	kubectl --context kind-lab delete -f rbac.yaml --ignore-not-found
	rm -f $(MCP_KUBECONFIG)
