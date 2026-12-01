# Internet & Networking Fundamentals: labs

These are the hands-on labs for the free course
[Internet & Networking Fundamentals](https://abhishekkothari.in/courses/networking-fundamentals/index.html).
They go with the course's last section, Troubleshooting Toolkit. In each lab you use the real tools engineers
reach for when a connection breaks: `ping` and `traceroute` to check a host answers and follow the path to it,
`dig` and `nslookup` to ask DNS for a name, and `curl` to talk HTTP and HTTPS to a server and read what comes back.
To finish, you get a small service with one hidden fault and work the troubleshooting checklist, layer by layer,
until you can name what is broken. Each folder belongs to one lesson, and that lesson tells you which folder to
open and what to try.

Each lab runs in a small Linux container that has every tool already installed, so the commands and their output
look the same on macOS, Windows and Linux. You need no cloud account, no credit card and no paid service.

## What you need

| Tool | Why | Check that it is installed |
| --- | --- | --- |
| A terminal and git | To get the labs and run the commands | `git --version` |
| Docker (Docker Desktop on macOS or Windows, Docker Engine on Linux) | Each lab opens a Linux shell in a container with `ping`, `traceroute`, `dig`, `nslookup` and `curl` installed | `docker --version`, then `docker info` to check the daemon is running |
| Docker Compose v2 (the `docker compose` plugin, included with Docker Desktop) | Each lab folder has a Compose file that starts its shell (and, in `04-troubleshooting-checklist`, its broken service) | `docker compose version` |
| An internet connection | The labs talk to real hosts: they ping `1.1.1.1`, ask public DNS resolvers, and call `example.com` and `httpbin.org`, a free public test service that needs no sign-up | `ping -c 1 1.1.1.1` (macOS, Linux) or `ping -n 1 1.1.1.1` (Windows) |

Install Docker from https://docs.docker.com/get-started/get-docker/. It is free for personal use and learning, and
package managers such as Homebrew, winget, Chocolatey or apt have it.

You do not have to install the network tools themselves: the lab shell has them. If you would rather type the
commands in your own terminal, macOS and most Linux systems already have `ping`, `traceroute`, `dig`, `nslookup`
and `curl` (on Debian or Ubuntu, `sudo apt install dnsutils traceroute` adds the missing ones). Run
`command -v ping traceroute dig nslookup curl` to see which ones you have: it prints a path for each one it finds.
Windows has `ping`, `tracert` (its name for `traceroute`), `nslookup` and `curl.exe` (Windows 10 and later), but no
`dig`, so use the lab shell there.

The commands in these labs are written for a bash-style shell, such as Terminal on macOS or Linux. On Windows, run
the `docker compose` commands from PowerShell, Command Prompt, Git Bash or a WSL 2 terminal: once you are inside the
lab shell, you are in Linux, and every command in the lessons works as written.

## Getting the labs

Clone the repository and go into this course's folder:

```sh
git clone https://github.com/datsabk/course-labs.git
cd course-labs/networking-fundamentals
ls
```

You should see the numbered lab folders listed below. You can also browse them on GitHub:
https://github.com/datsabk/course-labs/tree/main/networking-fundamentals

## The lab folders

Do them in order. Each lab adds one tool, and `04-troubleshooting-checklist` uses all of them together.

| Folder | What you build there | Lessons that use it |
| --- | --- | --- |
| `01-ping-traceroute/` | A Linux shell with `ping` and `traceroute`. You check that a host answers and read the reply times, packet loss and TTL, then follow the hops from your network to a website and spot where the delay grows and what a row of `* * *` means | 19. Ping and Traceroute: Network Troubleshooting Basics |
| `02-dig-nslookup/` | A shell with `dig` and `nslookup`. You look up A and MX records, read the status, ANSWER section and TTL, ask a chosen resolver such as `8.8.8.8`, and follow a name from the root servers down to its own name server with `dig +trace` | 20. Debug DNS with dig and nslookup, Step by Step |
| `03-curl/` | A shell with `curl` (plus `dig` for DNS checks). You fetch a page and read its status code and headers, print only the status, follow redirects, set a time limit, and send JSON to a test API that echoes it back | 21. curl for Beginners: Test Any API From Your Terminal |
| `04-troubleshooting-checklist/` | A shell plus a small HTTPS site, `shop.lab.test`, and its DNS server. `./break-it.sh` gives the site one hidden fault: a missing DNS record, a closed port, an expired certificate or an HTTP error. You work the checklist with `ping`, `dig` and `curl`, name the broken layer, and `./check.sh` tells you if you got it right | 22. Capstone: A Network Troubleshooting Checklist |

The lessons are at https://abhishekkothari.in/courses/networking-fundamentals/index.html. Lessons 1 to 18 explain
how the internet, DNS, HTTP, HTTPS, subnets, routing, firewalls, load balancers, proxies, CDNs and certificates work.
They need no lab folder: their try-its are short exercises you can do in your own terminal or browser.

## How the labs work

Every lab folder has its own `README.md`. It tells you how to start the lab, what you should see when it works, and
how to stop it and clean up. Most labs open a Linux shell for you to type in:

```sh
cd 01-ping-traceroute          # the folder the lesson names
docker compose run --rm lab    # open the lab shell (the first run downloads or builds its image)
ping -c 4 1.1.1.1              # inside the shell: type the lesson's commands
exit                           # leave the shell; --rm removes its container
docker compose down -v         # remove anything the lab left behind: containers, network, volumes
```

`04-troubleshooting-checklist` also starts a small service next to the shell. Its README shows the commands, and
`docker compose down -v` stops and removes it when you are done.

Some things to know:

- **No published ports.** None of these labs publishes a port, so nothing on your laptop listens for connections
  and other machines on your network cannot reach a lab. In `04-troubleshooting-checklist`, the shell reaches the
  lab's site and DNS server over the lab's own Docker network.
- **Dummy passwords only.** Every password and secret value in these labs is a dummy one. Never put a real password,
  token or key in a lab file or a commit.
- **Your results will differ.** Times, hop counts, IP addresses and TTLs depend on where you are and which network
  you use, so your output will not match the lesson exactly. What matters is the shape: replies or no replies, the
  status code, the record type.
- **Pinned versions.** The Compose files pin image tags. Keep them as they are unless the lab asks you to change one,
  so the tools behave the way the lesson describes.

## Troubleshooting

- **`docker info` fails or `docker compose` is not found:** start Docker Desktop (or the Docker service on Linux).
  If `docker compose version` fails but `docker-compose` works, you have the old Compose v1; install Compose v2.
- **`traceroute` in the lab shell shows only a hop or two, or rows of `* * *`:** on Docker Desktop (macOS and
  Windows), traffic leaves the container through Docker's own network layer, which can hide the routers along the
  path. Run `traceroute example.com` (macOS, Linux) or `tracert example.com` (Windows) in your own terminal to see the
  full path. Some networks also drop the packets traceroute sends, which gives `* * *` too.
- **`ping` gets no replies but websites load:** many networks and hosts block ping (ICMP). Try `ping -c 4 1.1.1.1`
  from another network, such as a phone hotspot. A failed ping alone does not prove a host is down.
- **`dig` or `curl` cannot resolve any name:** check that your computer is online, then try a resolver directly with
  `dig example.com @1.1.1.1`. A VPN or an office network can block outside DNS servers; turn the VPN off or try
  another network.
- **A request to `httpbin.org` times out or returns 502 or 503:** it is a free public service and is sometimes busy.
  Wait a minute and try again.
