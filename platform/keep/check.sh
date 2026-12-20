#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
helm dependency update .
helm lint .
helm template keep . -n keep > "$tmp/base"
helm template keep . -n keep -f investigation.yaml --set privateGateway=lab-internal > "$tmp/opt"
for render in "$tmp/base" "$tmp/opt"; do
  test "$(yq 'select(.kind=="Deployment" and .spec.template.spec.automountServiceAccountToken==false) | .metadata.name' "$render" | grep -c '^keep-')" = 2
  yq -e 'select(.kind=="ConfigMap" and .metadata.name=="keep-auth") | .data.AUTH_TYPE=="OIDC"' "$render" >/dev/null
  yq -e 'select(.kind=="ExternalSecret") | .spec.target.template.data.uri | contains("sslmode=verify-full")' "$render" >/dev/null
  grep -Fq 'homelab:webhook:$(INGEST_TOKEN)' "$render"
  if grep -Eq 'kind: (ClusterRole|RoleBinding|Secret)$|BEGIN .*PRIVATE KEY' "$render"; then exit 1; fi
done
if grep -Eq '^kind: HTTPRoute|KEEP_PROVIDERS|keep-investigator-trigger' "$tmp/base"; then exit 1; fi
yq -e 'select(.kind=="HTTPRoute") | .spec.rules[0].backendRefs[0].name=="keep-ui"' "$tmp/opt" >/dev/null
yq -e 'select(.kind=="ConfigMap" and .metadata.name=="keep-workflows") | .data["honcho.yaml"] | from_yaml | .workflow.triggers[0].events | (length==1 and .[0]=="created")' "$tmp/opt" >/dev/null
test "$(yq -r .resolveOn files/rule.json)" = never
test "$(yq -r ".groupingCriteria[]" files/rule.json)" = service
yq -r .celQuery files/rule.json | grep -Fq labels.alertname
printf '%s\n' 'Keep pilot and opt-in workflow passed'
