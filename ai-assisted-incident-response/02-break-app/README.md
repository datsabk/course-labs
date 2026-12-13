# 02-break-app: the failure menu

Lesson: [Break an App on kind: CrashLoops, OOMKills, Bad Config](https://abhishekkothari.in/free-courses/ai-assisted-incident-response/break-an-app-on-kind.html)

`break.sh` injects one of three known faults into the shop app that `01-lab-setup` deployed, so you can learn what
each fault looks like in kubectl before any AI reads it. You read the status, the events and the logs by hand, then
put the app back with `../01-lab-setup/reset.sh`.

You need the lab from `01-lab-setup` running: `../01-lab-setup/check.sh` should end with `All checks passed`.
The commands below use kubectl's current context, so first check that `kubectl config current-context` prints
`kind-incident-lab` (kind set it when it created the cluster). `break.sh` itself always names that context.

## Ports

This lab opens no port of its own and starts no new service. kubectl talks to the kind cluster's API server, which
listens on a random port on 127.0.0.1 chosen by kind. The port-forwards in `../01-lab-setup/README.md` (Prometheus on
port 9090, Alertmanager on port 9093) still work while a fault is active.

## Start: pick a fault

```sh
cd course-labs/ai-assisted-incident-response/02-break-app
./break.sh          # prints the menu
./break.sh oom      # or env, or image
```

If you see `permission denied`, the script lost its execute bit: run `bash break.sh oom` instead.

| Fault | What `break.sh` changes | The Deployment it breaks |
| --- | --- | --- |
| `env` | sets `PAYMENT_URL=payment:8080`, without `http://`, so checkout exits at start-up | `checkout` |
| `oom` | sets the memory limit (and request) to `32Mi`, below the 40 MiB price cache cart loads at start-up | `cart` |
| `image` | sets the image to `python:3.14.11-slimm`, a tag that does not exist | `payment` |

Each fault first switches its Deployment to the `Recreate` strategy, which stops the old pod before it starts the
new one. With the default rolling update and one replica, the old, healthy pod would keep serving and the bad change
would only stall. `break.sh` refuses a second fault while one is active (`FAILED: a fault is still active in: ...`).

## Check: what you should see

Watch the pods with `kubectl get pods -n shop -w` (Ctrl+C stops it), then read the broken pod with
`kubectl describe pod -n shop -l app=<name>` and `kubectl logs deployment/<name> -n shop --previous`.

| Fault | STATUS in `kubectl get pods -n shop` | `kubectl describe pod` | Logs of the crashed run |
| --- | --- | --- | --- |
| `env` | checkout `Error`, then `CrashLoopBackOff`; RESTARTS climbing | Last State `Terminated`, Reason `Error`, Exit Code `1`; Environment shows `PAYMENT_URL: payment:8080` | `ERROR PAYMENT_URL is not a URL: payment:8080` |
| `oom` | cart `OOMKilled`, then `CrashLoopBackOff`; RESTARTS climbing | Last State `Terminated`, Reason `OOMKilled`, Exit Code `137`; Limits `memory: 32Mi` | ends at `INFO loading price cache: 40 MiB`, with no error |
| `image` | payment `ErrImagePull`, then `ImagePullBackOff`; RESTARTS 0 | Warning event `Failed`: `Failed to pull image "python:3.14.11-slimm": ... not found` | none: kubectl says the container is waiting to start |

The other services show the outage too: during `env`, loadgen logs `WARN checkout did not answer: ...`; during `oom`
and `image`, checkout stays `1/1 Running` but logs `cart unavailable` or `payment unavailable` for each order
(`kubectl logs deployment/checkout -n shop --tail=5`).

## Stop: put the app back

```sh
../01-lab-setup/reset.sh
```

You should see four `successfully rolled out` lines, then `shop app reset: every Deployment matches shop/ again`, and
`kubectl get pods -n shop` shows every pod `1/1 Running`. Reset after each fault, before you inject the next one.
Nothing in this folder needs cleaning up; to remove the whole lab, see `../01-lab-setup/README.md`.
