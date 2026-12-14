# 06-backstage: Local Backstage Developer Portal

This lab scaffolds and starts a local Backstage developer portal (`@backstage/create-app@0.9.4`, Backstage `v1.57.x` release line) on your laptop so you can explore the Software Catalog, Software Templates, and plugin tabs with zero cloud accounts.

## Prerequisites

- Node.js 24 (`^24.15.0`) or Node.js 26 (`^26.13.0`) — check with `node -v`
- Yarn (Node.js 24 bundles Corepack, while Node.js 25+ does not; on Node.js 26 run `npm install -g corepack && corepack enable`; `start.sh` enables Corepack automatically if it is installed)
- `curl` and `git` for verifying endpoints and registering `catalog-info.yaml`
- For registering your lab app (`register.sh`): the `gitops-lab` cluster from `01-lab-setup` with Gitea port-forwarded to `127.0.0.1:3000`

## Ports and login

All listeners bind to `127.0.0.1` only so they do not conflict with Gitea (port `3000`) or Argo CD (port `8080`) from `01-lab-setup`:

- **Backstage frontend UI:** port `3001` (`http://127.0.0.1:3001`)
- **Backstage backend API:** port `7007` (`http://127.0.0.1:7007`)
- **Gitea Git server (from `01-lab-setup`):** port `3000` (`http://127.0.0.1:3000`), dummy login `labadmin` / `labpass123`
- **Login:** click **Enter** under **Guest** (development-only guest auth provider)

## Start the lab

From this folder:

```sh
chmod +x start.sh stop.sh register.sh
./start.sh
```

On the first run, `start.sh` runs `npx --yes @backstage/create-app@0.9.4` to create `./app/` (this takes a few minutes while Yarn installs packages), copies `app-config.local.yaml` into `./app/app-config.local.yaml`, and starts both the frontend on port `3001` and the backend on port `7007`. Logs are written to `backstage.log` and the process ID is saved in `backstage.pid`.

## Check that it worked

Run:

```sh
curl -sf http://127.0.0.1:7007/.backstage/health/v1/readiness
```

This returns `{"status":"ok"}` when the backend is ready. Then open `http://127.0.0.1:3001` in your browser and click **Enter** under **Guest**.

You should see the Backstage Software Catalog page (`http://127.0.0.1:3001/catalog`) listing the built-in example component (`example-website`) along with its owner (`guests`), type, lifecycle, and links. Click **Create** in the left sidebar to see the example Software Template, and click **Docs** to see TechDocs.

## Register the lab app in the catalog

With Gitea forwarded on port `3000` (`kubectl port-forward --address 127.0.0.1 -n gitea svc/gitea-http 3000:3000`) and Backstage running, run:

```sh
./register.sh web
```

This pushes `catalog-info.yaml` (defining the `storefront` System, `web-http-api` API, and `web` Component) to `http://127.0.0.1:3000/labadmin/apps` and calls Backstage's catalog API (`POST /api/catalog/locations`) using the local-only dummy token in `app-config.local.yaml` (`lab-local-catalog-token`).

Open `http://127.0.0.1:3001/catalog/default/component/web` in your browser. You should see the `web` component with owner `guests`, lifecycle `experimental`, system `storefront`, provided API `web-http-api`, and links to the source repository and README on the local Git server.

## Stop and clean up

```sh
./stop.sh
```

This stops the Backstage frontend and backend processes started by `start.sh`. To remove the generated app folder as well:

```sh
rm -rf app backstage.log backstage.pid
```
