# 02-first-app: deploy your first app to Kubernetes

This lab goes with lesson 18 of the course,
[Deploy Your First App to Kubernetes, Hands-On](https://abhishekkothari.in/courses/containers-and-kubernetes-fundamentals/deploy-your-first-app-to-kubernetes.html).
You run three nginx pods with a Deployment, put a ClusterIP Service in front of them, open the app from your
laptop with `kubectl port-forward`, then delete a pod to watch it come back and scale to five replicas.

Files in this folder:

| File | What it is |
| --- | --- |
| `README.md` | These steps |
| `deployment.yaml` | A Deployment named `web`: 3 replicas of `nginx:1.27-alpine`, pods labelled `app: web`, container port 80 |
| `service.yaml` | A ClusterIP Service named `web` that selects `app: web` and sends its port 80 to the pods' port 80 |

## What you need

- The cluster `lab` from `01-kind-cluster`, running. Check with `kubectl config current-context`: it must print
  `kind-lab`. If not, run `kubectl config use-context kind-lab`, or create the cluster with
  `kind create cluster --name lab`.
- `curl`, or any web browser.
- Internet access the first time, so the node can pull `nginx:1.27-alpine` from Docker Hub (no account needed).

## Port

The pods listen on port 80 and the Service `web` on port 80, inside the cluster only. To reach the app from your
laptop, `kubectl port-forward svc/web 8080:80` listens on local port 8080, on `127.0.0.1` and `[::1]` only, so
nobody else on your network can connect. Port 8080 on your laptop must be free; if it is not, use another local
port, such as `8081:80`, and open `http://localhost:8081` instead.

## Start

From this folder:

```sh
kubectl apply -f deployment.yaml -f service.yaml
```

You should see:

```
deployment.apps/web created
service/web created
```

## Check

```sh
kubectl get deploy,pods,svc
```

You should see the Deployment `web` with READY `3/3`, three pods named `web-<hash>-<suffix>` with READY `1/1` and
STATUS `Running`, and the Service `web` of TYPE `ClusterIP` with PORT(S) `80/TCP` (plus the cluster's own
`kubernetes` Service). The first time, the pods show `ContainerCreating` for a few seconds while the image downloads.

Look closer at one pod (copy a name from your own output):

```sh
kubectl describe pod <pod-name>
kubectl logs <pod-name>
```

The Events at the end of `describe` should show `Scheduled`, `Pulled` (or the image already present), `Created` and
`Started`. The logs should end their start-up part with
`/docker-entrypoint.sh: Configuration complete; ready for start up`.

Now open the app from your laptop. In one terminal:

```sh
kubectl port-forward svc/web 8080:80
```

You should see `Forwarding from 127.0.0.1:8080 -> 80` and `Forwarding from [::1]:8080 -> 80`. Leave it running.
In a second terminal:

```sh
curl -s localhost:8080
```

You should see the nginx welcome page, with `<title>Welcome to nginx!</title>` near the top, and the
port-forward terminal prints `Handling connection for 8080`. Opening `http://localhost:8080` in a browser shows the
same page.

## Self-healing and scaling

Stop port-forward with Ctrl+C first: it is tied to the one pod it picked, and if that pod is deleted the session ends
with `lost connection to pod`. Then delete one pod by name and list the pods again:

```sh
kubectl delete pod <pod-name>
kubectl get pods
```

You should see three pods again, one of them with a new name and an AGE of a few seconds: the ReplicaSet replaced
the pod you deleted. Then scale to five:

```sh
kubectl scale deployment/web --replicas=5
kubectl get pods
```

You should see `deployment.apps/web scaled`, then five `web-...` pods reaching `Running`. `deployment.yaml` still says
`replicas: 3`, so applying it again scales back to three.

## Stop

```sh
kubectl delete -f deployment.yaml -f service.yaml
```

You should see `deployment.apps "web" deleted from default namespace` and
`service "web" deleted from default namespace` (older kubectl versions end both lines at `deleted`). Deleting the
Deployment also removes its ReplicaSet and pods. Keep the `lab` cluster for the next lab.

## If it goes wrong

- **`error: the path "deployment.yaml" does not exist`:** you are in another folder. `cd` into `02-first-app`.
- **Pods stay in `ImagePullBackOff` or `ErrImagePull`:** the node cannot pull the image. Check your internet
  connection and that the tag in `deployment.yaml` is `nginx:1.27-alpine`. Docker Hub limits anonymous pulls; wait a
  while, then delete the pods so they retry.
- **`unable to forward port because pod is not running`:** port-forward picked a pod that is not running yet. Wait
  until `kubectl get pods` shows `Running`, then run port-forward again.
- **`address already in use`:** another program has local port 8080. Use `kubectl port-forward svc/web 8081:80`
  and `curl -s localhost:8081`.
- **Nothing happens, or the objects appear in the wrong cluster:** check `kubectl config current-context` prints
  `kind-lab`.
