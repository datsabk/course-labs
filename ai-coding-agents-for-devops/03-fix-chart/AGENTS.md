# Rules for this folder

This folder holds one Helm chart, for the app `web`, in `chart/`. Something in it is broken, and your task is to fix
it from the evidence you are given. The checks live in the `Makefile`.

## Layout
- The chart has four files: `chart/Chart.yaml`, `chart/values.yaml`, `chart/templates/deployment.yaml` and
  `chart/templates/service.yaml`. Do not add, rename or delete files.

## Chart rules
- Every setting a person may want to change lives in `values.yaml`. Templates read it from `.Values`; never type
  the same value into a template as well.
- Name every object `{{ .Release.Name }}`.
- Give every object these two labels, and use the same two as the Deployment's selector, on its pod template and as
  the Service's selector:
  `app.kubernetes.io/name: {{ .Chart.Name }}` and `app.kubernetes.io/instance: {{ .Release.Name }}`.
- The container keeps its port named `http`, its resources, a liveness probe and a readiness probe.
- Indent YAML with two spaces.

## Fixing
- Fix the cause the evidence points to, in as few lines as you can. Change nothing else.
- Never delete or weaken a probe, a port, a label or a resource limit to make a check pass.
- After every change, run the check: the action `run_check` with the target `validate`. Finish only when it prints
  PASS.

## Never
- Never edit `Makefile` or this file.
- Never add a Service of type LoadBalancer or NodePort.
