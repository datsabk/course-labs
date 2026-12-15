#!/usr/bin/env bash
set -euo pipefail

# Introduce intentional Kyverno and conftest policy violations for testing CI.
cat <<'EOF' > manifests/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web-api
spec:
  replicas: 1
  selector:
    matchLabels:
      app: web-api
  template:
    metadata:
      labels:
        app: web-api
    spec:
      containers:
        - name: web
          image: nginx:1.28.2-alpine
          securityContext:
            privileged: true
EOF

cat <<'EOF' > terraform/plan.json
{
  "format_version": "1.2",
  "terraform_version": "1.9.8",
  "resource_changes": [
    {
      "address": "null_resource.web_app",
      "type": "null_resource",
      "name": "web_app",
      "change": {
        "actions": ["create"],
        "before": null,
        "after": {
          "triggers": {
            "environment": "staging",
            "public_access": "true",
            "size": "xlarge",
            "protected": "false"
          }
        }
      }
    }
  ]
}
EOF

echo "Introduced policy violations in manifests/deployment.yaml and terraform/plan.json."
echo "Run 'act pull_request -P ubuntu-latest=catthehacker/ubuntu:act-22.04' to test."
