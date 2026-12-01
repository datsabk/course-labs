# Lab shell for lesson 21 of Internet & Networking Fundamentals: curl.
# Debian 13 (trixie), point release 13.8, slim variant, the same base as labs 01 and 02.
# Debian stable only receives security and bug fixes, so the tools behave the same on every rebuild.
FROM debian:13.8-slim

# curl is 8.14.1 in Debian 13. ca-certificates gives curl the list of trusted root
# certificates it needs to check HTTPS servers (without it, every https:// request fails).
# bind9-dnsutils adds dig and nslookup, so you can check DNS when curl says it cannot resolve a host.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates bind9-dnsutils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /root
CMD ["bash"]
