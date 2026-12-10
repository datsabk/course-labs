# The checks of the capstone repository, as you and the agent run them. Run them in this folder: make all
# capstone.sh copies this file next to the agent, which may run validate and test but never edit this file, and runs
# them on the agent's copy with make -C work all. The CI workflow runs the same commands without make, which its
# runner image does not list.
# .PHONY makes make run each recipe every time.
CHART := chart
RELEASE := web
# The Kubernetes version kubeconform checks against: the kind cluster's (see ../01-lab-setup/kind-config.yaml).
KUBE_VERSION := 1.37.0

.PHONY: all check lint template validate test

# all: every check, in the order the CI job runs them.
all: validate test

# check: helm lint passes, then helm template renders the chart (the YAML is not printed).
check: lint
	@helm template $(RELEASE) $(CHART) > /dev/null
	@echo 'PASS: helm lint and helm template both succeeded for $(CHART)/'

# lint: Helm's own checks of Chart.yaml, values.yaml and the templates.
lint:
	helm lint $(CHART)

# template: print the plain Kubernetes YAML the chart renders to, without installing anything.
template:
	helm template $(RELEASE) $(CHART)

# validate: everything check does, then kubeconform checks every rendered object against the Kubernetes API schema
# for KUBE_VERSION. -strict rejects fields the schema does not list. It downloads the schemas from GitHub each run.
validate: check
	helm template $(RELEASE) $(CHART) | kubeconform -strict -summary -kubernetes-version $(KUBE_VERSION)
	@echo 'PASS: kubeconform found every object valid for Kubernetes $(KUBE_VERSION)'

# test: the chart tests in tests/: the team's rules and the acceptance test of TICKET.md. They call helm template.
# PYTHONDONTWRITEBYTECODE=1 keeps Python from leaving __pycache__ folders in tests/.
test:
	PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -t . -v
	@echo 'PASS: every chart test passed'
