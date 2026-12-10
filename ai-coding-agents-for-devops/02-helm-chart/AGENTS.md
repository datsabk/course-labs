# Rules for this folder

This folder holds one Helm chart, for the app `web`. The checks live in the `Makefile`.

## Layout
- Write the chart in `chart/`, and only these four files: `chart/Chart.yaml`, `chart/values.yaml`,
  `chart/templates/deployment.yaml` and `chart/templates/service.yaml`.
- No `_helpers.tpl`, `NOTES.txt`, tests, Ingress or Secret.

## Chart rules
- `Chart.yaml`: `apiVersion: v2`, `name: web`, `version: 0.1.0`, and `appVersion` set to the image tag, in quotes.
- Every setting a person may want to change goes in `values.yaml`, with camelCase keys such as `replicaCount`.
  Templates read it from `.Values`; never type the same value into a template as well.
- Name every object `{{ .Release.Name }}`.
- Give every object these two labels, and use the same two as the Deployment's selector, on its pod template and
  as the Service's selector:
  `app.kubernetes.io/name: {{ .Chart.Name }}` and `app.kubernetes.io/instance: {{ .Release.Name }}`.
- Pin the image tag. Never use `latest`.
- The container sets `resources.requests`, `resources.limits`, a liveness probe and a readiness probe.
- Indent YAML with two spaces.

## Checks
- After every change, run the check: the action `run_check` with the target `check`. It runs `helm lint` and
  `helm template`. Fix what it reports. Finish only when it prints PASS.

## Never
- Never edit `Makefile` or this file.
- Never add a Service of type LoadBalancer or NodePort.
