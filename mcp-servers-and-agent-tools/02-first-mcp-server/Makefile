# Lab 02-first-mcp-server. Run these in this folder:
#   make inspect   open the MCP Inspector on server.py: a web page on 127.0.0.1 port 6274 (Ctrl+C stops it)
#   make test      run test_server.py: automated tests that need no model, no cluster and no network

# The MCP Inspector, pinned. npx downloads it on the first run and caches it.
INSPECTOR := @modelcontextprotocol/inspector@2.18.0

# The course's shared virtual environment from 01-lab-setup, or python3 if it does not exist yet.
PYTHON := $(if $(wildcard ../.venv/bin/python),$(abspath ../.venv/bin/python),python3)

# The Inspector starts server.py with only a few environment variables (HOME, PATH and so on), so kubectl finds
# ~/.kube/config. If you keep your kubeconfig elsewhere and set KUBECONFIG, pass it on to the server.
SERVER_ENV := $(if $(KUBECONFIG),-e KUBECONFIG=$(KUBECONFIG))

.PHONY: inspect test

inspect:
	npx --yes $(INSPECTOR) $(SERVER_ENV) $(PYTHON) server.py

test:
	$(PYTHON) -m unittest -v
