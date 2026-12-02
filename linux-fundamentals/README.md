# Computers & Linux Fundamentals: labs

These are the hands-on labs for the free course
[Computers & Linux Fundamentals](https://abhishekkothari.in/courses/linux-fundamentals/index.html).
They go with the course's last section, Shell Scripting. In each lab you write and run real Bash scripts in a
Linux shell: your first script with arguments and exit codes, a script that loops over files and makes decisions,
a cron job that runs a script every minute, and finally a server health check that measures disk, memory, load and
a web endpoint, prints OK or WARN for each, and exits non-zero when something is wrong. Each folder belongs to a
lesson, and that lesson tells you which folder to open and what to try.

Each lab runs in a small Linux container, so the commands, the Bash version and the output look the same on macOS,
Windows and Linux, and nothing you try can harm your own computer. You need no cloud account, no credit card and no
paid service.

## What you need

| Tool | Why | Check that it is installed |
| --- | --- | --- |
| A terminal and git | To get the labs and run the commands | `git --version` |
| Docker (Docker Desktop on macOS or Windows, Docker Engine on Linux) | Each lab opens a Linux shell in a container with Bash and the tools the lesson uses | `docker --version`, then `docker info` to check the daemon is running |
| Docker Compose v2 (the `docker compose` plugin, included with Docker Desktop) | Each lab folder has a Compose file that starts its shell | `docker compose version` |
| A text editor | To read and change the scripts (any editor works: VS Code, nano, vim, Notepad++) | Open a file in it |

Install Docker from https://docs.docker.com/get-started/get-docker/. It is free for personal use and learning, and
package managers such as Homebrew, winget, Chocolatey or apt have it.

You do not have to install Bash, cron or the other tools yourself: the lab shell has them. If you are on a Linux
machine, you can also run the scripts in your own terminal (check with `bash --version`). On macOS the built-in
`bash` is an old version 3.2 and the default shell is zsh, so use the lab shell to get the behaviour the lessons
describe. On Windows, use the lab shell, or a WSL 2 terminal if you already have one.

The commands in these labs are written for a bash-style shell, such as Terminal on macOS or Linux. On Windows, run
the `docker compose` commands from PowerShell, Command Prompt, Git Bash or a WSL 2 terminal: once you are inside the
lab shell, you are in Linux, and every command in the lessons works as written.

## Getting the labs

Clone the repository and go into this course's folder:

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/linux-fundamentals
ls
```

You should see the numbered lab folders listed below. You can also browse them on GitHub:
https://github.com/datsabk/course-labs/tree/main/linux-fundamentals

## The lab folders

Do them in order. Each lab builds on the one before, and `04-health-check` uses everything: variables, conditions,
functions, exit codes and cron.

| Folder | What you build there | Lessons that use it |
| --- | --- | --- |
| `01-first-script/` | Your first Bash script, `hello.sh`: a shebang line, a few commands and an argument. You make it executable with `chmod +x`, run it as `./hello.sh Asha`, check its exit code with `echo $?`, and see it print a usage message and exit with `1` when you forget the argument | 16. Bash Scripting Basics: Your First Shell Script |
| `02-variables-loops/` | `check-sizes.sh`, a script that loops over every file in a folder, compares each file's size with a `LIMIT` variable at the top, and prints a WARNING line for the large ones. You change the limit and the folder and watch the output change | 17. Bash Variables, Loops and Conditions Explained |
| `03-cron/` | A cron job of your own. `start-cron.sh` starts cron in the lab shell and installs a crontab entry that runs `tick.sh` every minute and appends its output to a log file. You read the crontab with `crontab -l`, wait a couple of minutes and watch the timestamped lines appear in the log | 18. Cron Jobs Explained: Schedule Tasks on Linux |
| `04-health-check/` | `health-check.sh`, a server health check with thresholds as variables at the top. One function each checks disk usage, memory, load, a systemd service (skipped in the lab, which has no systemd) and a web endpoint served by a small nginx container, prints OK or WARN, and the script ends with a summary and a non-zero exit code if anything failed. You lower a threshold to force a WARN, read the timestamped log file, and schedule the check with cron | 19. Capstone: Automate a Server Health Check in Bash |

The lessons are at https://abhishekkothari.in/courses/linux-fundamentals/index.html. Lessons 1 to 15 explain how a
computer works inside and how to use the Linux command line: files, permissions, users, pipes, grep, sed and awk,
processes, packages, systemd, logs, resource usage and SSH. They need no lab folder: their try-its are short
exercises you can do in your own terminal, or in a throwaway container such as `docker run --rm -it debian:12 bash`.

## How the labs work

Every lab folder has its own `README.md`. It tells you how to start the lab, what you should see when it works, and
how to stop it and clean up. Each lab opens a Linux shell for you to type in:

```sh
cd 01-first-script             # the folder the lesson names
docker compose run --rm lab    # open the lab shell (the first run downloads or builds its image)
ls                             # inside the shell: the lab's files; type the lesson's commands here
exit                           # leave the shell; --rm removes its container
docker compose down -v         # remove anything the lab left behind: containers, network, volumes
```

The lab folder is shared with the shell, so you can edit a script in your own editor and run it straight away in the
lab shell. When a lab's README asks you to start something in the background (such as cron in `03-cron`), it also
shows how to stop it, and `docker compose down -v` removes it in any case.

Some things to know:

- **Local only.** If a lab publishes a port, it listens on 127.0.0.1 only, so other machines on your network cannot
  reach it. Most labs publish no port at all.
- **Dummy passwords only.** Every password and secret value in these labs is a dummy one. Never put a real password,
  token or key in a lab file or a commit.
- **Your numbers will differ.** Disk usage, free memory, load average, process IDs and timestamps depend on your
  computer and on what is running, so your output will not match the lesson exactly. What matters is the shape: an
  OK or WARN line for each check, the summary, and the exit code.
- **Pinned versions.** The Compose files pin image tags. Keep them as they are unless the lab asks you to change one,
  so the tools behave the way the lesson describes.
- **Read before you run.** The scripts are short on purpose. Read each one before you run it, the same habit the
  course asks of you on a real server.

## Troubleshooting

- **`docker info` fails or `docker compose` is not found:** start Docker Desktop (or the Docker service on Linux).
  If `docker compose version` fails but `docker-compose` works, you have the old Compose v1; install Compose v2.
- **`./hello.sh: Permission denied`:** the script is not executable yet. Run `chmod +x hello.sh` and try again, or
  run it as `bash hello.sh`.
- **`bad interpreter`, an error that mentions `bash\r`, or `$'\r': command not found`:** the file was saved with
  Windows line endings. Set your editor to save with LF line endings (in VS Code, click `CRLF` in the status bar
  and choose `LF`), or run `sed -i 's/\r$//' hello.sh` in the lab shell.
- **The cron log stays empty:** cron runs a job at the start of each minute, so wait at least two minutes. Check
  that cron is running with `pgrep cron`, that `crontab -l` shows the entry, and that the script uses full paths
  and is executable.
- **The health check reports WARN for the load or memory on your laptop:** a container shares your computer's CPU
  and memory, so a busy laptop shows up in the numbers. Raise the threshold at the top of the script or close a few
  heavy programs and run it again.
