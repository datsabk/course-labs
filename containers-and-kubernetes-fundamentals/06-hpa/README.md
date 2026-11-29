# 06-hpa: autoscale an app with the Horizontal Pod Autoscaler

This lab goes with lesson 22 of the course, the capstone,
[Capstone: Autoscale an App on Kubernetes with HPA](https://abhishekkothari.in/courses/containers-and-kubernetes-fundamentals/autoscale-with-hpa.html).
You install metrics-server (patched to run on kind), deploy a small app whose pods request CPU, create a
HorizontalPodAutoscaler (HPA) with a minimum of 1 replica, a maximum of 5 and a 50% CPU target, then add load
and watch the replicas climb. After you remove the load, you watch them fall back, about five minutes later.

Files in this folder:

| File | What it is |
| --- | --- |
| `README.md` | These steps |
| `metrics-server.yaml` | metrics-server v0.9.1's official objects, with one line added for kind: `--kubelet-insecure-tls` |
| `app.yaml` | `cpu-app`: a ConfigMap holding a tiny Python web server that does a burst of maths per request, a Deployment running it in `python:3.14-alpine` with a CPU request of `100m` (limit `500m`) and no `replicas` line, and a ClusterIP Service `cpu-app` |
| `hpa.yaml` | The HPA `cpu-app`: `minReplicas: 1`, `maxReplicas: 5`, target 50% average CPU utilisation |
| `load.yaml` | The load generator: a `busybox:1.37` pod named `load` that requests `http://cpu-app` every 10 ms or so |

## What you need

- The cluster `lab` from `01-kind-cluster`, running. Check with `kubectl config current-context`: it must print
  `kind-lab`. If not, run `kubectl config use-context kind-lab`, or create the cluster with
  `kind create cluster --name lab`.
- No leftovers from earlier labs, so their pods do not use the node's CPU: `helm list` should be empty (run
  `helm uninstall web` if not), and `kubectl get pods` should not list `web-...`, `crashloop` or `pending` pods.
  Delete them with the delete command in their lab's README.
- Docker with at least 2 CPUs. Five `cpu-app` pods request 0.5 CPU in total, next to the cluster's own pods.
- Internet access, so the node can pull `registry.k8s.io/metrics-server/metrics-server:v0.9.1`,
  `python:3.14-alpine` and `busybox:1.37` (no account needed).
- About 15 minutes: most of it is waiting for the scale-down.

## Port

Nothing in this lab is published on your laptop. The `cpu-app` pods listen on port 8080 and the Service `cpu-app`
on port 80, inside the cluster only. metrics-server listens on port 10250 in its pod, behind the Service
`metrics-server` on port 443 in `kube-system`, and it connects to each kubelet on port 10250.

To try the app yourself, run `kubectl port-forward svc/cpu-app 8080:80` (it listens on `127.0.0.1` and `[::1]`
only) and, in a second terminal, `curl http://localhost:8080`. You should see `OK!`. Stop it with Ctrl+C.

## Start: metrics-server, the app and the HPA

Run everything from this folder (`06-hpa`):

```sh
kubectl apply -f metrics-server.yaml -f app.yaml -f hpa.yaml
```

You should see one line per object, thirteen in all:

```
serviceaccount/metrics-server created
clusterrole.rbac.authorization.k8s.io/system:aggregated-metrics-reader created
clusterrole.rbac.authorization.k8s.io/system:metrics-server created
rolebinding.rbac.authorization.k8s.io/metrics-server-auth-reader created
clusterrolebinding.rbac.authorization.k8s.io/metrics-server:system:auth-delegator created
clusterrolebinding.rbac.authorization.k8s.io/system:metrics-server created
service/metrics-server created
deployment.apps/metrics-server created
apiservice.apiregistration.k8s.io/v1beta1.metrics.k8s.io created
configmap/cpu-app-code created
deployment.apps/cpu-app created
service/cpu-app created
horizontalpodautoscaler.autoscaling/cpu-app created
```

## Check: metrics are flowing

metrics-server needs about a minute: its readiness probe waits 20 seconds, then it must collect metrics.

```sh
kubectl -n kube-system get deployment metrics-server
kubectl top pods
kubectl get hpa
```

You should see READY `1/1` for metrics-server, then a CPU and memory figure for the `cpu-app` pod (your pod name
and numbers will differ):

```
NAME                       CPU(cores)   MEMORY(bytes)
cpu-app-5d8f7b9c6d-q7m2x   1m           12Mi
```

and the HPA (your age will differ):

```
NAME      REFERENCE            TARGETS       MINPODS   MAXPODS   REPLICAS   AGE
cpu-app   Deployment/cpu-app   cpu: 0%/50%   1         5         1          90s
```

TARGETS is the pods' average CPU use as a percentage of their request, over the target. kubectl older than 1.30
prints it without the `cpu: ` prefix. `error: Metrics API not available` or `error: metrics not available yet`
from `kubectl top`, or `cpu: <unknown>/50%` in TARGETS, means metrics-server is not ready yet: wait a minute.

## Add load and watch it scale up

```sh
kubectl apply -f load.yaml
kubectl get hpa -w
```

`-w` (`--watch`) keeps the command running and prints a new row whenever the HPA changes. You should see
`pod/load created`, then, within a minute or two, rows like these (the percentages are illustrative, they depend
on your laptop):

```
NAME      REFERENCE            TARGETS         MINPODS   MAXPODS   REPLICAS   AGE
cpu-app   Deployment/cpu-app   cpu: 0%/50%     1         5         1          2m
cpu-app   Deployment/cpu-app   cpu: 180%/50%   1         5         1          2m30s
cpu-app   Deployment/cpu-app   cpu: 140%/50%   1         5         4          2m45s
cpu-app   Deployment/cpu-app   cpu: 120%/50%   1         5         5          3m15s
```

TARGETS rises well above 50%, and REPLICAS grows from 1 to 5, in one or two steps. It stops at 5 because that is
`maxReplicas`, so TARGETS may stay above 50%. Press Ctrl+C to stop watching, then check the pods and the HPA's
events:

```sh
kubectl get pods
kubectl describe hpa cpu-app
```

You should see five `cpu-app-...` pods at `1/1 Running` plus the `load` pod, and, at the end of the describe
output, events such as `SuccessfulRescale` with the message
`New size: 5; reason: cpu resource utilization (percentage of request) above target`.

## Remove the load and watch it scale down

```sh
kubectl delete -f load.yaml
kubectl get hpa -w
```

You should see `pod "load" deleted from default namespace` (older kubectl ends at `deleted`). Within a minute or
so TARGETS falls to `cpu: 0%/50%`, yet REPLICAS stays at 5 for about five more minutes. That is the HPA's default
scale-down stabilisation window of 300 seconds: it uses the highest replica count it calculated in the last five
minutes, so a short lull does not remove pods. Then REPLICAS drops to 1, and `kubectl describe hpa cpu-app` shows
`New size: 1; reason: All metrics below target`.

## Stop

Delete the load generator first if it is still running, then everything else:

```sh
kubectl delete -f load.yaml --ignore-not-found
kubectl delete -f hpa.yaml -f app.yaml -f metrics-server.yaml
```

You should see one `deleted` line per object. `kubectl get hpa` then prints `No resources found in default
namespace.` This is the course's last lab: when you are done, delete the cluster with
`kind delete cluster --name lab`.

## If it goes wrong

- **metrics-server stays at READY `0/1`:** read its log with `kubectl -n kube-system logs deploy/metrics-server`.
  An error containing `x509: cannot validate certificate for 172.18.0.2 because it doesn't contain any IP SANs`
  (with your node's IP) means the `--kubelet-insecure-tls` line is missing: you applied the official manifest
  instead of this folder's `metrics-server.yaml`. Apply this one again.
- **TARGETS stays `cpu: <unknown>/50%`:** metrics-server is not ready (see above), or the pods have no CPU request.
  `kubectl describe hpa cpu-app` shows the reason under Conditions and Events.
- **A `cpu-app` pod stays `Pending`:** `kubectl describe pod` shows `Insufficient cpu` in its Events: the node has no
  CPU left for the pod's request. Delete leftover pods from earlier labs, or give Docker more CPUs.
- **TARGETS rises but stays under 50%:** the load is too light for your machine. Check that the `load` pod is
  `Running`, and `kubectl logs load` should print nothing (errors there mean it cannot reach `cpu-app`).
- **Pods show `ImagePullBackOff`:** check your internet connection and the image tags; Docker Hub limits anonymous
  pulls, so wait a while and delete the pod so it retries.
- **Your laptop's fan keeps running after the lab:** the `load` pod is still there. Run `kubectl delete -f load.yaml`.
