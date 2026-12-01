# 02-dig-nslookup: a Linux shell with dig and nslookup

The lab for lesson 20,
[Debug DNS with dig and nslookup, Step by Step](https://abhishekkothari.in/courses/networking-fundamentals/dig-and-nslookup.html).
It opens a Linux shell in a container built from Debian 13.8 (slim) with the `bind9-dnsutils` package installed,
which gives you `dig`, `nslookup` and `host` from BIND 9.20. You ask DNS for a name's A and MX records, read the
status, the ANSWER section and the TTL, ask a resolver you choose, and follow a name from the root servers down
to its own name server with `dig +trace`.

**Ports:** this lab publishes no port, so nothing on your laptop listens for connections. The shell only sends
DNS questions out, to port 53 on DNS servers on the internet.

Inside the container, `/etc/resolv.conf` names `127.0.0.11`: Docker's built-in DNS server, which passes your
questions on to the DNS servers your laptop uses. That is why `dig` reports `SERVER: 127.0.0.11#53` in the lab.

On Linux or macOS you can also type the same commands in your own terminal: macOS has `dig` and `nslookup`, and
on Debian or Ubuntu `sudo apt install bind9-dnsutils` adds them. Windows has `nslookup` but no `dig`, so use the
lab shell there. Your own terminal shows your own resolver in the `SERVER` line instead of `127.0.0.11`.

## Files

| File | What it does |
| --- | --- |
| `compose.yaml` | One service, `lab`, built from the `Dockerfile`, with the host name `lab` and an interactive terminal |
| `Dockerfile` | `debian:13.8-slim` plus the `bind9-dnsutils` package; starts `bash` |

## Start

```sh
cd 02-dig-nslookup
docker compose run --rm lab
```

The first run builds the image, which takes a minute or so. You should see a prompt like `root@lab:~#`. Every
command below is typed at that prompt. `--rm` removes the container when you leave the shell.

## Check that it works

```sh
dig example.com
```

You should see a header line with `status: NOERROR`, an `;; ANSWER SECTION:` with one or more lines like
`example.com.  300  IN  A  <address>`, and a footer that ends with `;; SERVER: 127.0.0.11#53(127.0.0.11) (UDP)`
and `;; MSG SIZE  rcvd:`. The second column of each answer line is the TTL in seconds; your addresses and TTL
will differ from the lesson's.

## The lesson's commands

```sh
dig +short example.com            # only the addresses, one per line
dig MX gmail.com                  # mail servers: priority, then host name
dig +short MX gmail.com           # the same, without the rest
dig example.com @8.8.8.8          # ask Google Public DNS instead of your resolver
dig +trace example.com            # follow the chain: root, .com, then example.com's own servers
nslookup example.com              # the same question in nslookup's shorter format
nslookup -type=mx gmail.com       # nslookup's way to ask for MX records
dig no-such-name.example          # a name that cannot exist: status NXDOMAIN
```

You should see, in order: a few addresses and nothing else; five MX lines for gmail.com with priorities 5, 10,
20, 30 and 40; the same five as short lines; a footer that now says `SERVER: 8.8.8.8#53(8.8.8.8)`; four blocks of
records, each ending `;; Received … bytes from …`, the first from `127.0.0.11` and the next ones from a root
server, a `.com` server (`*.gtld-servers.net`) and one of example.com's own servers; nslookup's `Server`,
`Non-authoritative answer` and `Address` lines; the mail servers as `mail exchanger = 5 gmail-smtp-in.l.google.com.`
lines; and `status: NXDOMAIN` with `ANSWER: 0`.

`dig +trace` prints extra DNSSEC lines (`DS` and `RRSIG`), signatures that let resolvers check the answers.
The lesson trims them; you can ignore them.

## Stop and clean up

```sh
exit                              # leave the shell; --rm removes the container
docker compose down -v            # remove the lab's network
docker compose down --rmi local   # also delete the image the lab built
```

## Troubleshooting

- **`Cannot connect to the Docker daemon`:** start Docker Desktop (or the Docker service on Linux), then run
  `docker compose run --rm lab` again.
- **`;; connection timed out; no servers could be reached`:** the container cannot reach a DNS server. Check
  that your laptop is online, and turn off a VPN that blocks outside DNS.
- **`dig example.com @8.8.8.8` times out, but plain `dig example.com` works:** your network blocks DNS to outside
  servers (some office, school and hotel networks do) and only allows its own resolver. Try another network, such
  as a phone hotspot.
- **`dig +trace` stops after the first block, or prints `couldn't get address for` or timeouts:** `+trace` sends
  questions straight to the root and `.com` servers, which the same kind of network block stops. Your own
  terminal on the same network hits the same block, so try another network, such as a phone hotspot.
- **More than one A record, or a different order each time:** normal. Big sites publish several addresses, and
  resolvers may shuffle them.
