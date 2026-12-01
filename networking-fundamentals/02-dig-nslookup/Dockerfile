# Lab shell for lesson 20 of Internet & Networking Fundamentals: dig and nslookup.
# Debian 13 (trixie), point release 13.8, slim variant, the same base as lab 01.
# Debian stable only receives security and bug fixes, so the tools behave the same on every rebuild.
FROM debian:13.8-slim

# bind9-dnsutils gives dig, nslookup and host (BIND 9.20 in Debian 13).
RUN apt-get update \
    && apt-get install -y --no-install-recommends bind9-dnsutils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /root
CMD ["bash"]
