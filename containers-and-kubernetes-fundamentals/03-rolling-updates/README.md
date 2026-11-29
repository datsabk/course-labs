# 03-rolling-updates: rolling updates and rollbacks

This lab goes with lesson 19 of the course,
[Kubernetes Rolling Updates and Rollbacks, Hands-On](https://abhishekkothari.in/courses/containers-and-kubernetes-fundamentals/rolling-updates-and-rollbacks.html).
You run three nginx pods, update them from `nginx:1.26` to `nginx:1.27` without downtime, roll out an image tag
that does not exist to see the rollout stall while the old pods keep serving, and then undo it.

Files in this folder:

| File | What it is |
| --- | --- |
| `README.md` | These steps |
| `deployment.yaml` | A Deployment named `web`: 3 replicas of `nginx:1.26`, pods labelled `app: web`, a readiness probe on `/` port 80, and the default rolling update settings written out (`maxSurge: 25%`, `maxUnavailable: 25%`, `revisionHistoryLimit: 10`) |
| `service.yaml` | A ClusterIP Service named `web` that selects `app: web` and sends its port 80 to the ready pods' port 80 (the same file as in `02-first-app`) |

## What you need

- The cluster `lab` from `01-kind-cluster`, running. Check with `kubectl config current-context`: it must print
  `kind-lab`. If not, run `kubectl config use-context kind-lab`, or create the cluster with
  `kind create cluster --name lab`.
- No leftovers from `02-first-app`: `kubectl get deploy` should not list `web`. If it does, run
  `kubectl delete -f deployment.yaml -f service.yaml` in `02-first-app` first.
- Internet access, so the node can pull `nginx:1.26`, `nginx:1.27` and `busybox:1.36` from Docker Hub (no account
  needed).

## Port

The pods listen on port 80 and the Service `web` on port 80, inside the cluster only. This lab publishes no port on
your laptop: the check below calls the Service from a short-lived pod inside the cluster. If you also want to open
the app in a browser, `kubectl port-forward svc/web 8080:80` listens on local port 8080, on `127.0.0.1` and `[::1]`
only; open `http://localhost:8080` and stop it with Ctrl+C before you go on.

## Start

From this folder:

```sh
kubectl apply -f deployment.yaml -f service.yaml
kubectl get pods
```

You should see `deployment.apps/web created` and `service/web created`, then, after up to a minute while the image
downloads, three `web-...` pods with READY `1/1` and STATUS `Running`. This is revision 1, `nginx:1.26`.

## Check: a rolling update

```sh
kubectl set image deployment/web web=nginx:1.27
kubectl rollout status deployment/web
```

`web=` is the container's name in `deployment.yaml`, and `nginx:1.27` the new image. You should see
`deployment.apps/web image updated`, a few `Waiting for deployment "web" rollout to finish: ...` lines (which ones,
and how many, depends on timing), and finally:

```
deployment "web" successfully rolled out
```

This is revision 2. `kubectl get rs -o wide` now shows two ReplicaSets: the `nginx:1.27` one with 3 pods and the
`nginx:1.26` one with 0, kept for a rollback.

## Break it on purpose

`nginx:1.277` is a typo: no such tag exists.

```sh
kubectl set image deployment/web web=nginx:1.277
kubectl rollout status deployment/web
```

You should see `Waiting for deployment "web" rollout to finish: 1 out of 3 new replicas have been updated...` and
then nothing more: the rollout has stalled. Press Ctrl+C to stop watching (the rollout itself carries on). If you
leave it, it ends after 600 seconds, the default `progressDeadlineSeconds`, with
`error: deployment "web" exceeded its progress deadline`. Kubernetes reports the stall but does not undo it.

```sh
kubectl get pods
kubectl get deploy web
```

You should see the three old pods still `1/1 Running` and one new pod `0/1` with STATUS `ErrImagePull` or
`ImagePullBackOff`, and the Deployment with READY `3/3`, UP-TO-DATE `1` and AVAILABLE `3`. Check that the app still
answers through the Service:

```sh
kubectl run client --rm -i --restart=Never --image=busybox:1.36 -- wget -qO- http://web
```

You should see the HTML of the nginx welcome page, with `<title>Welcome to nginx!</title>`, served by an old pod,
and then a line saying that pod `client` was deleted.

## Undo

```sh
kubectl rollout history deployment/web
```

You should see:

```
deployment.apps/web
REVISION  CHANGE-CAUSE
1         <none>
2         <none>
3         <none>
```

CHANGE-CAUSE is `<none>` because nobody set the `kubernetes.io/change-cause` annotation.
`kubectl rollout history deployment/web --revision=3` shows one revision's pod template, with its image.
Now go back to the previous revision:

```sh
kubectl rollout undo deployment/web
kubectl rollout history deployment/web
```

You should see `deployment.apps/web rolled back`, and then revisions `1`, `3` and `4`: the undo copied revision 2's
template (`nginx:1.27`) back, and a rollout always gets a new number. `kubectl get pods` shows the broken pod gone and
the three `nginx:1.27` pods still running. To pick a specific revision, add `--to-revision=1`.

Careful: a second `kubectl rollout undo` goes back to the previous revision again, which is now revision 3, the
broken `nginx:1.277`. Use `--to-revision` when you mean a specific version.

## Stop

```sh
kubectl delete -f deployment.yaml -f service.yaml
```

You should see `deployment.apps "web" deleted from default namespace` and
`service "web" deleted from default namespace` (older kubectl versions end both lines at `deleted`). Deleting the
Deployment also removes all its ReplicaSets, so the revision history goes too. Keep the `lab` cluster for the next
lab.

## If it goes wrong

- **`unable to find container named`:** the name before `=` must be the container's name, `web`. Nothing changed.
- **`wget: bad address 'web'`:** the Service `web` does not exist. Run `kubectl apply -f service.yaml` from this folder.
- **The first rollout also stalls, with `ImagePullBackOff`:** the node cannot pull `nginx:1.27`. Check your internet
  connection and the tag. Docker Hub limits anonymous pulls; wait a while, then run `kubectl rollout undo deployment/web`
  and try again.
- **`kubectl apply -f deployment.yaml` "undoes" your update:** the file still says `nginx:1.26`, so applying it starts
  a new rollout back to that image. In real projects you change the image in the file and apply it, so the file and
  the cluster agree; `kubectl set image` is a shortcut for this lab.
- **`you cannot rollback a paused deployment`:** someone ran `kubectl rollout pause`. Run
  `kubectl rollout resume deployment/web`, then undo again.
- **Objects appear in the wrong cluster:** check that `kubectl config current-context` prints `kind-lab`.
