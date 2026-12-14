# 05-environments: Multi-Environment GitOps Repo Structure and ApplicationSets

This lab contains a shared Kustomize `base/` for `demo-web`, three environment overlays (`overlays/dev`, `overlays/staging`, and `overlays/prod`), an Argo CD `ApplicationSet` (`applicationset.yaml`), and a helper script (`add-env.sh`) that pushes the overlays and adds a new environment folder to Gitea.

This lab is shared by two lessons:

1. **GitOps repo structure** — render overlays locally with Kustomize.
2. **App of Apps and ApplicationSets** — generate one Argo CD `Application` per environment folder automatically.

## Prerequisites

- `kustomize` v5 installed, or a recent `kubectl` (within one minor version of the lab's Kubernetes `v1.37` cluster), which embeds a compatible `kubectl kustomize` supporting the `labels` field with `includeSelectors` and `includeTemplates`.
- For the ApplicationSet exercise: the kind cluster, Argo CD, and Gitea from `01-lab-setup/` running locally. Argo CD listens on port `8080` (`https://127.0.0.1:8080`) and Gitea listens on port `3000` (`http://127.0.0.1:3000`) on `127.0.0.1` only.
- `git` and `curl` installed for `add-env.sh`.

## Part 1: Render overlays locally

From this folder (`05-environments/`), render the staging and prod manifests:

```sh
kustomize build overlays/staging
kustomize build overlays/prod
```

If you do not have the standalone `kustomize` binary, use the built-in subcommand:

```sh
kubectl kustomize overlays/staging
kubectl kustomize overlays/prod
```

You should see:

- `overlays/dev`: `namespace: dev`, `replicas: 1`, `image: nginx:1.28.3-alpine`, label `env: dev`
- `overlays/staging`: `namespace: staging`, `replicas: 2`, `image: nginx:1.28.3-alpine`, label `env: staging`
- `overlays/prod`: `namespace: prod`, `replicas: 3`, `image: nginx:1.27.5-alpine`, label `env: prod`

The container port, resource requests, and limits stay identical across all three environments because they come from `base/deployment.yaml`.

## Part 2: Generate Applications with an ApplicationSet

Apply the `ApplicationSet` and push the environment folders (plus a new `qa` overlay) to Gitea:

```sh
kubectl apply -f applicationset.yaml
chmod +x add-env.sh
./add-env.sh qa
```

Note: `add-env.sh` temporarily port-forwards Gitea to `127.0.0.1:3000` if it is not already forwarded, seeds `environments/base/` and `environments/overlays/{dev,staging,prod}/` into `labadmin/apps` on the first run, adds `environments/overlays/qa/kustomization.yaml`, and pushes to `main`.

## Check that it worked

`applicationset.yaml` sets `requeueAfterSeconds: 30` (shortened from the 180-second default). Wait about 30 seconds, then run:

```sh
kubectl get applications -n argocd
```

You should see four generated Applications: `demo-web-dev`, `demo-web-qa`, `demo-web-staging`, and `demo-web-prod`, each syncing into its own namespace.

## Stop and clean up

Rendering with `kustomize build` is read-only. Before deleting anything, confirm your active context points to the lab cluster by running `kubectl config current-context` and checking that it prints `kind-gitops-lab`.

To remove the generated Applications and their workloads after Part 2 (Argo CD does not delete namespaces created via `CreateNamespace=true`), pin `--context kind-gitops-lab` in both commands:

```sh
kubectl --context kind-gitops-lab delete -f applicationset.yaml
kubectl --context kind-gitops-lab delete namespace dev staging prod qa
```
