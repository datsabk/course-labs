# 04-troubleshooting-checklist: find the hidden fault

The lab for lesson 22,
[Capstone: A Network Troubleshooting Checklist](https://abhishekkothari.in/courses/networking-fundamentals/network-troubleshooting-checklist.html).
It opens a Linux shell with every tool from lessons 19 to 21 (`ping`, `traceroute`, `ip`, `dig`, `nslookup`,
`curl` and `openssl`) next to a small website, `https://shop.lab.test`. `./break-it.sh` gives the site one hidden
fault. You work the checklist with ping, dig and curl until you can name the broken layer, and `./check.sh`
tells you if you are right.

**Ports:** this lab publishes no port, so nothing on your laptop listens for connections. Everything happens on
the lab's own Docker network, `10.77.0.0/24`:

| Container | Address | What it does |
| --- | --- | --- |
| `lab` | `10.77.0.10` | The shell you type in. Its gateway, Docker's address on the lab network, is `10.77.0.1` |
| `dns` | `10.77.0.53` | The DNS server for the `lab.test` names, on port 53 (dnsmasq). It passes every other name on to the DNS servers your laptop uses |
| `web` | `10.77.0.80` | The site `https://shop.lab.test`, on port 443 (nginx), with a certificate from the lab's own certificate authority |

`.test` is a top-level domain reserved for testing, so `shop.lab.test` exists only inside the lab: public
resolvers such as `1.1.1.1` answer NXDOMAIN for it. The shell still uses Docker's built-in DNS server,
`127.0.0.11`, which passes your questions on to `10.77.0.53`. The shell also reaches the internet, so
`ping 1.1.1.1` and `dig example.com` work as in the earlier labs.

On Linux or macOS you can type the commands for real sites in your own terminal too, but `shop.lab.test`
answers only inside the lab shell.

## Files

| File | What it does |
| --- | --- |
| `compose.yaml` | Three services, `lab`, `dns` and `web`, on the network `10.77.0.0/24`, sharing the volume `state` (mounted at `/lab-state`) |
| `Dockerfile` | The shell: `debian:13.8-slim` plus `iputils-ping`, `traceroute`, `iproute2`, `bind9-dnsutils`, `curl`, `ca-certificates` and `openssl` |
| `break-it.sh` | Picks a fault at random and tells the servers to set it up; `./break-it.sh none` repairs the site |
| `check.sh` | Checks your answer: `./check.sh dns`, `port`, `tls` or `http` |
| `trust-lab-ca.sh` | Adds the lab's certificate authority to the shell's trusted list, so curl accepts the good certificate |
| `server/Dockerfile` | The image of both servers: `debian:13.8-slim` plus `dnsmasq-base`, `nginx` and `openssl` (Compose builds it once for `dns` and once for `web`) |
| `server/server.sh` | Runs dnsmasq or nginx and restarts it when the fault changes. It shows how each fault is made, so read it after the lab |
| `server/nginx.conf` | The web server's settings for `shop.lab.test` |

## Start

```sh
cd 04-troubleshooting-checklist
docker compose run --rm lab
```

This also starts the `dns` and `web` containers. The first run builds the images, one for the shell and one each
for `dns` and `web` (from the same `server/Dockerfile`), which takes a few minutes.
You should see a prompt like `root@lab:~#`. Every command below is typed at that prompt, and `ls` shows
`break-it.sh` and `check.sh`. `--rm` removes the shell's container when you leave; the two servers keep running
until you stop them.

## Check that it works

Before you break anything, look at the healthy site:

```sh
dig +short shop.lab.test
curl https://shop.lab.test
```

You should see `10.77.0.80`, then `Welcome to shop.lab.test`. If `dig` prints nothing, the `dns` container has
not started yet: wait a few seconds and try again. `curl: (60) SSL certificate problem: unable to get local issuer
certificate` means the shell does not trust the lab's CA yet: run `trust-lab-ca`, then try again.

## The exercise

```sh
./break-it.sh
```

It prints `Setting up shop.lab.test ...`, then `shop.lab.test now has one hidden fault.` and a user's report:
the site does not load. Work the checklist from the lesson, in order:

```sh
ip route                                  # the gateway: default via 10.77.0.1
ping -c 2 10.77.0.1                       # step 2: the local network
ping -c 2 1.1.1.1                         # step 2: the internet
dig +short shop.lab.test                  # step 3: does DNS give an address?
dig +short shop.lab.test @10.77.0.53      # step 3: ask the lab's DNS server directly
dig shop.lab.test                         # step 3: read the status if +short printed nothing
ping -c 2 shop.lab.test                   # step 4: does the host answer?
curl -v https://shop.lab.test             # steps 4 and 5: where does curl stop?
curl -s -o /dev/null -w '%{http_code} %{time_total}\n' https://shop.lab.test
openssl s_client -connect shop.lab.test:443 </dev/null 2>/dev/null | openssl x509 -noout -dates
```

When the healthy site is up, you should see replies with `0% packet loss` from all three pings, `10.77.0.80` from
both `dig +short` commands, `status: NOERROR` from the full `dig`, `Welcome to shop.lab.test` at the end of the
`curl -v` output, `200` and a time in seconds such as `0.012345` from the `-w` command, and a `notAfter` date a
year from now. With a fault, one of these checks fails: the first one that fails names the layer.

Then give your answer:

```sh
./check.sh dns        # or: ./check.sh port, ./check.sh tls, ./check.sh http
```

You should see a line starting `Correct:` that explains the fault. `Not quite:` means that layer is fine: go
back to the first check that failed. Run `./break-it.sh` again for another fault (it never picks the same one
twice in a row), or `./break-it.sh none` to repair the site. To practise one fault on purpose, name it:
`./break-it.sh tls`.

No peeking: the answer is stored in `/lab-state/.fault`, and `server/server.sh` shows how each fault is made.

## Stop and clean up

```sh
exit                              # leave the shell; --rm removes its container
docker compose down -v            # stop dns and web, remove the network and the state volume
docker compose down --rmi local   # also delete the images the lab built
```

## Troubleshooting

- **`Cannot connect to the Docker daemon`:** start Docker Desktop (or the Docker service on Linux), then run
  `docker compose run --rm lab` again.
- **`Pool overlaps with other one on this address space`:** another Docker network already uses
  `10.77.0.0/24`. Run `docker network ls` and remove the old one, or change the subnet and every `10.77.0.x`
  address in `compose.yaml` to one new range.
- **`The lab's servers did not answer within 30 seconds`:** the `dns` or `web` container is not running. Leave
  the shell, run `docker compose up -d dns web` and `docker compose logs dns web` to see why, then open the shell
  again.
- **`ping 1.1.1.1` gets no replies:** your network may block ping. Try a phone hotspot. The lab's own checks
  (`10.77.0.1` and `shop.lab.test`) still work without the internet.
- **`dig example.com` times out but `dig shop.lab.test` works:** the `dns` container cannot reach your laptop's
  DNS servers, for example because of a VPN. The exercise only needs `shop.lab.test`, so you can carry on.
- **Every curl to `shop.lab.test` says `unable to get local issuer certificate`:** the `web` container was
  recreated with a new CA. Run `trust-lab-ca` (or `./break-it.sh`, which runs it too).
