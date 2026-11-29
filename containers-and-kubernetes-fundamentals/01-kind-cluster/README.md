# 01-kind-cluster: a local Kubernetes cluster with kind

This lab goes with lesson 17 of the course,
[Create a Local Kubernetes Cluster with kind](https://abhishekkothari.in/courses/containers-and-kubernetes-fundamentals/local-kubernetes-cluster-with-kind.html).
You create a one-node cluster named `lab`, look inside it, delete it and create it again. Every later lab
(`02-first-app` to `06-hpa`) uses this same cluster, through the kubectl context `kind-lab`.

Files in this folder:

| File | What it is |
| --- | --- |
| `README.md` | These steps |
| `multi-node.yaml` | Optional: a kind config for a cluster with one control-plane node and two workers |

## What you need

- Docker running, with at least 2 CPUs and 4 GB of memory available to it. Check with `docker info`: it must
  finish without an error such as `Cannot connect to the Docker daemon`.
- kubectl, within one minor version of the cluster (1.36, 1.37 or 1.38 for the Kubernetes 1.37 node). Check with
  `kubectl version --client`.
- kind v0.33.0, the version this lab was checked with. Check with `kind --version`. Its default node image is
  `kindest/node:v1.37.0`, so the cluster runs Kubernetes v1.37.0.

## Port

kind publishes the cluster's API server, which listens on port 6443 inside the node container, on
`127.0.0.1` at a random free port on your laptop, so only your own machine can reach it. `kubectl cluster-info`
and `docker ps` show the port. This lab maps no other ports and needs no free port of your own.

## Start

From this folder:

```sh
kind create cluster --name lab
```

The first run downloads the node image, which can take a few minutes. You should see these lines (kind also
prints small icons, and then ends with one of several friendly messages, such as `Have a nice day!`):

```
Creating cluster "lab" ...
 ✓ Ensuring node image (kindest/node:v1.37.0)
 ✓ Preparing nodes
 ✓ Writing configuration
 ✓ Starting control-plane
 ✓ Installing CNI
 ✓ Installing StorageClass
Set kubectl context to "kind-lab"
You can now use your cluster with:

kubectl cluster-info --context kind-lab
```

## Check

```sh
kubectl config current-context
kubectl get nodes
kubectl get pods -A
kubectl cluster-info
```

You should see:

- `kind-lab` from `kubectl config current-context`.
- One node, `lab-control-plane`, with STATUS `Ready`, ROLES `control-plane` and VERSION `v1.37.0`. If it says
  `NotReady`, wait half a minute and run `kubectl get nodes` again: kind does not wait for the node to be ready
  unless you add `--wait 60s` to the create command.
- In `kubectl get pods -A`, every pod `Running` with `1/1` ready: `etcd-lab-control-plane`,
  `kube-apiserver-lab-control-plane`, `kube-controller-manager-lab-control-plane`, `kube-scheduler-lab-control-plane`,
  two `coredns-…` pods, `kindnet-…` and `kube-proxy-…` in `kube-system`, and `local-path-provisioner-…` in
  `local-path-storage`.
- `Kubernetes control plane is running at https://127.0.0.1:<port>` from `kubectl cluster-info`.

`docker ps` lists one container for the whole cluster, named `lab-control-plane`.

## Stop

Leave the cluster running if you go straight on to `02-first-app`. To remove it:

```sh
kind delete cluster --name lab
```

You should see `Deleting cluster "lab" ...` and `Deleted nodes: ["lab-control-plane"]`. This removes the node
container and the `kind-lab` entries from your kubeconfig. Create it again with `kind create cluster --name lab`;
it is faster the second time because the node image is already downloaded.

## Optional: a multi-node cluster

`multi-node.yaml` describes one control-plane node and two workers. Create it as a second cluster called `multi`,
look at its nodes, then delete it and switch back to `lab`:

```sh
kind create cluster --name multi --config multi-node.yaml
kubectl get nodes
kind delete cluster --name multi
kubectl config use-context kind-lab
```

You should see three nodes, `multi-control-plane`, `multi-worker` and `multi-worker2`, the workers with ROLES
`<none>`. kind switches kubectl to `kind-multi` when it creates the cluster, and deleting it leaves no current
context, which is why the last command switches back. The three node containers need more memory than one; delete
`multi` when you are done.

## If it goes wrong

- **Docker is not running:** start Docker Desktop (macOS, Windows) or the Docker service (Linux), check with
  `docker info`, then create the cluster again.
- **`node(s) already exist for a cluster with the name "lab"`:** a cluster called `lab` exists already. Use it, or
  run `kind delete cluster --name lab` and create it again. `kind get clusters` lists your clusters.
- **Creation is slow and then fails:** give Docker more memory and CPU, then try again.
- **Still failing:** keep the failed node and read its logs:

  ```sh
  kind create cluster --name lab --retain
  kind export logs --name lab
  ```

  `kind export logs` prints the folder it wrote the logs to. When you are done, run
  `kind delete cluster --name lab`.
- **kubectl talks to the wrong cluster:** run `kubectl config use-context kind-lab`.
