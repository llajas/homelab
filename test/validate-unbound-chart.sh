#!/usr/bin/env bash
set -euo pipefail
chart="$(cd "$(dirname "$0")/.." && pwd)/apps/unbound"
helm="${HELM:-helm}"
for port in 53 5353; do
  for metrics in false true; do
    rendered="$("$helm" template unbound "$chart" --set "containers.unbound.serverPort=$port" --set "metrics.enabled=$metrics")"
    normalized="$(tr '\n' ' ' <<< "$rendered" | tr -s ' ')"
    grep -Fq -- "-p $port @127.0.0.1 health.check.unbound. A | grep -Fxq 127.0.0.1" <<< "$normalized"
    grep -Fq -- "-p $port @127.0.0.1 cloudflare.com. A | grep -Eq '^[0-9]+(\\.[0-9]+){3}\$'" <<< "$normalized"
    grep -Fq -- "containerPort: $port" <<< "$rendered"
    grep -Fq -- "port: $port" <<< "$rendered"
    echo "PASS: port=$port metrics=$metrics"
  done
done
