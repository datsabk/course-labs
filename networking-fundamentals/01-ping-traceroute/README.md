# 01-ping-traceroute: a Linux shell with ping and traceroute

The lab for lesson 19,
[Ping and Traceroute: Network Troubleshooting Basics](https://abhishekkothari.in/courses/networking-fundamentals/ping-and-traceroute.html).
It opens a Linux shell in a container built from Debian 13.8 (slim) with three tools installed: `ping`
(the iputils version), `traceroute` and `ip`. You check that a host answers, read the reply times, packet loss and
TTL, follow the hops to a website, and ping outwards step by step to find where a connection breaks.

**Ports:** this lab publishes no port. The shell only sends packets out to the internet (to `1.1.1.1` and
`example.com`), so nothing on your laptop listens for connections.

On Linux or macOS you can also type the same commands in your own terminal: both have `ping` and `traceroute`
(on Debian or Ubuntu, `sudo apt install traceroute` adds it). On Windows, use `ping -n 4` and `tracert`.

## Files

| File | What it does |
| --- | --- |
| `compose.yaml` | One service, `lab`, built from the `Dockerfile`, with the host name `lab` and the `NET_RAW` capability that ping needs (Docker grants it by default) |
| `Dockerfile` | `debian:13.8-slim` plus the `iputils-ping`, `traceroute` and `iproute2` packages; starts `bash` |

## Start

```sh
cd 01-ping-traceroute
docker compose run --rm lab
```

The first run builds the image, which takes a minute or so. You should see a prompt like `root@lab:~#`. Every
command below is typed at that prompt. `--rm` removes the container when you leave the shell.

## Check that it works

```sh
ping -c 4 1.1.1.1
```

You should see four lines like `64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=11.5 ms`, numbered `icmp_seq=1` to
`icmp_seq=4`, then a summary ending `4 packets transmitted, 4 received, 0% packet loss` and an
`rtt min/avg/max/mdev` line. Your TTL and times will differ: they depend on where you are and on your network.

```sh
traceroute example.com
```

You should see `traceroute to example.com (…), 30 hops max, 60 byte packets`, then one numbered line per hop with
a router address and three times. Hop 1 is the lab network's gateway, an address such as `172.18.0.1`, which Docker
gives the lab. The trace ends at example.com's address; some lines may show `* * *`, which means that router did
not answer. A full trace can take a minute.

## Find the break, step by step

The lesson's flowchart pings outwards from your device. In the lab, "your device" is the container, and its
default gateway is Docker's address on the lab network:

```sh
ip -4 addr show eth0    # your address: the inet line, such as inet 172.18.0.2/16
ip route                # your gateway: the line default via 172.18.0.1 dev eth0
ping -c 2 172.18.0.1    # use the gateway address that ip route printed
ping -c 2 1.1.1.1       # a public address beyond your router
ping -c 2 example.com   # a name, so DNS is needed first
```

You should see replies at each step. For the name, the first line, `PING example.com (…)`, shows the address DNS
returned; it appears even if example.com sends no replies. On your own laptop, find your address and gateway as in
lesson 12's try-it (`ip route`, `netstat -rn` or `route print`).

## Stop and clean up

```sh
exit                          # leave the shell; --rm removes the container
docker compose down -v        # remove the lab's network
docker compose down --rmi local   # also delete the image the lab built
```

## Troubleshooting

- **`Cannot connect to the Docker daemon`:** start Docker Desktop (or the Docker service on Linux), then run
  `docker compose run --rm lab` again.
- **`100% packet loss` for `1.1.1.1`:** your network may block ping (some office and school networks do). Try
  another network, such as a phone hotspot. A failed ping alone does not prove a host is down.
- **`ping: example.com: Temporary failure in name resolution`:** the container cannot reach a DNS server. Check
  that your laptop is online, and turn off a VPN that blocks outside DNS.
- **Stars run to hop 30:** example.com, or a firewall in front of it, ignores traceroute's UDP probes. Press
  Ctrl+C, then try `traceroute -T -p 443 example.com`, which sends TCP probes to the HTTPS port (it needs root,
  which you are in the lab shell).
- **Only a hop or two, or stars from hop 2 on, on macOS or Windows:** Docker Desktop passes traffic through its own
  network layer, which can hide the routers. Run `traceroute example.com` (macOS) or `tracert example.com`
  (Windows) in your own terminal to see the full path.
