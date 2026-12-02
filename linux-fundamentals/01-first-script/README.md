# 01-first-script: your first Bash script

The lab for lesson 16,
[Bash Scripting Basics: Your First Shell Script](https://abhishekkothari.in/courses/linux-fundamentals/bash-scripting-basics.html).
It opens a Linux shell in a container built from Debian 13.8 (slim) with Bash 5.2 and the nano text editor. You
write `hello.sh`, make it executable with `chmod +x`, run it with a name, read its exit code with `echo $?`, and see
it print a usage message and exit with `1` when you forget the name. Two ready-made scripts show how a script sees
its arguments (`args.sh`) and what `set -e` does when a command fails (`steps.sh`).

**Ports:** this lab publishes no port, so nothing on your laptop listens for connections, and the shell needs no
network once the image is built.

On Linux or macOS you can also run the scripts in your own terminal, from this folder. On macOS the built-in Bash is
the old version 3.2; the scripts here work with it too, but use the lab shell if anything looks different.

## Files

| File | What it does |
| --- | --- |
| `compose.yaml` | One service, `lab`, built from the `Dockerfile`, with the host name `lab`. It shares this folder with the container at `/lab` and starts there |
| `Dockerfile` | `debian:13.8-slim` plus the `nano` package; starts `bash` |
| `args.sh` | Prints the script's name, its first argument, how many arguments it got, and each argument in brackets |
| `steps.sh` | Prints `Step 1`, runs `cat` on a file that does not exist, then prints `Step 2`, under `set -euo pipefail` |
| `.gitattributes` | Tells Git to keep Linux line endings in the `.sh` files, also on Windows |

You create `hello.sh` yourself (see below). Because the folder is shared, it is still here after you leave the shell.

## Start

```sh
cd 01-first-script
docker compose run --rm lab
```

The first run builds the image, which takes a minute or so. You should see a prompt like `root@lab:/lab#`: you are
root (the administrator) in the folder `/lab`, which is this lab folder. Every command below is typed at that
prompt. `--rm` removes the container when you leave the shell.

## Check that it works

```sh
ls
bash --version
```

You should see the lab's files (`Dockerfile`, `README.md`, `args.sh`, `compose.yaml`, `steps.sh`), then a first
line that starts with `GNU bash, version 5.2`. (`ls` hides `.gitattributes`, because its name starts with a dot.)

## Write and run hello.sh

1. Open the editor with `nano hello.sh` and type these lines exactly. Save with Ctrl+O, then Enter, and leave with
   Ctrl+X.

   ```bash
   #!/usr/bin/env bash
   # hello.sh: greet someone by name
   # Usage: ./hello.sh NAME
   set -euo pipefail

   if [[ $# -eq 0 ]]; then
     echo "Usage: $0 NAME" >&2
     exit 1
   fi

   echo "Hello, $1"
   ```

   Check it with `cat hello.sh`: you should see the same lines. `#!` must be the first two characters of the file,
   with no space or empty line before them.

2. Try to run it before it is executable:

   ```sh
   ./hello.sh Asha
   ```

   You should see `bash: ./hello.sh: Permission denied`: a new file has no `x` (execute) permission.

3. Make it executable and run it:

   ```sh
   chmod +x hello.sh && ./hello.sh Asha
   ```

   `&&` runs the second command only if the first one succeeded. chmod prints nothing, then you should see
   `Hello, Asha`. `ls -l hello.sh` now starts with `-rwxr-xr-x`.

4. Read the exit code straight away:

   ```sh
   echo $?
   ```

   You should see `0`: the script succeeded.

5. Run it without a name, then read the exit code:

   ```sh
   ./hello.sh
   echo $?
   ```

   You should see `Usage: ./hello.sh NAME`, then `1`.

## The other scripts

```sh
bash args.sh "Asha Rao" Ravi
```

You should see:

```text
Script: args.sh
First argument: Asha Rao
Number of arguments: 2
[Asha Rao]
[Ravi]
```

The quotes keep `Asha Rao` as one argument. Run `bash args.sh` with no arguments, and it stops after the `Script:`
line with an `unbound variable` error for `$1`: that is `set -u` at work.

```sh
bash steps.sh
echo $?
```

You should see `Step 1`, then `cat: missing.txt: No such file or directory`, then `1`: `set -e` stopped the script
at the failed command, and `Step 2` never printed. Now open `nano steps.sh`, put a `#` in front of the
`set -euo pipefail` line, save, and run the two commands again. This time you should see `Step 2` as well, and `0`:
without `set -e`, the script carried on and hid the failure. Remove the `#` again when you are done.

## Stop and clean up

```sh
exit                              # leave the shell; --rm removes the container
docker compose down -v            # remove the lab's network
docker compose down --rmi local   # also delete the image the lab built
```

`hello.sh` stays in this folder. Delete it with `rm hello.sh` when you no longer need it (on Linux, do that inside
the lab shell: see below).

## Troubleshooting

- **`Cannot connect to the Docker daemon`:** start Docker Desktop (or the Docker service on Linux), then run
  `docker compose run --rm lab` again.
- **`bash: hello.sh: command not found`:** you left out `./`. The shell looks for a bare name only in the folders
  listed in `PATH`, and the current folder is not one of them.
- **`Permission denied` after chmod:** check that you typed `chmod +x hello.sh` in the same folder, then look at
  `ls -l hello.sh`: the first column must contain `x`.
- **An error that mentions `bash\r`, or `$'\r': command not found`:** the file was saved with Windows line endings.
  Run `sed -i 's/\r$//' hello.sh` in the lab shell, or set your editor to save with LF line endings.
- **On Windows, `ls -l` shows `x` before you ran chmod, or chmod changes nothing:** a folder on a Windows drive may
  not keep Linux permissions. The script still runs. To see the real Linux behaviour, try the steps in the
  container's own folder: `cd /tmp`, then create `hello.sh` there with nano (it is removed when you exit).
- **On Linux, you cannot edit or delete `hello.sh` outside the lab shell:** the lab shell runs as root, so files
  it creates belong to root on your computer. Delete them from the lab shell with `rm hello.sh`, or run
  `sudo chown $USER hello.sh` once to make the file yours.
