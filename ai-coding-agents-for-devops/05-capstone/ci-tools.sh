#!/usr/bin/env bash
# Installs the two tools the CI jobs need and the runner image does not list: Helm and kubeconform, at the versions
# of the lab bench (01-lab-setup). The workflow runs it as a step: ./ci-tools.sh
# For the job container's CPU (amd64, or arm64 on an Apple silicon Mac), it downloads the project's official Linux
# release, compares its SHA-256 hash with the checksum the project publishes next to it, which catches a broken or
# swapped download, and installs both programs into ~/.local/bin, which it adds to GITHUB_PATH for the next steps.
set -euo pipefail

HELM_VERSION=v4.3.3
KUBECONFORM_VERSION=v0.8.0
BIN="$HOME/.local/bin"

fail() { printf 'FAILED: %s\n' "$*" >&2; exit 1; }

case "$(uname -m)" in
  x86_64) ARCH=amd64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) fail "no Helm or kubeconform build for the CPU $(uname -m)" ;;
esac

# check FILE HASH: the SHA-256 hash of FILE must be HASH
check() {
  local actual
  actual="$(sha256sum "$1" | cut -d ' ' -f 1)"
  [ -n "$2" ] && [ "$actual" = "$2" ] || fail "$1 does not match its published checksum"
  echo "checksum OK: $1"
}

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$BIN"
cd "$tmp"

echo "== Helm $HELM_VERSION, linux-$ARCH"
helm_tgz="helm-$HELM_VERSION-linux-$ARCH.tar.gz"
curl -fsSLO "https://get.helm.sh/$helm_tgz"
curl -fsSLO "https://get.helm.sh/$helm_tgz.sha256sum"
check "$helm_tgz" "$(cut -d ' ' -f 1 "$helm_tgz.sha256sum")"
tar -xzf "$helm_tgz"
install -m 0755 "linux-$ARCH/helm" "$BIN/helm"

echo "== kubeconform $KUBECONFORM_VERSION, linux-$ARCH"
kc_tgz="kubeconform-linux-$ARCH.tar.gz"
release="https://github.com/yannh/kubeconform/releases/download/$KUBECONFORM_VERSION"
curl -fsSLO "$release/$kc_tgz"
curl -fsSLO "$release/CHECKSUMS"
check "$kc_tgz" "$(awk -v f="$kc_tgz" '$2 == f { print $1 }' CHECKSUMS)"
tar -xzf "$kc_tgz"
install -m 0755 kubeconform "$BIN/kubeconform"

echo "$BIN" >> "$GITHUB_PATH"
"$BIN/helm" version --short
"$BIN/kubeconform" -v
