# The practice task's check. The agent runs it with the action run_check "check"; it may never edit this file.
# .PHONY makes make run the recipe every time, even if a file called "check" appears in the folder.
.PHONY: check
check:
	@grep -q '^kind: Deployment$$' deployment.yaml || { echo 'FAIL: deployment.yaml is no longer a Deployment'; exit 1; }
	@grep -q '^  replicas: 2$$' deployment.yaml || { echo 'FAIL: spec.replicas is not 2'; exit 1; }
	@echo 'PASS: deployment.yaml is a Deployment with replicas: 2'
