# ${{ values.name }}

${{ values.description }}

Created from the **Deployed Service Template (Capstone)** in the local Backstage portal.

## Files

- `app.py` — starter HTTP server (`HOST` defaults to `127.0.0.1`, `PORT` defaults to `8080`) with `/healthz`
- `Dockerfile` — container build pinned to `python:3.13.3-alpine3.21`
- `k8s/deployment.yaml` — Kubernetes `Deployment` (2 replicas, `nginx:1.27.5-alpine` placeholder for local `kind`)
- `k8s/service.yaml` — Kubernetes `ClusterIP` `Service` on port `80`
- `argocd/application.yaml` — Argo CD `Application` with `selfHeal: true`, `prune: true`, and `CreateNamespace=true`
- `catalog-info.yaml` — Backstage `Component` descriptor with `argocd/app-name` annotation

## Local run

`HOST` defaults to `127.0.0.1` so the server listens only on loopback; passing `PORT=8081` avoids colliding with the Argo CD port-forward on `8080`.

```sh
PORT=8081 python3 app.py
curl -sf http://127.0.0.1:8081/healthz
```
