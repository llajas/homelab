#!/bin/sh
set -eu
cd "$1"
for role in pms worker; do
  root=$role/runtime
  cp -a plex/rootfs "$root"
  cp -a "$role/rootfs/." "$root/"
  mkdir -p "$root/usr/share/misc"
  (cd "$root/app" && npm ci --omit=dev --ignore-scripts --no-fund --no-audit)
  cp /usr/local/bin/node "$root/usr/local/bin/"
  cp /usr/bin/file /usr/bin/strings "$root/usr/bin/"
  cp -L /usr/lib/x86_64-linux-gnu/libbfd-*-system.so /usr/lib/x86_64-linux-gnu/libsframe.so.1 /usr/lib/x86_64-linux-gnu/libmagic.so.1 "$root/usr/lib/x86_64-linux-gnu/"
  cp -L /usr/share/misc/magic.mgc "$root/usr/share/misc/"
  mkdir -p "$root/config" "$root/codecs" "$root/job"
  chroot "$root" /bin/bash -ec 'bash -e /etc/s6-overlay/s6-rc.d/3-install-*/run'
  touch "$root/dev/null"
  chown node:node "$root/dev/null" "$root/config" "$root/codecs" "$root/job" "$root/tmp"
done
# No external codecs required for the PCM probe. Do not download the whole catalog.
: >worker/runtime/app/codecs.txt
# Plex's loader requires procfs. Use the disposable step for the worker;
# never mount a host directory, a runtime socket or any real media.
chmod 755 . worker pms
for path in /app /codecs /job /usr/lib/plexmediaserver; do
  ln -sT "$PWD/worker/runtime$path" "$path"
done
