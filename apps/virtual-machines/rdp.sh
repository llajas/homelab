#!/usr/bin/env bash
# Run inside the active Plasma session as desktop, not root.
set -euo pipefail
[[ $(id -un) == desktop ]]
host=${1:?Pass the VM DNS name}
[[ $host =~ ^[a-z0-9-]+\.vm\.lajas\.tech$ ]]
umask 077
dir=$HOME/.local/share/krdpserver
mkdir -p "$dir"
if [[ ! -e $dir/host.key && ! -e $dir/host.crt ]]; then
  openssl req -x509 -newkey rsa:3072 -nodes -days 365 -subj "/CN=$host" -addext "subjectAltName=DNS:$host" -addext "extendedKeyUsage=serverAuth" -keyout "$dir/host.key" -out "$dir/host.crt" -quiet
fi
openssl x509 -in "$dir/host.crt" -noout -checkhost "$host" -fingerprint -sha256
setting() { kwriteconfig6 --file krdpserverrc --group General --key "$1" "$2"; }
setting AutogenerateCertificates false
setting Certificate "$dir/host.crt"
setting CertificateKey "$dir/host.key"
setting SystemUserEnabled true
setting Autostart true
systemctl --user enable --now app-org.kde.krdpserver.service
