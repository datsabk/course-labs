# Lab shell for lesson 22 of Internet & Networking Fundamentals: the troubleshooting checklist.
# Debian 13 (trixie), point release 13.8, slim variant, the same base as labs 01 to 03.
# Debian stable only receives security and bug fixes, so the tools behave the same on every rebuild.
FROM debian:13.8-slim

# Every tool from lessons 19 to 21: ping (iputils-ping), traceroute, ip (iproute2), dig and nslookup
# (bind9-dnsutils), curl 8.14.1 with the ca-certificates bundle, and openssl to read certificate dates.
RUN apt-get update \
    && apt-get install -y --no-install-recommends iputils-ping traceroute iproute2 bind9-dnsutils \
       curl ca-certificates openssl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /root
COPY break-it.sh check.sh ./
COPY trust-lab-ca.sh /usr/local/bin/trust-lab-ca
# Remove Windows line endings (git may add them on Windows) and make the scripts runnable.
RUN sed -i 's/\r$//' break-it.sh check.sh /usr/local/bin/trust-lab-ca \
    && chmod +x break-it.sh check.sh /usr/local/bin/trust-lab-ca

# Trust the lab's own certificate authority, then open the shell.
CMD ["bash", "-c", "trust-lab-ca; exec bash"]
