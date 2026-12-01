#!/bin/bash
# Lab 04: adds the lab's own certificate authority (CA) to this shell's trusted list, the way your laptop
# trusts the public CAs. The web server makes the CA when it starts and leaves its certificate in
# /lab-state. Without this step, curl rejects every certificate of shop.lab.test, even the good one.
# The shell runs it when it starts, and ./break-it.sh runs it again.

for _ in $(seq 1 20); do
  if [ -s /lab-state/lab-ca.crt ]; then
    cp /lab-state/lab-ca.crt /usr/local/share/ca-certificates/lab-ca.crt
    update-ca-certificates >/dev/null 2>&1
    exit 0
  fi
  sleep 1
done
echo "warning: the lab's CA certificate is missing, so HTTPS checks of shop.lab.test will fail." >&2
echo "Leave the shell, run 'docker compose up -d dns web', then open the shell again." >&2
exit 1
