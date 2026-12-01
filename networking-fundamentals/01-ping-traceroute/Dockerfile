# Lab shell for lesson 19 of Internet & Networking Fundamentals: ping and traceroute.
# Debian 13 (trixie), point release 13.8, slim variant. Debian stable only receives
# security and bug fixes, so the tools behave the same on every rebuild.
FROM debian:13.8-slim

# iputils-ping gives ping, traceroute gives traceroute, iproute2 gives ip
# (used to find the lab's own address and its default gateway).
RUN apt-get update \
    && apt-get install -y --no-install-recommends iputils-ping traceroute iproute2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /root
CMD ["bash"]
