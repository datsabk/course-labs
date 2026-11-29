# 05-helm: package the app with Helm

This lab goes with lesson 21 of the course,
[Helm Basics: Package Kubernetes Apps, Hands-On](https://abhishekkothari.in/courses/containers-and-kubernetes-fundamentals/helm-basics.html).
You preview a small chart with `helm template`, install it as a release named `web`, list it, upgrade it to
revision 2, roll it back, and uninstall it. The app is the same nginx web app as in `02-first-app`, but now its
Deployment and Service come from one chart whose settings you change from the command line or a values file.

Files in this folder:

| File | What it is |
| --- | --- |
| `README.md` | These steps |
| `webchart/Chart.yaml` | The chart's description: `apiVersion: v2`, `name: webchart`, `version: 0.1.0`, `appVersion: "1.27"` |
| `webchart/values.yaml` | The default values: `replicaCount: 1`, `image.tag: "1.27-alpine"`, `service.port: 80` |
| `webchart/templates/deployment.yaml` | A Deployment named after the release, with `replicas` and the image tag read from the values |
| `webchart/templates/service.yaml` | A ClusterIP Service named after the release, selecting `app: <release name>`, port from `service.port` to the pods' port 80 |
| `staging-values.yaml` | A values file that sets `replicaCount: 3`, to use with `-f` instead of `--set` |

The templates use `{{ .Release.Name }}` for the object names, so the release `web` creates a Deployment and a
Service both named `web`, and pods named `web-...`.

## What you need

- The cluster `lab` from `01-kind-cluster`, running. Check with `kubectl config current-context`: it must print
  `kind-lab`. If not, run `kubectl config use-context kind-lab`, or create the cluster with
  `kind create cluster --name lab`. Helm uses the same kubeconfig and context as kubectl.
- Helm 3.8 or newer; Helm 4 works too (the lab was written against Helm 4.3). Check with `helm version`, which
  prints a line starting `version.BuildInfo{Version:"v4.` (or `"v3.`). Install it from
  https://helm.sh/docs/intro/install/ if the command is missing.
- No leftovers from earlier labs: `kubectl get deploy,svc` should not list a Deployment or a Service named `web`.
  If it does, run `kubectl delete -f deployment.yaml -f service.yaml` in `02-first-app` or `03-rolling-updates`
  first. Delete the pods of `04-debug-pods` too, so they do not use the node's CPU.
- Internet access, so the node can pull `nginx:1.27-alpine` from Docker Hub (no account needed).

## Port

The pods listen on port 80 and the Service `web` on port 80, inside the cluster only. This lab publishes no port
on your laptop by default. To open the app in a browser, run `kubectl port-forward svc/web 8080:80`: it listens on
local port 8080, on `127.0.0.1` and `[::1]` only. Open `http://localhost:8080`, or run
`curl -s http://localhost:8080 | head -n 4` in a second terminal, and stop it with Ctrl+C before you go on.

## Start: preview, then install

Run everything from this folder (`05-helm`). First render the chart without touching the cluster:

```sh
helm template web ./webchart --set replicaCount=2
```

You should see two YAML documents, each after a `---` line and a `# Source:` comment: first
`# Source: webchart/templates/service.yaml` (a Service named `web`), then
`# Source: webchart/templates/deployment.yaml` (a Deployment named `web` with `replicas: 2` and
`image: "nginx:1.27-alpine"`). Helm sorts objects by kind, which is why the Service comes first. An error ending in
`path "./webchart" not found` means you are in the wrong folder.

Now install the chart as the release `web`:

```sh
helm install web ./webchart --set replicaCount=2
```

You should see this (Helm 3 prints the same without the `DESCRIPTION` line; your date will differ):

```
NAME: web
LAST DEPLOYED: Sat Nov 28 10:15:03 2026
NAMESPACE: default
STATUS: deployed
REVISION: 1
DESCRIPTION: Install complete
TEST SUITE: None
```

## Check: the release and its pods

```sh
helm list
kubectl get pods
```

You should see one release (the UPDATED time will differ):

```
NAME  NAMESPACE  REVISION  UPDATED                                  STATUS    CHART           APP VERSION
web   default    1         2026-11-28 10:15:03.412345 +0000 UTC     deployed  webchart-0.1.0  1.27
```

and two pods named `web-...` with READY `1/1` and STATUS `Running`. Helm does not wait for the pods unless you add
`--wait`, so for the first seconds they may show `ContainerCreating` while the image downloads. Helm stores the
release itself as a Secret: `kubectl get secrets` lists `sh.helm.release.v1.web.v1` with TYPE `helm.sh/release.v1`.

## Upgrade to revision 2

```sh
helm upgrade web ./webchart --set replicaCount=3
kubectl get pods
```

You should see `Release "web" has been upgraded. Happy Helming!`, then the same status block with `REVISION: 2`
and `DESCRIPTION: Upgrade complete`, and a third `web-...` pod. Only `replicas` changed, so the Deployment just
scales; it does not replace the two running pods.

Important: when you pass any values to `helm upgrade` (with `--set` or `-f`), Helm starts again from the chart's
`values.yaml` plus the values you pass now. A value you set in an earlier command and do not repeat goes back to
its default. `--reuse-values` keeps the last release's values instead. (With no values at all, Helm reuses the
last release's values.)

## Roll back to revision 1

```sh
helm rollback web 1
helm history web
```

You should see `Rollback was a success! Happy Helming!`, then (times will differ):

```
REVISION  UPDATED                   STATUS      CHART           APP VERSION  DESCRIPTION
1         Sat Nov 28 10:15:03 2026  superseded  webchart-0.1.0  1.27         Install complete
2         Sat Nov 28 10:17:41 2026  superseded  webchart-0.1.0  1.27         Upgrade complete
3         Sat Nov 28 10:19:12 2026  deployed    webchart-0.1.0  1.27         Rollback to 1
```

The rollback copied revision 1's chart and values into a new revision 3, so `kubectl get pods` shows two pods
again. `helm rollback web` with no number goes back to the previous revision.

## Optional: a values file instead of --set

```sh
helm template web ./webchart -f staging-values.yaml --set replicaCount=4 | grep replicas
helm upgrade web ./webchart -f staging-values.yaml
```

The first command renders only, and you should see `replicas: 4`: `--set` wins over the file's `3`. The second
upgrades the release to revision 4, and you should see `REVISION: 4` and three pods. (On Windows PowerShell, leave
out `| grep replicas` and look for the `replicas:` line yourself.)

## Stop

```sh
helm uninstall web
helm list
```

You should see `release "web" uninstalled`, and `helm list` then prints only its header line. Uninstalling deletes
the Deployment, the Service, their pods and the release's history Secrets. Keep the `lab` cluster for the next lab.

## If it goes wrong

- **`cannot reuse a name that is still in use`:** a release named `web` already exists. Run `helm list`; uninstall
  it with `helm uninstall web`, or use `helm upgrade` instead of `helm install`.
- **`... exists and cannot be imported into the current release`:** a Deployment or Service named `web` from
  `02-first-app` or `03-rolling-updates` is still there, and Helm will not take over objects it did not create.
  Delete them with `kubectl delete -f deployment.yaml -f service.yaml` in that folder, then install again.
- **`path "./webchart" not found`:** run the command from the `05-helm` folder, or give the full path to `webchart`.
- **Pods stay in `ImagePullBackOff`:** the node cannot pull `nginx:1.27-alpine`. Check your internet connection;
  Docker Hub limits anonymous pulls, so wait a while and run the upgrade again.
- **An error containing `cluster unreachable`:** Helm cannot reach the cluster. Check `kubectl config current-context` and
  that the `lab-control-plane` container is running (`docker ps`).
- **Objects appear in the wrong cluster:** Helm follows kubectl's current context; check that it prints `kind-lab`.
