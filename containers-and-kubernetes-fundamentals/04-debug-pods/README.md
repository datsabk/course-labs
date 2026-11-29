# 04-debug-pods: debug CrashLoopBackOff and Pending pods

This lab goes with lesson 20 of the course,
[Debug CrashLoopBackOff and Pending Pods, Hands-On](https://abhishekkothari.in/courses/containers-and-kubernetes-fundamentals/debug-crashloopbackoff.html).
You start two pods that fail on purpose, find out why each one fails with the same short list of commands, and
then fix them. Nothing here is broken by accident: if a pod fails, that is the lab working.

Files in this folder:

| File | What it is |
| --- | --- |
| `README.md` | These steps and a debugging checklist you can reuse |
| `crashloop.yaml` | A pod named `crashloop` (container `app`, image `busybox:1.36`) whose app needs the setting `GREETING`, finds it missing, prints an error and exits with code 1, so it ends in `CrashLoopBackOff` |
| `pending.yaml` | A pod named `pending` (container `app`, image `busybox:1.36`) that requests 100 CPU cores, so the scheduler finds no node for it and it stays `Pending` with `Insufficient cpu` |

Both are bare pods, not Deployments, so that each has a short, fixed name. That is fine for a debugging exercise;
for real apps use a Deployment, as in `02-first-app`.

## What you need

- The cluster `lab` from `01-kind-cluster`, running. Check with `kubectl config current-context`: it must print
  `kind-lab`. If not, run `kubectl config use-context kind-lab`, or create the cluster with
  `kind create cluster --name lab`.
- No leftovers from earlier labs: `kubectl get pods` should print `No resources found in default namespace.` If it
  lists `web-...` pods, run `kubectl delete -f deployment.yaml -f service.yaml` in `03-rolling-updates` (or
  `02-first-app`) first.
- Internet access, so the node can pull `busybox:1.36` from Docker Hub (no account needed).

## Port

This lab uses no port. Neither pod serves anything, nothing listens on a network port, and nothing is published
on your laptop: you only read status, events and logs with `kubectl`.

## Start

From this folder:

```sh
kubectl apply -f crashloop.yaml -f pending.yaml
```

You should see `pod/crashloop created` and `pod/pending created`. If kubectl says
`the path "crashloop.yaml" does not exist`, you are in the wrong folder: `cd` into `04-debug-pods` first.

## Check: the symptoms

Wait about a minute, then:

```sh
kubectl get pods
```

You should see something like this; ages and restart counts will differ:

```
NAME        READY   STATUS             RESTARTS      AGE
crashloop   0/1     CrashLoopBackOff   3 (25s ago)   75s
pending     0/1     Pending            0             75s
```

- `crashloop` may show `Error` instead of `CrashLoopBackOff`, or briefly `Running`: you caught it just after a crash
  or just after a restart. Run the command again. RESTARTS keeps climbing, more and more slowly.
- `ContainerCreating` means the node is still downloading `busybox:1.36`. `ErrImagePull` or `ImagePullBackOff`
  means it cannot: check your internet connection.
- `pending` has no node, so it shows no restarts and never reaches `ContainerCreating`.

## Check: why crashloop crashes

Read the logs of the run that crashed:

```sh
kubectl logs crashloop --previous
```

You should see:

```
app starting
error: required setting GREETING is not set
```

If kubectl says no previous terminated container was found, the container has not been restarted yet: wait a few
seconds and try again. Then look at how the crashed run ended:

```sh
kubectl describe pod crashloop
```

Under `Containers:` and `app:`, you should see `State: Waiting` with `Reason: CrashLoopBackOff`, and
`Last State: Terminated` with `Reason: Error` and `Exit Code: 1`: the app stopped itself because of an error.
`Restart Count` matches RESTARTS. At the bottom, the Events (newest last) include a `Warning` with Reason `BackOff`
from `kubelet` whose message starts `Back-off restarting failed container app in pod crashloop_default`.

## Check: why pending waits

```sh
kubectl describe pod pending
```

You should see `Status: Pending`, and at the bottom an event like this (trimmed; the age will differ):

```
Events:
  Type     Reason            Age   From               Message
  ----     ------            ----  ----               -------
  Warning  FailedScheduling  15s   default-scheduler  0/1 nodes are available: 1 Insufficient cpu. preemption: 0/1 nodes are available: 1 No preemption victims found for incoming pod
```

Of 1 node, 0 can take the pod, and 1 was ruled out for `Insufficient cpu`: the pod requests more CPU than the node
has left. Preemption (evicting lower-priority pods to make room) would not help either. If you made the multi-node
cluster from `01-kind-cluster`, the numbers are higher and the control-plane node may be listed with a taint as
well. `kubectl logs pending` shows nothing useful: no container has ever started.

## Check: all events in time order

```sh
kubectl get events --sort-by=.lastTimestamp
```

You should see a table with the columns LAST SEEN, TYPE, REASON, OBJECT and MESSAGE, oldest first, including
`Warning` rows with REASON `BackOff` for `pod/crashloop` and `FailedScheduling` for `pod/pending`. Events are kept
for one hour by default. `kubectl events` is a newer command that lists the same events sorted by time without the
flag, and `kubectl events --for pod/crashloop` shows only one pod's.

## Fix them (optional)

Most of a pod's settings, including `env` and resource requests, cannot be changed with `kubectl apply` once the
pod exists, so each fix is: edit the file, delete the pod, apply the file again.

1. In `crashloop.yaml`, remove the `# ` in front of the three `env` lines at the bottom, so that `env:` lines up
   with `command:`. Then:

   ```sh
   kubectl delete -f crashloop.yaml
   kubectl apply -f crashloop.yaml
   kubectl logs crashloop
   ```

   You should see `app starting` and `GREETING is namaste, app running`, and `kubectl get pods` shows `crashloop`
   `1/1 Running` with 0 restarts. A YAML error from `apply` means the indentation is off.

2. In `pending.yaml`, change `cpu: "100"` to `cpu: 100m` (a tenth of a core). Then:

   ```sh
   kubectl delete -f pending.yaml
   kubectl apply -f pending.yaml
   kubectl get pods
   ```

   Within a minute you should see `pending` at `1/1 Running`: the scheduler found room for a tenth of a core.

## A debugging checklist you can reuse

1. Right cluster and namespace? `kubectl config current-context`, and `-n <namespace>` if the pod is not in
   `default`.
2. `kubectl get pods`: read STATUS, READY and RESTARTS.
3. `kubectl describe pod <name>`: read the Events at the bottom, then State and Last State with its Exit Code.
4. Follow the STATUS:
   - `Pending`: the `FailedScheduling` event says why no node fits (`Insufficient cpu` or `memory`, an unbound
     PersistentVolumeClaim, or a taint, a mark on a node that keeps pods away).
   - `ErrImagePull` or `ImagePullBackOff`: check the image name, the tag and access to the registry.
   - `CrashLoopBackOff` or `Error`: `kubectl logs <name> --previous`, and the Exit Code (1: the app's own error;
     137: killed, and `Reason: OOMKilled` means over the memory limit).
   - `CreateContainerConfigError`: a ConfigMap, Secret or key named in `env` does not exist.
   - `ContainerCreating` for minutes: look for a `FailedMount` event, such as a missing volume ConfigMap.
   - `Running` but READY `0/1`: the readiness probe fails; look for `Unhealthy` events.
5. `kubectl get events --sort-by=.lastTimestamp` for everything that happened recently, in order.
6. Change one thing, apply it, and start again at step 2.

## Stop

```sh
kubectl delete -f crashloop.yaml -f pending.yaml
```

You should see `pod "crashloop" deleted from default namespace` and `pod "pending" deleted from default namespace`
(older kubectl versions end both lines at `deleted`). Check with `kubectl get pods`, which should print
`No resources found in default namespace.` Keep the `lab` cluster for the next lab.

## If it goes wrong

- **Objects appear in the wrong cluster:** check that `kubectl config current-context` prints `kind-lab`.
- **`pending` is `Running` straight away:** your node has more than 100 CPU cores free, which a laptop does not.
  Raise the request in `pending.yaml`, delete the pod and apply it again.
- **`kubectl logs crashloop --previous` keeps failing:** check `kubectl get pods`. If RESTARTS is 0 and STATUS is
  `ContainerCreating`, the image is still downloading; if it is `ImagePullBackOff`, the node cannot reach Docker Hub.
- **Deleting a pod seems slow:** a running container gets up to 30 seconds to stop. These pods stop within about a
  second, because their command exits as soon as it is asked to stop.
