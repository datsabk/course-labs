# The checks for this lab's chart. Run them here (make check, make validate); generate.sh and fix.sh also copy this
# file next to the agent, which runs them with the action run_check and may never edit this file.
# Another folder: make check CHART=reference. .PHONY makes make run each recipe every time.
CHART := chart
RELEASE := web
# The Kubernetes version kubeconform checks against: the kind cluster's (see ../01-lab-setup/kind-config.yaml).
# Change it here to match the cluster you deploy to, as a full version such as 1.36.0.
KUBE_VERSION := 1.37.0

.PHONY: check lint template validate

# check: helm lint passes, then helm template renders the chart (the YAML is not printed).
check: lint
	@helm template $(RELEASE) $(CHART) > /dev/null
	@echo 'PASS: helm lint and helm template both succeeded for $(CHART)/'

# lint: Helm's own checks of Chart.yaml, values.yaml and the templates.
lint:
	@test -f $(CHART)/Chart.yaml || { echo 'FAIL: $(CHART)/Chart.yaml does not exist yet'; exit 1; }
	helm lint $(CHART)

# template: print the plain Kubernetes YAML the chart renders to, without installing anything.
template:
	helm template $(RELEASE) $(CHART)

# validate: everything check does, then kubeconform checks every rendered object against the Kubernetes API schema
# for KUBE_VERSION. -strict rejects fields the schema does not list. It downloads the schemas from GitHub each run.
# check runs first, so kubeconform never gets empty input from a chart that does not render.
validate: check
	helm template $(RELEASE) $(CHART) | kubeconform -strict -summary -kubernetes-version $(KUBE_VERSION)
	@echo 'PASS: kubeconform found every object valid for Kubernetes $(KUBE_VERSION)'
