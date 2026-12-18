#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
image=docker.io/dtarakanov/unraid-mcp:0.15.0@sha256:f38162eefbcada6d0499bfb38c934694524ea827885515fc5f25315c84663e4c
for file in server.py peers server.crt server.key client-ca.crt api-key bearer; do
  [[ -s $file && -f $file && ! -L $file ]] || { echo "Invalid $file" >&2; exit 1; }
done
for file in api-key bearer server.key; do
  [[ $(stat -c '%u:%a' "$file") == 10001:400 ]] || { echo "Expected UID 10001 mode 0400: $file" >&2; exit 1; }
done
mounts=()
for file in server.py peers server.crt server.key client-ca.crt api-key bearer; do
  mounts+=(--mount "type=bind,src=$PWD/$file,dst=/run/unraid/$file,readonly")
done
exec docker run -d --name unraid-mcp --restart unless-stopped --network host \
  --user 10001:10001 --read-only --cap-drop ALL --security-opt no-new-privileges \
  --pids-limit 96 --memory 256m --cpus 1 --no-healthcheck \
  "${mounts[@]}" --entrypoint python "$image" -IB /run/unraid/server.py
