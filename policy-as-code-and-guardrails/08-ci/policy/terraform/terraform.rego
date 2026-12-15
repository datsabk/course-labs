package main

import rego.v1

required_tags := {"owner", "environment"}
approved_sizes := {"small", "medium", "large"}

is_create_or_update(actions) if {
	some action in actions
	action in {"create", "update"}
}

# 1. Require owner and environment tags on created or updated resources
deny contains msg if {
	some rc in input.resource_changes
	rc.type == "null_resource"
	is_create_or_update(rc.change.actions)
	some tag in required_tags
	not rc.change.after.triggers[tag]
	msg := sprintf("%s is missing required tag '%s' (change.after.triggers.%s)", [rc.address, tag, tag])
}

# 2. Block public exposure
deny contains msg if {
	some rc in input.resource_changes
	rc.type == "null_resource"
	is_create_or_update(rc.change.actions)
	rc.change.after.triggers.public_access == "true"
	msg := sprintf("%s must not enable public exposure (public_access = \"true\")", [rc.address])
}

# 3. Allow only approved sizes
deny contains msg if {
	some rc in input.resource_changes
	rc.type == "null_resource"
	is_create_or_update(rc.change.actions)
	size := rc.change.after.triggers.size
	not size in approved_sizes
	msg := sprintf("%s uses unapproved size '%s' (allowed: small, medium, large)", [rc.address, size])
}

# 4. Deny destroys of protected resources (reads change.before because after is null)
deny contains msg if {
	some rc in input.resource_changes
	"delete" in rc.change.actions
	rc.change.before.triggers.protected == "true"
	msg := sprintf("%s is protected and cannot be destroyed", [rc.address])
}
