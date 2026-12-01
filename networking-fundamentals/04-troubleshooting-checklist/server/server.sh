#!/bin/bash
# The two servers of lab 04 (Internet & Networking Fundamentals), run from one image:
#   server.sh dns   dnsmasq, the DNS server for the lab.test names, on port 53 (10.77.0.53)
#   server.sh web   nginx, the HTTPS site https://shop.lab.test, on port 443 (10.77.0.80)
# Both watch /lab-state/.fault, which ./break-it.sh in the lab shell writes, and restart their server
# set up to match: healthy (none) or with one fault (dns, port, tls or http).
# Spoiler: this file shows how each fault is made, so finish the lab before you read on.
set -u

role=${1:-}
STATE=/lab-state
WEB_IP=${WEB_IP:-10.77.0.80}
PKI=/etc/lab/pki
LIVE=/etc/lab/live
pid=""

case $role in
  dns|web) ;;
  *) echo "usage: server.sh dns|web" >&2; exit 2 ;;
esac

stop_server() {
  if [ -n "$pid" ]; then
    kill "$pid" 2>/dev/null
    wait "$pid" 2>/dev/null
    pid=""
  fi
}
trap 'stop_server; exit 0' TERM INT

make_certs() {
  # A private certificate authority (CA) that only this lab trusts, and two certificates for
  # shop.lab.test signed by it: a good one, valid for a year, and one that expired yesterday.
  # The keys stay inside this container; only the CA's certificate goes to /lab-state.
  [ -s "$PKI/ca.key" ] && return 0
  mkdir -p "$PKI"
  cd "$PKI" || exit 1
  cat > ca.cnf <<'EOF'
[req]
distinguished_name = dn
prompt = no
x509_extensions = ca_ext
[dn]
CN = Lab Test CA
[ca_ext]
basicConstraints = critical,CA:TRUE
keyUsage = critical,keyCertSign,cRLSign
subjectKeyIdentifier = hash
EOF
  cat > shop.ext <<'EOF'
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = serverAuth
subjectAltName = DNS:shop.lab.test
EOF
  openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out ca.key
  openssl req -x509 -new -config ca.cnf -key ca.key -days 3650 -out ca.crt
  openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out shop.key
  openssl req -new -key shop.key -subj "/CN=shop.lab.test" -out shop.csr
  openssl x509 -req -in shop.csr -CA ca.crt -CAkey ca.key -set_serial "0x$(openssl rand -hex 8)" \
    -days 365 -extfile shop.ext -out good.crt
  # -not_before and -not_after set both dates by hand; Debian 13's OpenSSL 3.5 has them.
  openssl x509 -req -in shop.csr -CA ca.crt -CAkey ca.key -set_serial "0x$(openssl rand -hex 8)" \
    -not_before "$(date -u -d '91 days ago' +%Y%m%d%H%M%SZ)" \
    -not_after "$(date -u -d '1 day ago' +%Y%m%d%H%M%SZ)" \
    -extfile shop.ext -out expired.crt
  cd / || exit 1
}

start_dns() {   # $1: the fault
  mkdir -p /etc/lab
  if [ "$1" = dns ]; then
    : > /etc/lab/hosts                                   # fault: no A record for shop.lab.test
  else
    echo "$WEB_IP shop.lab.test" > /etc/lab/hosts
  fi
  # --local=/lab.test/ answers lab.test names from the hosts file only (NXDOMAIN when a name is
  # missing). Every other name goes on to Docker's DNS server, from this container's /etc/resolv.conf.
  dnsmasq --keep-in-foreground --conf-file=/dev/null --pid-file=/run/lab-dnsmasq.pid \
    --no-hosts --addn-hosts=/etc/lab/hosts --local=/lab.test/ --local-ttl=300 --log-facility=- &
  pid=$!
}

start_web() {   # $1: the fault
  mkdir -p "$LIVE"
  if [ "$1" = tls ]; then
    cp "$PKI/expired.crt" "$LIVE/cert.pem"               # fault: the certificate expired yesterday
  else
    cp "$PKI/good.crt" "$LIVE/cert.pem"
  fi
  if [ "$1" = http ]; then
    echo 'location / { return 503; }' > "$LIVE/site.conf"   # fault: the site answers 503
  else
    echo 'location / { return 200 "Welcome to shop.lab.test\n"; }' > "$LIVE/site.conf"
  fi
  if [ "$1" = port ]; then
    return 0                                             # fault: nginx stays stopped, port 443 is closed
  fi
  nginx -c /etc/lab/nginx.conf -g 'daemon off;' &
  pid=$!
}

mkdir -p "$STATE"
if [ "$role" = web ]; then
  make_certs
  cp "$PKI/ca.crt" "$STATE/lab-ca.crt.new" && mv "$STATE/lab-ca.crt.new" "$STATE/lab-ca.crt"
fi

applied="(start)"
while :; do
  line=$(cat "$STATE/.fault" 2>/dev/null || true)   # "NONCE BASE64-FAULT", or nothing yet
  if [ "$line" != "$applied" ]; then
    nonce=${line%% *}
    fault=$(printf '%s' "${line#* }" | base64 -d 2>/dev/null || true)
    case $fault in
      dns|port|tls|http) ;;
      *) fault=none ;;
    esac
    stop_server
    "start_$role" "$fault"
    sleep 1                                           # give the server a moment to open its port
    if [ -n "$pid" ] && ! kill -0 "$pid" 2>/dev/null; then
      echo "[$role] the server did not start; trying again" >&2
      pid=""
      sleep 2
      continue
    fi
    printf '%s\n' "$nonce" > "$STATE/$role.ready.new" && mv "$STATE/$role.ready.new" "$STATE/$role.ready"
    echo "[$role] ready"
    applied=$line
  elif [ -n "$pid" ] && ! kill -0 "$pid" 2>/dev/null; then
    echo "[$role] the server stopped; starting it again" >&2
    pid=""
    applied="(restart)"
    continue
  fi
  sleep 1
done
