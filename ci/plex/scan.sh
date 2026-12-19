#!/bin/sh
set -eu
[ "$(wc -l < .plex-images)" -eq 4 ] || exit 1
failed=0
while IFS= read -r image; do
  echo "Scanning linux/amd64 $image"
  trivy image --image-src remote --platform linux/amd64 --no-progress --scanners vuln \
    --severity HIGH,CRITICAL --exit-code 1 "$image" </dev/null || failed=1
done < .plex-images
exit "$failed"
