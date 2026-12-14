# 04-waves: Ordered Deploys with Argo CD Sync Waves and Hooks

This lab builds on `01-lab-setup/`. It pushes a three-wave application into a `waves/` folder inside Gitea's `labadmin/apps` repository and creates a `waves-demo` Argo CD `Application` that deploys a `ConfigMap` (wave `0`), a database migration `Job` hook (wave `1`), and an application `Deployment` and `Service` (wave `2`) in strict order.

Because the `demo-web` `Application` from earlier labs watches `path: .` without recursion, adding the `waves/` folder leaves `demo-web` untouched.

## Prerequisites

Complete `01-lab-setup/` so that the `gitops-lab` `kind` cluster, Argo CD, and Gitea are running.

## Ports and dummy credentials

All forwarded ports bind to `127.0.0.1` only:

- **Gitea UI and Git HTTP:** port `3000` (`http://127.0.0.1:3000`), dummy login `labadmin` / `labpass123`
- **Argo CD UI:** port `8080` (`https://127.0.0.1:8080`), username `admin`, password from `argocd-initial-admin-secret`
- **In-cluster Git URL (used by `application.yaml`):** `http://gitea-http.gitea.svc.cluster.local:3000/labadmin/apps.git`

## Start the lab

From this folder:

```sh
chmod +x deploy.sh
./deploy.sh
```

`deploy.sh` pushes `manifests/*.yaml` into `waves/` in Gitea and applies `application.yaml` to create the `waves-demo` `Application`.

## Check that it worked

Open the Argo CD UI at `https://127.0.0.1:8080`, click `waves-demo`, and watch the resource tree sync in order:

1. Wave `0`: `ConfigMap/waves-app-config` syncs first.
2. Wave `1`: `Job/db-migrate` runs next (it sleeps for 8 seconds so you can watch it progress).
3. Wave `2`: `Deployment/waves-app` and `Service/waves-app` sync last, only after the Job finishes.

Run:

```sh
kubectl get application waves-demo -n argocd
kubectl get jobs
kubectl get pods -l app=waves-app
```

You should see `waves-demo` report `Synced` and `Healthy`, `kubectl get jobs` show `db-migrate` with `STATUS` `Complete` (kept in place by `hook-delete-policy: BeforeHookCreation`), and the `waves-app` pod `Running`.

## Stop and clean up

Remove the `waves-demo` `Application` and its managed resources:

```sh
kubectl delete -f application.yaml
kubectl delete job db-migrate --ignore-not-found
```
