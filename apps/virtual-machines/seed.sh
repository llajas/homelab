#!/usr/bin/env bash
set -euo pipefail
name=${2-arch-desktop}
if (( $# > 2 )) || [[ ! $name =~ ^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$ ]]; then
  echo 'usage: seed.sh [public-key-file [guest-name]]' >&2
  exit 2
fi
key=$(cut -d" " -f1,2 -- "${1:-$HOME/.ssh/id_ed25519.pub}")
[[ $key =~ ^[a-zA-Z0-9@._+-]+\ [a-zA-Z0-9+/]+=*$ ]] || { echo 'expected one SSH public key' >&2; exit 2; }
ssh-keygen -lf /dev/stdin <<< "$key" >/dev/null
kubectl -n virtual-machines create secret generic "${name}-seed" --from-file=userdata=/dev/stdin <<EOF
#cloud-config
disable_root: true
ssh_pwauth: false
users:
  - name: arch
    shell: /bin/bash
    lock_passwd: true
    groups: [wheel]
    sudo: ["ALL=(ALL) NOPASSWD:ALL"]
    ssh_authorized_keys:
      - $key
  - name: desktop
    shell: /bin/bash
    lock_passwd: true
growpart:
  mode: auto
  devices: ["/"]
resize_rootfs: true
EOF
