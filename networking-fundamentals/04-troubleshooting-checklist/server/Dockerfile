# The lab's two servers for lesson 22 of Internet & Networking Fundamentals, in one image:
# compose.yaml runs it twice, as "server.sh dns" (dnsmasq) and "server.sh web" (nginx).
# Debian 13 (trixie), point release 13.8, slim variant, the same base as the lab shell.
FROM debian:13.8-slim

# dnsmasq-base: a small DNS server, without the system service the dnsmasq package adds.
# nginx: the web server for https://shop.lab.test. openssl: makes the lab's CA and certificates.
RUN apt-get update \
    && apt-get install -y --no-install-recommends dnsmasq-base nginx openssl \
    && rm -rf /var/lib/apt/lists/*

COPY server.sh /usr/local/bin/server.sh
COPY nginx.conf /etc/lab/nginx.conf
# Remove Windows line endings (git may add them on Windows) and make the script runnable.
RUN sed -i 's/\r$//' /usr/local/bin/server.sh /etc/lab/nginx.conf \
    && chmod +x /usr/local/bin/server.sh

ENTRYPOINT ["/usr/local/bin/server.sh"]
