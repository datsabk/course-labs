# 03-self-heal: Fix Config Drift with Argo CD Self-Heal and Prune

This lab builds on `01-lab-setup/` and `02-first-app/`. You deliberately introduce config drift by editing the live `demo-web` Deployment with `kubectl`, watch Argo CD mark it `OutOfSync`, and then turn on `selfHeal` and `prune` so Argo CD puts the cluster back to match Git on its own.

## Prerequisites

Complete `01-lab-setup/` and `02-first-app/` so that:

- The `gitops-lab` `kind` cluster, Argo CD, and Gitea are running.
- The `demo-web` Argo CD `Application` exists in the `argocd` namespace.
- `deployment.yaml` in Gitea's `labadmin/apps` repository is set to `replicas: 3` (run `../02-first-app/bump-replicas.sh 3` if it is still at `1`).

## Ports and dummy credentials

All forwarded ports bind to `127.0.0.1` only:

- **Gitea UI and Git HTTP:** port `3000` (`http://127.0.0.1:3000`), dummy login `labadmin` / `labpass123`
- **Argo CD UI:** port `8080` (`https://127.0.0.1:8080`), username `admin`, password from `argocd-initial-admin-secret`
- **In-cluster Git URL (used by `application.yaml`):** `http://gitea-http.gitea.svc.cluster.local:3000/labadmin/apps.git`

## Start the lab

From this folder:

```sh
chmod +x enable-self-heal.sh
./enable-self-heal.sh
```

`enable-self-heal.sh` applies `application.yaml` in this folder, updating `demo-web` to set `spec.syncPolicy.automated.selfHeal: true` and `spec.syncPolicy.automated.prune: true`.

## Check that it worked

Scale the live Deployment behind Argo CD's back:

```sh
kubectl scale deploy/demo-web --replicas=1
kubectl get application demo-web -n argocd
kubectl get pods -l app=demo-web
```

You should see `demo-web` briefly appear as `OutOfSync`, then return to `Synced` and `Healthy` on its own within a few seconds as Argo CD scales `deploy/demo-web` back up to 3 `Running` pods.

You can also inspect the active sync policy at any time:

```sh
kubectl get application demo-web -n argocd -o jsonpath='{.spec.syncPolicy}'
echo
```

## Stop and clean up

To turn `selfHeal` and `prune` back off (returning to the `02-first-app/` policy):

```sh
kubectl apply -f ../02-first-app/application.yaml
```

To remove the `demo-web` `Application` and its managed Deployment and Service:

```sh
kubectl delete -f application.yaml
```
