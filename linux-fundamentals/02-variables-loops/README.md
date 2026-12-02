# 02-variables-loops: variables, loops and conditions

The lab for lesson 17,
[Bash Variables, Loops and Conditions Explained](https://abhishekkothari.in/courses/linux-fundamentals/bash-variables-loops-and-conditions.html).
It opens a Linux shell in a container built from Debian 13.8 (slim) with Bash 5.2 and the nano text editor. You run
`check-sizes.sh`, a script that loops over every entry in a folder, skips anything that is not a regular file,
compares each file's size with the `LIMIT` variable at the top, and prints a `WARNING` line for the large ones. Then
you change `LIMIT` and watch the output change, and read `servers.txt` one line at a time with a `while read` loop.

**Ports:** this lab publishes no port, so nothing on your laptop listens for connections, and the shell needs no
network once the image is built.

On Linux or macOS you can also run the script in your own terminal, from this folder. On macOS, `stat` takes
different options: change `stat -c %s "$file"` to `stat -f %z "$file"` first (the comment on that line says so), or
use the lab shell.

## Files

| File | What it does |
| --- | --- |
| `compose.yaml` | One service, `lab`, built from the `Dockerfile`, with the host name `lab`. It shares this folder with the container at `/lab` and starts there |
| `Dockerfile` | `debian:13.8-slim` plus the `nano` package. It also adds two practice files to `/var/log`: `app.log` (1450000 bytes, over the 1 MB limit) and `old app.log` (28 bytes, with a space in its name) |
| `check-sizes.sh` | Takes one folder. Prints `skip:` for each entry that is not a regular file, `WARNING:` for each file larger than `LIMIT` bytes and `ok:` for the rest, then the number of files over the limit |
| `servers.txt` | Three server names, one per line, for the `while read` loop |
| `.gitattributes` | Tells Git to keep Linux line endings in the `.sh` and `.txt` files, also on Windows |

## Start

```sh
cd 02-variables-loops
docker compose run --rm lab
```

The first run builds the image, which takes a minute or so. You should see a prompt like `root@lab:/lab#`: you are
root (the administrator) in the folder `/lab`, which is this lab folder. Every command below is typed at that
prompt. `--rm` removes the container when you leave the shell.

## Check that it works

```sh
ls
ls -l /var/log/app.log
```

You should see the lab's files (`Dockerfile`, `README.md`, `check-sizes.sh`, `compose.yaml`, `servers.txt`), then a
line for `app.log` with the size `1450000`.

## Run check-sizes.sh

1. Make the script executable, then run it on `/var/log`:

   ```sh
   chmod +x check-sizes.sh
   ./check-sizes.sh /var/log
   ```

   You should see one line per entry in `/var/log`, among them these four (the `ok:` lines for the image's own
   logs, such as `dpkg.log`, come in between and their sizes vary):

   ```text
   WARNING: /var/log/app.log is 1450000 bytes, over 1000000
   skip: /var/log/apt is not a regular file
   ok: /var/log/old app.log is 28 bytes
   Files over the limit: 1
   ```

   `apt` is a folder, so the `-f` test skips it. `old app.log` stays one name, space and all, because the script
   writes `"$file"` in double quotes.

2. Open the script with `nano check-sizes.sh`, change `LIMIT=1000000` to `LIMIT=2000000`, save with Ctrl+O and
   Enter, leave with Ctrl+X, and run `./check-sizes.sh /var/log` again. You should see no `WARNING` line, and the
   last line is `Files over the limit: 0`.

3. Change it to `LIMIT=20` and run it again. Now `old app.log` (28 bytes) gets a `WARNING` line too, and so does
   every other file over 20 bytes. Set it back to `LIMIT=1000000` when you are done.

4. Try a folder name with a typo, and no folder at all:

   ```sh
   ./check-sizes.sh /var/logs
   ./check-sizes.sh
   ```

   You should see `Not a folder: /var/logs`, then `Usage: ./check-sizes.sh FOLDER`. Both end with exit code `1`
   (check with `echo $?`).

## Read a file line by line

```sh
while read -r server; do echo "Checking $server"; done < servers.txt
```

You should see:

```text
Checking web1
Checking web2
Checking db1
```

## Stop and clean up

```sh
exit                              # leave the shell; --rm removes the container
docker compose down -v            # remove the lab's network
docker compose down --rmi local   # also delete the image the lab built
```

Your change to `LIMIT` stays in `check-sizes.sh` in this folder, because the folder is shared with the container.

## Troubleshooting

- **`Cannot connect to the Docker daemon`:** start Docker Desktop (or the Docker service on Linux), then run
  `docker compose run --rm lab` again.
- **`bash: ./check-sizes.sh: Permission denied`:** the script is not executable yet. Run `chmod +x check-sizes.sh`,
  or run it as `bash check-sizes.sh /var/log`.
- **`./check-sizes.sh: line 6: LIMIT: command not found`:** you typed spaces around the `=`. Write `LIMIT=2000000`,
  with no spaces.
- **`stat` complains about the option `c` and prints its usage:** you are running the script on macOS, whose `stat`
  has no `-c` option. Change the `stat` line as the comment on it says, or use the lab shell.
- **An error that mentions `bash\r`, or `$'\r': command not found`:** the file was saved with Windows line endings.
  Run `sed -i 's/\r$//' check-sizes.sh` in the lab shell, or set your editor to save with LF line endings.
- **On Windows, `chmod +x` changes nothing:** a folder on a Windows drive may not keep Linux permissions. Run the
  script as `bash check-sizes.sh /var/log` instead.
- **`Checking` lines look wrong, or the last server is missing:** `servers.txt` needs one name per line and a line
  ending after the last one. `read` returns non-zero at the end of the file, which ends the loop, so a last line
  without a line ending is read but its loop round does not run.
