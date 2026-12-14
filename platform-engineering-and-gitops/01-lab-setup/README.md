# 01-lab-setup: Local GitOps Lab (kind, Argo CD, Gitea)

This lab creates a local `kind` Kubernetes cluster (`gitops-lab`), installs Argo CD (`v3.6.6`), deploys a local Gitea Git server (`gitea/gitea:28.4.0`) inside the cluster, and pushes a starter `apps` repository to it.

## Ports and dummy credentials

All forwarded ports bind to `127.0.0.1` only:

- **Gitea UI and Git HTTP:** port `3000` (`http://127.0.0.1:3000`), dummy login `labadmin` / `labpass123`
- **Argo CD UI:** port `8080` (`https://127.0.0.1:8080`), username `admin`, password from the `argocd-initial-admin-secret` secret
- **In-cluster Git URL (for Argo CD):** `http://gitea-http.gitea.svc.cluster.local:3000/labadmin/apps.git`

## Start the lab

From this folder:

```sh
chmod +x setup.sh teardown.sh
./setup.sh
```

`setup.sh` creates the `gitops-lab` cluster, installs Argo CD and Gitea, creates the dummy `labadmin` user, and pushes `apps-repo/` into `http://127.0.0.1:3000/labadmin/apps.git`. Re-running `setup.sh` is safe: it switches the `kubectl` context back to `kind-gitops-lab`, reuses the existing cluster, and skips pushing `apps-repo/` if the `main` branch already exists, so commits added by later labs are preserved.

Before running any lab script or `kubectl` command, verify your active context is `kind-gitops-lab`:

```sh
kubectl config current-context
```

## Check that it worked

Run:

```sh
kubectl get pods -n argocd
kubectl get pods -n gitea
```

You should see the Argo CD pods (`argocd-server`, `argocd-repo-server`, `argocd-application-controller`, and helper pods) and the `gitea` pod all showing status `Running`.

To open the web UIs, run these in two separate terminals:

```sh
# Terminal 1: Gitea on port 3000
kubectl port-forward --address 127.0.0.1 -n gitea svc/gitea-http 3000:3000

# Terminal 2: Argo CD on port 8080
kubectl port-forward --address 127.0.0.1 -n argocd svc/argocd-server 8080:443
```

Print the initial Argo CD `admin` password:

```sh
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d; echo
```

Open `http://127.0.0.1:3000`, log in with `labadmin` / `labpass123`, and you should see the `apps` repository listed with `deployment.yaml`, `service.yaml`, and `README.md`. Open `https://127.0.0.1:8080`, accept the local self-signed certificate warning, and log in as `admin` to see the empty Argo CD Applications view.

## Stop and clean up

```sh
./teardown.sh
```

This deletes the `gitops-lab` `kind` cluster and everything inside it.
