#!/usr/bin/env bash
set -euo pipefail

# Restore compliant manifests/deployment.yaml and terraform/plan.json.
cat <<'EOF' > manifests/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web-api
  labels:
    app: web-api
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
          image: docker.io/nginxinc/nginx-unprivileged:1.28-alpine
          securityContext:
            privileged: false
            allowPrivilegeEscalation: false
            runAsNonRoot: true
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              cpu: 100m
              memory: 128Mi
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
            "owner": "platform-team",
            "environment": "staging",
            "public_access": "false",
            "size": "small",
            "protected": "false"
          }
        }
      }
    }
  ]
}
EOF

echo "Restored compliant manifests/deployment.yaml and terraform/plan.json."
echo "Run 'act pull_request -P ubuntu-latest=catthehacker/ubuntu:act-22.04' to verify."
