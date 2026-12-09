#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
chart="$root/ai/mcp-unraid"
helm lint "$chart"
manifest="$(helm template mcp-unraid "$chart" --namespace mcp-unraid)"
for needle in 'kind: Deployment' 'kind: Service' 'kind: CiliumNetworkPolicy' 'automountServiceAccountToken: false' 'UNRAID_MCP_ALLOW_MUTATIONS' 'UNRAID_MCP_ALLOW_DANGEROUS' 'UNRAID_MCP_ALLOW_RAW_QUERY' 'UNRAID_API_KEY' 'UNRAID_MCP_BEARER_TOKEN' 'readOnlyRootFilesystem: true' '10.33.0.5/32'; do
  if ! grep -Fq "$needle" <<< "$manifest"; then printf 'Missing: %s\n' "$needle" >&2; exit 1; fi
done
for flag in UNRAID_MCP_ALLOW_MUTATIONS UNRAID_MCP_ALLOW_DANGEROUS UNRAID_MCP_ALLOW_RAW_QUERY; do
  if ! grep -A1 -F -- "- name: $flag" <<< "$manifest" | grep -Fq 'value: "false"'; then
    printf 'Unsafe or missing flag: %s\n' "$flag" >&2; exit 1
  fi
done
if grep -Eq '^kind: (Ingress|HTTPRoute|ClusterRole|ClusterRoleBinding)$' <<< "$manifest"; then echo 'Unexpected public route or cluster RBAC' >&2; exit 1; fi
printf 'mcp-unraid render checks passed\n'
