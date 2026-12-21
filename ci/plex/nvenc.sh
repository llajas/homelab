#!/bin/sh
# Inside PMS as abc, after idle check. Only raw video leaves stdout.
set -eu
d=$(mktemp -d /transcode/plexcheck.XXXXXXXX)
trap 'rm -f "$d/out.h264"; rmdir "$d"' EXIT
cd "$d"
timeout 25 env -i PATH=/usr/local/bin:/usr/bin:/bin PMS_SERVICE=clusterplex-pms \
  ORCHESTRATOR_URL=http://clusterplex-orchestrator:3500 LOCAL_RELAY_ENABLED=1 \
  TRANSCODER_VERBOSE=0 TRANSCODE_OPERATING_MODE=remote \
  '/usr/lib/plexmediaserver/Plex Transcoder' -hide_banner -loglevel error \
  -f rawvideo -pixel_format yuv420p -video_size 256x256 -framerate 10 -i /dev/zero \
  -frames:v 10 -c:v h264_nvenc -f h264 "$d/out.h264" >/dev/null 2>&1
cat "$d/out.h264"
