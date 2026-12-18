#!/bin/sh
set -eu
chart=apps/plex-apps
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
helm lint "$chart"
helm template plex-apps "$chart" --namespace plex-apps > "$work/default"
if grep -q '^# Source: plex-apps/templates/radarr-backfill.yaml$' "$work/default"; then
  echo 'backfill unexpectedly present by default' >&2; exit 1
fi
for mode in hold run; do
  run=false; [ "$mode" = run ] && run=true
  helm template plex-apps "$chart" --namespace plex-apps --set radarrBackfill.enabled=true --set radarrBackfill.run="$run" --show-only templates/radarr-backfill.yaml > "$work/$mode"
  grep -q '^kind: PersistentVolumeClaim$' "$work/$mode"
  grep -q '^kind: Deployment$' "$work/$mode"
  grep -q 'Prune=false,Delete=false' "$work/$mode"
  grep -q 'automountServiceAccountToken: false' "$work/$mode"
  grep -q 'subPath: backfill/radarr-staging' "$work/$mode"
  grep -q 'claimName: plex-apps-cifs-plex-media' "$work/$mode"
  grep -q 'claimName: radarr-backfill-config' "$work/$mode"
  ! grep -Eq '^kind: (Service|Ingress|CronJob|Job)$' "$work/$mode"
done
grep -q '^  replicas: 0$' "$work/hold"
grep -q '^  replicas: 1$' "$work/run"
sed 's/^  replicas: [01]$/  replicas: N/' "$work/hold" > "$work/hold.normalized"
sed 's/^  replicas: [01]$/  replicas: N/' "$work/run" > "$work/run.normalized"
cmp "$work/hold.normalized" "$work/run.normalized"
echo 'Radarr backfill Helm safety checks passed'
