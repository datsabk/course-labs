# ${{ values.name }}

${{ values.description }}

Created from the **Python Service Template** in the local Backstage portal.

## Files

- `app.py` — minimal HTTP server (`HOST` defaults to `127.0.0.1`, `PORT` defaults to `8080`) with `/healthz`
- `Dockerfile` — container build using `python:3.13.3-alpine3.21`
- `k8s/deployment.yaml` — Kubernetes Deployment manifest
- `k8s/service.yaml` — Kubernetes ClusterIP Service manifest
- `catalog-info.yaml` — Backstage Software Catalog descriptor

## Local run

`HOST` defaults to `127.0.0.1` so the server listens only on loopback; passing `PORT=8081` avoids colliding with the Argo CD port-forward on `8080`.

```sh
PORT=8081 python3 app.py
curl -sf http://127.0.0.1:8081/healthz
```
