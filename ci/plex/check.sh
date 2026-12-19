#!/bin/sh
set -eu
test ! -e /var/run/secrets/kubernetes.io/serviceaccount || exit 1
export DEBIAN_FRONTEND=noninteractive
apt-get -qq -o Acquire::Retries=3 update
apt-get -qq -o Acquire::Retries=3 install -y --no-install-recommends ca-certificates skopeo umoci python3-yaml file binutils proot >/dev/null
work=$(mktemp -d)
python3 ci/plex/images.py ci/plex/candidate.txt apps/clusterplex/values.yaml "$work"
cp "$work/images" .plex-images
sh ci/plex/prepare.sh "$work"
timeout 240 python3 ci/plex/probe.py "$work"
