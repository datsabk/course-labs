# 03-cron: your first cron job

The lab for lesson 18,
[Cron Jobs Explained: Schedule Tasks on Linux](https://abhishekkothari.in/courses/linux-fundamentals/cron-jobs.html).
It opens a Linux shell in a container built from Debian 13.8 (slim) with cron, `pgrep` and the nano text editor.
You start cron, install a crontab entry that runs `tick.sh` at the start of every minute, and watch timestamped
lines appear in a log file. Each line also shows the `PATH` the job got, so you can see how much smaller cron's
world is than your shell's.

**Ports:** this lab publishes no port, so nothing on your laptop listens for connections, and the shell needs no
network once the image is built.

A container has no systemd, so nothing starts cron for you: `start-cron.sh` starts it. Cron, your crontab and
`/tmp/tick.log` live inside the container, so they all go away when you leave the shell. On your own Linux machine
you can also run `./start-cron.sh` in your terminal (it keeps any entries your crontab already has); remove the
entry afterwards with `crontab -e`. On macOS, use the lab shell.

## Files

| File | What it does |
| --- | --- |
| `compose.yaml` | One service, `lab`, built from the `Dockerfile`, with the host name `lab` and `EDITOR=nano`. It shares this folder with the container at `/lab` and starts there |
| `Dockerfile` | `debian:13.8-slim` plus the `cron`, `procps` (for `pgrep` and `ps`) and `nano` packages |
| `start-cron.sh` | Checks that `tick.sh` is executable, starts cron unless it is already running, adds the entry `* * * * * /lab/tick.sh >> /tmp/tick.log 2>&1` to root's crontab once, and prints the crontab |
| `tick.sh` | Prints one line: the date, the time and the `PATH` it was given |
| `.gitattributes` | Tells Git to keep Linux line endings in the `.sh` files, also on Windows |

## Start

```sh
cd 03-cron
docker compose run --rm lab
```

The first run builds the image, which takes a minute or so. You should see a prompt like `root@lab:/lab#`: you are
root (the administrator) in the folder `/lab`, which is this lab folder. Every command below is typed at that
prompt. `--rm` removes the container when you leave the shell.

## Check that it works

```sh
ls
chmod +x start-cron.sh tick.sh
./tick.sh
```

You should see the lab's files (`Dockerfile`, `README.md`, `compose.yaml`, `start-cron.sh`, `tick.sh`), then one
line such as this (your date and time will differ):

```text
2026-12-02 09:40:12 tick, PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
```

That is the `PATH` of your shell. The times are in UTC, the container's time zone, so they may be hours away from
the clock on your laptop.

## Schedule tick.sh with cron

1. Start cron and install the entry:

   ```sh
   ./start-cron.sh
   ```

   You should see:

   ```text
   Started cron
   Added the tick.sh entry
   Your crontab now (crontab -l):
   * * * * * /lab/tick.sh >> /tmp/tick.log 2>&1
   cron runs tick.sh at the start of every minute. In two minutes, run: cat /tmp/tick.log
   ```

   Run it a second time and it says `cron is already running` and `The crontab already has the tick.sh entry`.

2. Check that cron is running:

   ```sh
   pgrep -l cron
   ```

   You should see a process ID and the name, such as `27 cron` (your number will differ).

3. Wait two minutes, then read the log:

   ```sh
   cat /tmp/tick.log
   ```

   You should see one line per minute, each written at the start of a minute, for example:

   ```text
   2026-12-02 09:41:01 tick, PATH=/usr/bin:/bin
   2026-12-02 09:42:01 tick, PATH=/usr/bin:/bin
   ```

   Notice the `PATH`: cron gives a job only `/usr/bin:/bin`, much less than your shell had. A command that lives
   anywhere else must be written with its full path. Run `tail -f /tmp/tick.log` to watch new lines arrive, and
   press Ctrl+C to stop watching.

4. Open the crontab in nano with `crontab -e`. Change the first `*` to `*/2`, save with Ctrl+O and Enter, and leave
   with Ctrl+X. You should see `crontab: installing new crontab`. From now on, a new line appears only in even
   minutes (`:00`, `:02`, `:04` and so on). cron notices the change by itself: you never restart it.

## Stop and clean up

```sh
crontab -r                        # remove the crontab: no question asked, every entry goes
exit                              # leave the shell; --rm removes the container, and cron with it
docker compose down -v            # remove the lab's network
docker compose down --rmi local   # also delete the image the lab built
```

After `crontab -r`, `crontab -l` prints `no crontab for root`. If you ran `start-cron.sh` on your own machine, do
not use `crontab -r` there, because it deletes your other entries too: use `crontab -e` and delete the tick.sh line.

## Troubleshooting

- **`Cannot connect to the Docker daemon`:** start Docker Desktop (or the Docker service on Linux), then run
  `docker compose run --rm lab` again.
- **`bash: ./start-cron.sh: Permission denied`:** the script is not executable yet. Run
  `chmod +x start-cron.sh tick.sh`.
- **`tick.sh is not executable: run chmod +x tick.sh, then try again`:** cron runs `tick.sh` by its path, so it
  needs the x permission too. Run `chmod +x tick.sh` and `./start-cron.sh` again.
- **`/tmp/tick.log` does not exist after two minutes:** check that `pgrep -l cron` shows cron and that
  `crontab -l` shows the entry. If you left the shell in between, the container, its cron and its crontab are gone:
  run `./start-cron.sh` again.
- **The log shows an error that mentions `bash\r`:** `tick.sh` was saved with Windows line endings. Run
  `sed -i 's/\r$//' tick.sh` in the lab shell, or set your editor to save with LF line endings.
- **The log shows `Permission denied`:** `tick.sh` lost its x permission. Run `chmod +x tick.sh`. Because the
  entry ends with `2>&1`, the error lands in the log instead of disappearing.
- **The times look wrong:** they are UTC, the container's time zone. cron reads its schedule in the same time zone.
