#!/usr/bin/env bash
# Pinned mt-silver client. Update with the KubeVirt operator.
set -euo pipefail
[[ $(uname -sm) == "Linux aarch64" ]] || exit 1
version=v1.10.0
sha=4295a93ec83fef3a236fdc2e2aa2bd45eebafc43070411f370678a21399984a5
bin="$HOME/.local/bin"
mkdir -p "$bin"
verify() { printf "%s  %s\n" "$sha" "$1" | sha256sum --check --status; }
if [[ -f $bin/virtctl ]] && verify "$bin/virtctl"; then
  chmod 755 "$bin/virtctl"
  exit 0
fi
tmp=$(mktemp "$bin/.virtctl.XXXXXXXX")
trap "rm -f -- \"\$tmp\"" EXIT
curl -fsSL --proto "=https" --proto-redir "=https" "https://github.com/kubevirt/kubevirt/releases/download/$version/virtctl-$version-linux-arm64" -o "$tmp"
verify "$tmp"
chmod 755 "$tmp"
mv -f "$tmp" "$bin/virtctl"
