#!/usr/bin/env bash
set -euo pipefail
key=$(cut -d" " -f1,2 "${1:-$HOME/.ssh/id_ed25519.pub}")
ssh-keygen -lf /dev/stdin <<< "$key" >/dev/null
kubectl -n virtual-machines create secret generic arch-desktop-seed --from-file=userdata=/dev/stdin <<EOF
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
