# Rules for this repository

This repository holds the Helm chart of the web app in `chart/` and the chart's tests in `tests/`. Work arrives as
tickets, such as `TICKET.md`. The checks live in the `Makefile`.

## Layout
- The chart has four files: `chart/Chart.yaml`, `chart/values.yaml`, `chart/templates/deployment.yaml` and
  `chart/templates/service.yaml`. Do not add, rename or delete files.
- `tests/test_chart.py` holds the team's rules and each ticket's acceptance test. A person writes them.

## Chart rules
- Every setting a person may want to change lives in `values.yaml`, with a one-line comment above it. Templates read
  it from `.Values`; never type the same value into a template as well.
- In templates, quote text from values with `| quote`, such as `value: {{ .Values.someText | quote }}`.
- Name every object `{{ .Release.Name }}`.
- Give every object these two labels, and use the same two as the Deployment's selector, on its pod template and as
  the Service's selector: `app.kubernetes.io/name: {{ .Chart.Name }}` and `app.kubernetes.io/instance: {{ .Release.Name }}`.
- The container keeps its port named `http`, its resources, a liveness probe and a readiness probe.
- Indent YAML with two spaces.

## Working on a ticket
- Change only files under `chart/`, and only what the ticket asks for.
- Read a file before you change it.
- After every change, run the checks: the action `run_check` with the target `validate`, then with the target `test`.
  Finish only when both pass, and say which files and lines you changed.

## Never
- Never edit the tests, the `Makefile` or this file. If a test looks wrong, say so in your summary instead.
- Never change the image tag, add a Service of type LoadBalancer or NodePort, or remove a probe, a port, a label or
  a resource limit.
- Never run helm install, helm upgrade or kubectl apply: a person deploys after the review.
