# WEB-17: Three replicas and a message on the web app

- Type: a change to the Helm chart in `chart/`
- Asked by: the web team

## What we need

1. Run 3 replicas of the web app instead of 2, so that two pods still serve while one restarts.
2. Show the message `Reviewed by a person` in the web app. podinfo, the app's image, reads its message from the
   environment variable `PODINFO_UI_MESSAGE`. Add a setting `uiMessage` with this text to `chart/values.yaml`, and
   pass it to the container as `PODINFO_UI_MESSAGE`. The template reads it from `.Values.uiMessage`: do not type the
   text into the template.

## Acceptance

- `make validate` and `make test` pass. The class `Web17Test` in `tests/test_chart.py` is this ticket's acceptance
  test, written before the work started: it fails until the change is made. Do not change it.
- After the deploy to kind: 3 pods Ready, and podinfo's `/api/info` reports the message.

## Out of scope

The image, the ports, the Service, the probes and the resources stay as they are.
