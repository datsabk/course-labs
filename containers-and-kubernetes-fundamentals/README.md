# Containers & Kubernetes Fundamentals: labs

These are the hands-on labs for the free course
[Containers & Kubernetes Fundamentals](https://abhishekkothari.in/courses/containers-and-kubernetes-fundamentals/index.html).
They go with the course's last section, Hands-On with kind. You create a real Kubernetes cluster on your own laptop
with [kind](https://kind.sigs.k8s.io/) (Kubernetes IN Docker, which runs each cluster node as a Docker container),
deploy a small web app, roll it forward and back, debug pods that fail on purpose, package the app with Helm, and
finish by autoscaling it with the Horizontal Pod Autoscaler. Each folder belongs to one lesson, and the lesson tells
you which folder to open and what to try.

Everything runs on your own machine. You do not need a cloud account, a credit card or any paid service, and
nothing you do here costs money. The cluster is disposable: if you break it, delete it and create it again in about
a minute.

## What you need

| Tool | Why | Check that it is installed |
| --- | --- | --- |
| A terminal and git | To get the labs and run the commands | `git --version` |
| Docker (Docker Desktop on macOS or Windows, Docker Engine on Linux) | kind runs the cluster's node as a Docker container | `docker --version`, then `docker info` to check the daemon is running |
| kubectl | The command-line client you use in every lab to talk to the cluster | `kubectl version --client` |
| kind v0.33.0 (the version the labs were checked with; its default node image runs Kubernetes v1.37.0) | Creates and deletes the local cluster | `kind --version` |
| Helm 3.8 or newer (Helm 4 works too) | Installs the chart in `05-helm` | `helm version` |
| curl | To check that the app answers through `kubectl port-forward` | `curl --version` |

Install kubectl from the Kubernetes docs (https://kubernetes.io/docs/tasks/tools/), kind from its quick start
(https://kind.sigs.k8s.io/docs/user/quick-start/#installation) and Helm from https://helm.sh/docs/intro/install/.
All three are free, single binaries, and package managers such as Homebrew, winget, Chocolatey or apt have them.
On Windows, the commands are the same in PowerShell; WSL 2 also works.

Machine resources: give Docker at least 2 CPUs and 4 GB of memory, and keep about 5 GB of disk free. The first
`kind create cluster` downloads the node image, which takes a few minutes; later clusters start in under a minute.
The app images (such as `nginx`) come from Docker Hub, which needs no account for pulls; `06-hpa` also pulls
metrics-server from registry.k8s.io, the Kubernetes project's own registry, which needs none either.

## Getting the labs

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/containers-and-kubernetes-fundamentals
ls
```

You should see the numbered lab folders listed below. You can also browse them on GitHub:
https://github.com/datsabk/course-labs/tree/main/containers-and-kubernetes-fundamentals

## The lab folders

Do them in order: `01-kind-cluster` creates the cluster named `lab`, and every later lab uses that same cluster
(kubectl context `kind-lab`) and builds on what the earlier lessons taught.

| Folder | What you build there | Lessons that use it |
| --- | --- | --- |
| `01-kind-cluster/` | A one-node local cluster named `lab` with `kind create cluster --name lab`, checked with `kubectl get nodes`, `kubectl get pods -A` and `kubectl cluster-info`, plus an optional multi-node cluster config | 17. Create a Local Kubernetes Cluster with kind |
| `02-first-app/` | A Deployment of three nginx pods and a ClusterIP Service (`deployment.yaml`, `service.yaml`), reached from your laptop with `kubectl port-forward svc/web 8080:80`; then delete a pod to see it come back and scale to five replicas | 18. Deploy Your First App to Kubernetes, Hands-On |
| `03-rolling-updates/` | The same app with a readiness probe and the rolling update settings written out (`deployment.yaml`, `service.yaml`): a rolling update from `nginx:1.26` to `nginx:1.27` with `kubectl set image` and `kubectl rollout status`, a broken image tag that stalls the rollout while old pods keep serving, and `kubectl rollout history` and `kubectl rollout undo` | 19. Kubernetes Rolling Updates and Rollbacks, Hands-On |
| `04-debug-pods/` | Two pods that fail on purpose (`crashloop.yaml` ends in CrashLoopBackOff, `pending.yaml` stays Pending with `Insufficient cpu`) and a reusable checklist built on `kubectl describe`, `kubectl logs --previous` and `kubectl get events` | 20. Debug CrashLoopBackOff and Pending Pods, Hands-On |
| `05-helm/` | A small chart, `webchart`, with the replica count in `values.yaml`, plus `staging-values.yaml` for `-f`: preview it with `helm template`, then install, upgrade, roll back and uninstall the release `web` | 21. Helm Basics: Package Kubernetes Apps, Hands-On |
| `06-hpa/` | The capstone: metrics-server patched to run on kind (`metrics-server.yaml`), an app with CPU requests (`app.yaml`), a HorizontalPodAutoscaler with min 1, max 5 and a 50% CPU target (`hpa.yaml`) and a load generator (`load.yaml`), watched with `kubectl get hpa -w` as the replicas climb and, minutes after the load stops, fall back | 22. Capstone: Autoscale an App on Kubernetes with HPA |

The lessons are at https://abhishekkothari.in/courses/containers-and-kubernetes-fundamentals/index.html. Lessons 1
to 16 explain containers, Docker and the Kubernetes concepts. They need no lab folder: their try-its are one-line
`docker run` commands or a look at the Kubernetes documentation in your browser.

## How the labs work

Every lab folder has its own `README.md`. It tells you which files to apply, what you should see when it works, and
how to stop it and clean up. Create the cluster once, then the usual loop for a lab is:

```sh
kind create cluster --name lab                     # once, in 01-kind-cluster
kubectl config current-context                     # should print kind-lab
cd 02-first-app                                    # the folder the lesson names
kubectl apply -f deployment.yaml -f service.yaml   # start the lab (its README lists the files)
kubectl get pods                                   # watch the pods reach Running
kubectl delete -f deployment.yaml -f service.yaml  # stop the lab and remove what it created
```

When you have finished all the labs, delete the whole cluster:

```sh
kind delete cluster --name lab
```

Some things to know:

- **One cluster, one lab at a time.** Clean up each lab with its README's delete command before you start the next,
  so pods from an earlier lab do not use up the node's CPU or confuse what you see. `04-debug-pods` is meant to
  fail; delete its pods when you are done.
- **Check the context.** `kind create cluster` adds the context `kind-lab` to your kubeconfig and switches to it. If
  you also use other clusters (for work, say), run `kubectl config current-context` before you apply anything, and
  switch back with `kubectl config use-context kind-lab` if needed.
- **Localhost only.** Every published port listens on 127.0.0.1 only. kind publishes the cluster's API server on
  127.0.0.1, and `kubectl port-forward` listens on 127.0.0.1 unless you tell it otherwise (do not add
  `--address 0.0.0.0`). No lab maps any other port: the only kind config, `01-kind-cluster/multi-node.yaml`, has no
  port mappings. Open the app as `http://localhost:8080`.
- **No real credentials.** No lab needs a password, token or key, and no lab file creates a Secret. The Secret you
  see in `05-helm` (`sh.helm.release.v1.web.v1`) is Helm's own record of the release, not a password. The only
  password in the course is lesson 13's `pa55` example, a dummy value. Never put real credentials in these folders.
- **Pinned versions.** The manifests pin image tags (for example `nginx:1.27`) so that what you see matches the
  lesson. Keep the tags as they are unless the lab asks you to change one.
- **A real cluster, small scale.** kind runs real Kubernetes, so everything you learn here carries over to a
  managed cluster such as EKS, GKE or AKS. What a laptop cannot give you is a cloud load balancer, which is why the
  labs use ClusterIP Services and `kubectl port-forward`.

## Troubleshooting

- **`kind create cluster` fails:** check that Docker is running with `docker info`. If kind says the cluster already
  exists, run `kind get clusters`, then `kind delete cluster --name lab` and create it again. If it times out, give
  Docker more memory.
- **kubectl says "connection refused" or talks to the wrong cluster:** run `kubectl config use-context kind-lab`. If
  the `lab-control-plane` container is not running (check with `docker ps`), for example after a restart, delete the
  cluster and create it again.
- **A pod shows `ImagePullBackOff` that the lab did not cause on purpose:** check your internet connection and the
  image tag in the manifest. Docker Hub limits anonymous pulls per hour; wait a while, then delete the pod so it
  retries.
- **`kubectl port-forward` says the address is already in use:** another program has port 8080. Use another local
  port, such as `kubectl port-forward svc/web 8081:80`, and open `http://localhost:8081`.
- **`kubectl get hpa` shows `<unknown>` under TARGETS:** metrics-server is not ready yet, or the pods have no CPU
  request. Wait a minute, then check `kubectl -n kube-system get pods` and `kubectl top pods`.
