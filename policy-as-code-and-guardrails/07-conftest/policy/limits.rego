package main

import rego.v1

deny contains msg if {
	input.kind == "Deployment"
	some container in input.spec.template.spec.containers
	not container.resources.limits
	msg := sprintf("Container '%s' must set resource limits (spec.template.spec.containers[].resources.limits)", [container.name])
}
