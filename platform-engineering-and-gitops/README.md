# Platform Engineering and GitOps with Backstage and Argo CD: labs

These hands-on labs let you run a complete local developer platform on your laptop using `kind`, Argo CD, Gitea, and Backstage. Nothing requires a cloud account or a paid service, and every lab cleans up neatly when you finish.

## What you need

- A terminal with `bash` or `zsh` on macOS or Linux (on Windows, use WSL 2 — the lab scripts are Bash scripts and will not run in PowerShell)
- Git (`git --version`)
- Docker (Docker Desktop, Colima, or Docker Engine) (`docker version`)
- `kind` for running a local Kubernetes cluster (`kind version`)
- `kubectl` for inspecting and editing cluster resources (`kubectl version --client`)
- `curl` for checking local endpoints (`curl --version`)
- Node.js 24 (`^24.15.0`) or Node.js 26 (`^26.13.0`) for labs `06-backstage` through `08-capstone` (`node -v`)
- Yarn via Corepack for labs `06-backstage` through `08-capstone` (`yarn --version`; Node.js 24 bundles Corepack, while on Node.js 26 run `npm install -g corepack && corepack enable`)
- `python3` for labs `07-template` and `08-capstone` (`python3 --version`)
- Optional: standalone `kustomize` for lab `05-environments` (`kustomize version`; otherwise use `kubectl kustomize`)

## Getting the labs

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/platform-engineering-and-gitops
```

## Lab folders

| Folder | What you build | Lessons |
| --- | --- | --- |
| `01-lab-setup/` | Local `kind` cluster, Argo CD, and a Gitea Git server | `gitops-lab-setup-kind-argo-cd-gitea` |
| `02-first-app/` | First Argo CD `Application` synced from Gitea | `first-argo-cd-application` |
| `03-self-heal/` | Automated sync, `self-heal`, and `prune` to fix config drift | `argo-cd-self-heal-config-drift` |
| `04-waves/` | Three-wave ordered deploy with sync hooks | `argo-cd-sync-waves-and-hooks` |
| `05-environments/` | Multi-environment Kustomize overlays, App of Apps, and ApplicationSets | `gitops-repo-structure-environments`, `argo-cd-app-of-apps-and-applicationsets` |
| `06-backstage/` | Local Backstage portal with the software catalog registered | `what-is-backstage`, `backstage-software-catalog` |
| `07-template/` | Backstage software template that scaffolds, publishes, and registers a service | `backstage-software-template` |
| `08-capstone/` | End-to-end golden path from Backstage template to Argo CD deployed service | `capstone-backstage-template-to-deployed-service` |

## How the labs work

`cd` into a lab's folder and follow its own `README.md`. Each lab README explains:

- How to start the lab
- What you should see when it is running
- How to stop it and clean up

Every published port listens on `127.0.0.1` only, and every password in the labs is a dummy password for local practice.
