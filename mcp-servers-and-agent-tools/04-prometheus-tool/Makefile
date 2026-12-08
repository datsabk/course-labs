# Lab 04-prometheus-tool. Run these in this folder:
#   make traffic   start steady traffic to checkout (loadgen.yaml): one request a second, every tenth answered 500
#   make test      run test_server.py: automated tests with a fake Prometheus, no model and no cluster
#   make inspect   open the MCP Inspector on server.py: a web page on 127.0.0.1 port 6274 (Ctrl+C stops it)
#   make break     print the time in UTC, then roll out a broken checkout with ../03-kubectl-tool/break-app.sh
#   make fix       put checkout back with ../03-kubectl-tool/fix-app.sh
#   make clean     stop the traffic: delete everything in loadgen.yaml

# The MCP Inspector, pinned, as in 02-first-mcp-server.
INSPECTOR := @modelcontextprotocol/inspector@2.18.0

# The course's shared virtual environment from 01-lab-setup, or python3 if it does not exist yet.
PYTHON := $(if $(wildcard ../.venv/bin/python),$(abspath ../.venv/bin/python),python3)

.PHONY: traffic test inspect break fix clean

traffic:
	kubectl --context kind-lab apply -f loadgen.yaml
	kubectl --context kind-lab -n loadgen rollout status deployment/loadgen --timeout=120s

test:
	$(PYTHON) -m unittest -v

inspect:
	npx --yes $(INSPECTOR) $(PYTHON) server.py

# The tools speak UTC, so the change is announced in UTC too, with the question to ask about it.
break:
	@at=$$(date -u +%H:%M); echo "change at $$at UTC: checkout gets the bad setting --port=98980"; \
	bash ../03-kubectl-tool/break-app.sh && \
	echo "Now ask: python agent.py --kubectl \"What changed at $$at UTC?\""

fix:
	bash ../03-kubectl-tool/fix-app.sh

clean:
	kubectl --context kind-lab delete -f loadgen.yaml --ignore-not-found
