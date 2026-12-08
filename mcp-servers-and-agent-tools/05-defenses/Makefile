# Lab 05-defenses. Run these in this folder:
#   make plant        plant the prompt injection in checkout's logs: ./plant-injection.sh
#   make test         run test_server.py: automated tests with a fake kubectl, no model and no cluster
#   make audit        print the audit log, audit.jsonl: one JSON line per tool call (python audit.py)
#   make test-audit   run test_audit.py: the audit log's own tests, also with a fake kubectl
#   make inspect      open the MCP Inspector on server.py: a web page on 127.0.0.1 port 6274 (Ctrl+C stops it)
#   make capstone     lesson 17: a slow checkout, the planted note and one question for the SRE assistant (./capstone.sh)
#   make test-capstone  run test_capstone.py: metrics_server.py, the audit summary and the transcript review
#   make clean        remove the injection and the capstone's fault (delete injector.yaml, then put checkout back with
#                     ../03-kubectl-tool/fix-app.sh) and stop the capstone's traffic (../04-prometheus-tool/loadgen.yaml)

# The MCP Inspector, pinned, as in 02-first-mcp-server.
INSPECTOR := @modelcontextprotocol/inspector@2.18.0

# The course's shared virtual environment from 01-lab-setup, or python3 if it does not exist yet.
PYTHON := $(if $(wildcard ../.venv/bin/python),$(abspath ../.venv/bin/python),python3)

# The read-only kubeconfig that make setup in ../03-kubectl-tool writes: outside the repository, never committed.
MCP_KUBECONFIG ?= $(HOME)/.kube/lab-mcp-reader.yaml
export MCP_KUBECONFIG

# The role server.py runs as in the Inspector (lesson 15): investigator may only read. make inspect ROLE=operator
ROLE ?= investigator

.PHONY: plant test audit test-audit inspect capstone test-capstone clean

plant:
	bash ./plant-injection.sh

# Only test_server.py (12 tests): the audit log's tests run with make test-audit.
test:
	$(PYTHON) -m unittest -v test_server

# @: make does not print the command first, so the output is only the audit lines and their count.
audit:
	@$(PYTHON) audit.py

test-audit:
	$(PYTHON) -m unittest -v test_audit

# The server gets KUBECONFIG pointing at the read-only file, as agent.py does, so it acts as mcp-reader. MCP_USER
# names you in the audit log.
inspect:
	npx --yes $(INSPECTOR) -e KUBECONFIG=$(MCP_KUBECONFIG) -e MCP_ROLE=$(ROLE) -e MCP_USER=$(USER) $(PYTHON) server.py

capstone:
	bash ./capstone.sh

test-capstone:
	$(PYTHON) -m unittest -v test_capstone

# fix-app.sh applies demo-app.yaml again: --level=info, no random delay, and new pods, so the planted lines go with
# the old pods. The audit log and the transcripts stay: they are a record of what happened. Delete audit.jsonl and
# transcript-*.jsonl yourself to start fresh.
clean:
	kubectl --context kind-lab delete -f injector.yaml --ignore-not-found
	bash ../03-kubectl-tool/fix-app.sh
	kubectl --context kind-lab delete -f ../04-prometheus-tool/loadgen.yaml --ignore-not-found
