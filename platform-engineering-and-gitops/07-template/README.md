# 07-template: Backstage Software Template

This lab installs a Backstage software template (`python-service-template`) that creates a new Python HTTP service repository in local Gitea, fills in a reusable skeleton, and registers the service in the Backstage Software Catalog.

## Prerequisites

- The `gitops-lab` cluster from `01-lab-setup` with Gitea port-forwarded to `127.0.0.1:3000`
- The local Backstage portal from `06-backstage` already scaffolded and running (`./start.sh`)
- `git`, `curl`, `python3`, and Yarn (from `06-backstage`)

## Ports and login

All listeners bind to `127.0.0.1` only:

- **Backstage frontend UI:** port `3001` (`http://127.0.0.1:3001`) — sign in as **Guest**
- **Backstage backend API:** port `7007` (`http://127.0.0.1:7007`)
- **Gitea Git server (from `01-lab-setup`):** port `3000` (`http://127.0.0.1:3000`), dummy login `labadmin` / `labpass123`

## Files in this folder

- `template.yaml` — `scaffolder.backstage.io/v1beta3` software template (`parameters`, `steps`, `output`)
- `install-template.sh` — creates the `lab-services` Gitea organization, pushes `template.yaml` and `skeleton/` to Gitea, enables `@backstage/plugin-scaffolder-backend-module-gitea` and `Template` catalog kind in `06-backstage`, restarts Backstage if needed, and registers the template
- `skeleton/app.py` — minimal Python HTTP server (`HOST` defaults to `127.0.0.1`, `PORT` defaults to `8080`) with `/healthz`
- `skeleton/Dockerfile` — container build pinned to `python:3.13.3-alpine3.21`
- `skeleton/k8s/deployment.yaml` — Kubernetes `Deployment` manifest
- `skeleton/k8s/service.yaml` — Kubernetes `ClusterIP` `Service` manifest
- `skeleton/catalog-info.yaml` — Backstage `Component` descriptor for the new service
- `skeleton/README.md` — starter README rendered with the service name and description

## Start and install the template

1. Make sure Gitea is forwarded in a separate terminal:

   ```sh
   kubectl port-forward --address 127.0.0.1 -n gitea svc/gitea-http 3000:3000
   ```

2. From this folder, make the script executable and run it:

   ```sh
   chmod +x install-template.sh
   ./install-template.sh
   ```

3. Open `http://127.0.0.1:3001/create` in your browser and choose **Python Service Template**.

4. Fill in:
   - **Service name:** `orders`
   - **Description:** `Handles customer orders`
   - **Owner:** `guests`
   - **Gitea owner:** `lab-services`

5. Click **Review**, then **Create**.

## Check that it worked

When the three steps (`Fetch and render skeleton`, `Publish repository to Gitea`, `Register in software catalog`) turn green:

- Open `http://127.0.0.1:3000/lab-services/orders`. You should see a new `orders` repository containing `app.py`, `Dockerfile`, `k8s/deployment.yaml`, `k8s/service.yaml`, `catalog-info.yaml`, and `README.md`.
- Open `http://127.0.0.1:3001/catalog/default/component/orders`. You should see the `orders` entry in the Backstage Software Catalog with owner `guests`, lifecycle `experimental`, system `storefront`, and a link to the Gitea repository.

## Stop and clean up

Stop Backstage from `../06-backstage`:

```sh
../06-backstage/stop.sh
```

To remove the generated `orders` repo or `platform-templates` repo, delete them from the Gitea UI under `http://127.0.0.1:3000/lab-services` and `http://127.0.0.1:3000/labadmin`.
