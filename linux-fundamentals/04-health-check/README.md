# 04-health-check: a server health check in Bash

The lab for lesson 19,
[Capstone: Automate a Server Health Check in Bash](https://abhishekkothari.in/courses/linux-fundamentals/server-health-check-in-bash.html).
It opens a Linux shell in a container built from Debian 13.8 (slim) with `free`, `uptime`, `curl`, cron and the
nano text editor, next to a second container that runs a small web server (nginx 1.30.8). You run
`health-check.sh`, read its OK, WARN and SKIP lines and its exit code, lower a threshold to force a WARN, read the
log file, and schedule the script with cron.

**Ports:** nginx listens on port 80 inside the lab's own Docker network, where the lab shell reaches it as
`http://web/`. No port is published on your laptop, so nothing on your computer or your network can reach it.

A container has no systemd, so the script's service check prints a SKIP line in the lab instead of OK or WARN. On
a real server that check runs `systemctl is-active`. The web check covers nginx here instead.

## Files

| File | What it does |
| --- | --- |
| `compose.yaml` | Two services. `lab` is the shell, built from the `Dockerfile`, with this folder shared at `/lab`; it depends on `web`, so `docker compose run` starts `web` first. `web` is `nginx:1.30.8-alpine` and serves nginx's welcome page |
| `Dockerfile` | `debian:13.8-slim` plus `procps` (for `free` and `uptime`), `curl`, `ca-certificates`, `cron` and `nano` |
| `health-check.sh` | The health check. Thresholds and settings at the top; one function each for disk, memory, load, the service and the web page; a summary line; exit code 0 if nothing warned, 1 if anything did. Every line is also appended to `/tmp/health-check.log` |
| `.gitattributes` | Tells Git to keep Linux line endings in the `.sh` file, also on Windows |

## Start

```sh
cd 04-health-check
docker compose run --rm lab
```

The first time, Compose downloads the nginx image and builds the lab image, which takes a minute or so. It starts
the `web` container, then opens a shell. You should see a prompt like `root@lab:/lab#`: you are root (the administrator) in the folder
`/lab`, which is this lab folder. Every command below is typed at that prompt.

## Check that it works

```sh
chmod +x health-check.sh
./health-check.sh
echo $?
```

You should see five check lines, a summary and the exit code, for example (your date, time and numbers will
differ; `limit 8` is your number of CPU cores):

```text
2026-12-02 09:40:12 OK   disk: / is 23% full (limit 80%)
2026-12-02 09:40:12 OK   memory: 81% available (minimum 10%)
2026-12-02 09:40:12 OK   load: 0.12 over 5 minutes (limit 8)
2026-12-02 09:40:12 SKIP service: no systemd here, nginx not checked
2026-12-02 09:40:12 OK   web: http://web/ answered 200
2026-12-02 09:40:12 SUMMARY: 0 WARN, exit code 0
0
```

The disk, memory and load numbers come from your computer (or Docker Desktop's virtual machine), because a
container shares its kernel. The times are in UTC, the container's time zone.

## Force a WARN

1. Open the script with `nano health-check.sh`. Near the top, change `LOAD_MAX=$(nproc)` to `LOAD_MAX=0`. Save
   with Ctrl+O and Enter, and leave with Ctrl+X.
2. Run it again:

   ```sh
   ./health-check.sh
   echo $?
   ```

   You should see `WARN load: … over 5 minutes (limit 0)`, the summary `SUMMARY: 1 WARN, exit code 1`, and then
   `1`. Every load, even 0.00, is at or above 0. The other checks still run: one WARN does not stop the script.
3. Put `LOAD_MAX=$(nproc)` back.

To break the web check instead, set `URL="http://web/missing"`. You should see
`WARN web: http://web/missing answered 404 (expected 200)`: nginx answered, but the page does not exist. With
`URL="http://web:8080/"` you should see `answered 000`: no answer at all, because nothing listens on port 8080.
Put `URL="http://web/"` back afterwards.

## Read the log

```sh
cat /tmp/health-check.log
```

You should see the lines of every run so far, each with its date and time, oldest first. `log()` in the script
uses `tee -a`, which prints each line and also appends it to the file.

## Schedule it with cron (optional)

The lesson's crontab line runs the script every 10 minutes. Here you use every minute, so you do not wait long.
A container has no systemd to start cron, so start it yourself first:

```sh
cron
echo '* * * * * /lab/health-check.sh > /dev/null 2>> /tmp/health-check.log' | crontab -
crontab -l
```

`cron` prints nothing and returns to the prompt. `crontab -l` should show the line you added. Wait two minutes,
then run `tail -n 12 /tmp/health-check.log`: you should see new runs, one at the start of each minute.
`> /dev/null` drops the copy of the lines the script prints, because `tee` already wrote them to the log, and
`2>>` appends any error message to the same log, so nothing gets lost. Such an error line has no date of its own,
because it does not go through `log()`; the dated lines around it show when it came. Remove the entry with
`crontab -r`.

## Run it on your own Linux machine

Copy `health-check.sh`, then change two settings at the top: `URL` to a page that you run, such as
`http://localhost/`, and `SERVICE` to a service that you have, such as `cron` on Debian or Ubuntu (`crond` on
Fedora or Red Hat). The script needs no sudo. On macOS, use the lab shell: macOS has no `free` and no `systemctl`,
and its `uptime` prints its load averages differently.

## Stop and clean up

```sh
exit                              # leave the shell; --rm removes the lab container
docker compose down               # stop and remove the web container and the lab's network
docker compose down --rmi local   # also delete the image the lab built
```

`exit` alone leaves the `web` container running in the background: `docker compose ps` lists it until you run
`docker compose down`. `/tmp/health-check.log` and any crontab live inside the lab container, so they go when you
leave the shell.

## Troubleshooting

- **`Cannot connect to the Docker daemon`:** start Docker Desktop (or the Docker service on Linux), then run
  `docker compose run --rm lab` again.
- **`bash: ./health-check.sh: Permission denied`:** the script is not executable yet. Run `chmod +x health-check.sh`.
- **`WARN web: http://web/ answered 000`:** the web container is not running. Leave the shell and run
  `docker compose run --rm lab` again, which starts it, or check it with `docker compose ps`.
- **WARN for the load or memory without changing anything:** your computer is busy, and a container sees its
  numbers. Close a few heavy programs, or raise the threshold at the top of the script.
- **`LOAD_MAX: command not found` or `DISK_MAX: command not found`:** there are spaces around the `=` in the line
  you changed. Write `LOAD_MAX=0`, with no spaces.
- **An error that mentions `bash\r`, or `$'\r': command not found`:** the file was saved with Windows line endings.
  Run `sed -i 's/\r$//' health-check.sh` in the lab shell, or set your editor to save with LF line endings.
