# 02-first-app: Your First Argo CD Application

This lab creates your first Argo CD `Application` pointing at the local `apps` repository in Gitea (set up in `01-lab-setup/`), watches the first sync complete, and scales `demo-web` from 1 replica to 3 replicas by committing a change to Git.

## Prerequisites

Complete `01-lab-setup/` first so the `gitops-lab` cluster, Argo CD, and Gitea are running, and the `apps` repository is pushed.

## Ports and dummy credentials

All forwarded ports bind to `127.0.0.1` only:

- **Gitea UI and Git HTTP:** port `3000` (`http://127.0.0.1:3000`), dummy login `labadmin` / `labpass123`
- **Argo CD UI:** port `8080` (`https://127.0.0.1:8080`), username `admin`, password from `argocd-initial-admin-secret`
- **In-cluster Git URL (used by `application.yaml`):** `http://gitea-http.gitea.svc.cluster.local:3000/labadmin/apps.git`

## Start the lab

From this folder:

```sh
kubectl apply -f application.yaml
```

Give Argo CD a few seconds to fetch the manifests from Gitea and apply `demo-web`. Then scale the app through Git:

```sh
chmod +x bump-replicas.sh
./bump-replicas.sh 3
```

`bump-replicas.sh` temporarily port-forwards Gitea on `127.0.0.1:3000` if it is not already forwarded, clones `labadmin/apps`, updates `replicas` in `deployment.yaml`, commits the change, and pushes to `main`.

## Check that it worked

Run:

```sh
kubectl get application demo-web -n argocd
kubectl get pods -l app=demo-web
```

Within a few minutes (Argo CD polls Git every 3 minutes by default), you should see `demo-web` showing `Synced` and `Healthy` in both `kubectl` and the Argo CD UI (`https://127.0.0.1:8080`), and `kubectl get pods` showing three `demo-web` pods in status `Running`.

## Stop and clean up

Leave `replicas: 3` in place if you are continuing to `03-self-heal/`, which expects that value in Git. Once you have finished all labs, you can optionally reset the replica count back to `1`:

```sh
./bump-replicas.sh 1
```

Or delete the `Application` (its finalizer also removes the `demo-web` Deployment and Service):

```sh
kubectl delete -f application.yaml
```
