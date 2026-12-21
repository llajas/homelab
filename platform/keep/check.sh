#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
if [ "${KEEP_OFFLINE:-0}" != 1 ]; then helm dependency update .; fi
helm lint .
helm template keep . -n keep > "$tmp/current"
# Build independent fixtures without mutating the checkout or passing schema-invalid nulls.
cp -R . "$tmp/chart"
yq -i 'del(.privateGateway, .investigation, .app-template.persistence.workflows,
  .app-template.controllers.api.containers.app.env.HERMES_TOKEN,
  .app-template.controllers.api.containers.app.env.KEEP_PROVIDERS,
  .app-template.controllers.api.containers.app.env.KEEP_WORKFLOWS_DIRECTORY)' "$tmp/chart/values.yaml"
helm template keep "$tmp/chart" -n keep > "$tmp/base"
helm template keep "$tmp/chart" -n keep --set privateGateway=keep-private-gateway > "$tmp/private"
helm template keep "$tmp/chart" -n keep -f investigation.yaml --set privateGateway=keep-private-gateway > "$tmp/opt"
# The shipping values must match a complete fixture, not a partial promotion.
has_gateway=$(yq 'has("privateGateway")' values.yaml)
if [ "$has_gateway" = true ]; then
  yq -e '.privateGateway | (tag == "!!str" and length > 0)' values.yaml >/dev/null
  helm template keep . -n keep --set privateGateway=keep-private-gateway > "$tmp/normalized"
  actual=normalized
  expected="private opt"
else
  actual=current
  expected=base
fi
# app-template can emit Services in either order. Keep duplicates and in-object list order.
for file in "$actual" $expected; do
  yq -o=json -I=0 '.' "$tmp/$file" > "$tmp/$file.json"
  LC_ALL=C sort "$tmp/$file.json" > "$tmp/$file.sorted"
done
matched=false
for file in $expected; do
  if cmp -s "$tmp/$actual.sorted" "$tmp/$file.sorted"; then matched=true; fi
done
if [ "$matched" != true ]; then echo 'Keep render does not match a complete fixture' >&2; exit 1; fi
if helm template keep . -n keep --set privateGateway=public-gateway > /dev/null 2> "$tmp/error"; then exit 1; fi
grep -q 'never public-gateway' "$tmp/error"
for render in "$tmp/current" "$tmp/base" "$tmp/private" "$tmp/opt"; do
  test "$(yq 'select(.kind=="Deployment" and .spec.template.spec.automountServiceAccountToken==false) | .metadata.name' "$render" | grep -c '^keep-')" = 2
  yq -e 'select(.kind=="ConfigMap" and .metadata.name=="keep-auth") | .data.AUTH_TYPE=="OIDC"' "$render" >/dev/null
  yq -e 'select(.kind=="ExternalSecret") | .spec.target.template.data.uri | contains("sslmode=verify-full")' "$render" >/dev/null
  grep -Fq 'homelab:webhook:$(INGEST_TOKEN)' "$render"
  test "$(yq 'select(.kind=="CiliumNetworkPolicy") | .spec.egress[] | select(.toEndpoints[0].matchLabels."k8s:io.kubernetes.pod.namespace"=="kanidm" and .toEndpoints[0].matchLabels."app.kubernetes.io/name"=="kanidm-http-bridge" and .toPorts[0].ports[0].port=="8080") | .toPorts[0].ports[0].protocol' "$render" | grep -cx TCP)" = 2
  if grep -Eq 'kind: (ClusterRole|RoleBinding|Secret)$|BEGIN .*PRIVATE KEY' "$render"; then exit 1; fi
done
if grep -Eq '^kind: (Gateway|HTTPRoute)$' "$tmp/base"; then exit 1; fi
if grep -Eq 'KEEP_PROVIDERS|keep-investigator|keep-workflows|HERMES_TOKEN' "$tmp/base" "$tmp/private"; then exit 1; fi
for render in "$tmp/private" "$tmp/opt"; do
  yq -e 'select(.kind=="Gateway") | (.metadata.namespace=="kube-system" and .metadata.name=="keep-private-gateway" and .metadata.labels."external-dns/public"==null and (.spec.listeners | length)==1 and .spec.listeners[0].hostname=="keep.lajas.tech" and .spec.listeners[0].allowedRoutes.namespaces.selector.matchLabels."kubernetes.io/metadata.name"=="keep")' "$render" >/dev/null
  yq -e 'select(.kind=="HTTPRoute") | (.spec.parentRefs[0].name=="keep-private-gateway" and .spec.rules[0].backendRefs[0].name=="keep-ui")' "$render" >/dev/null
done
grep -Fq 'http://keep-investigator.keep-investigator.svc.cluster.local:8080/investigate' "$tmp/opt"
yq -e 'select(.kind=="ConfigMap" and .metadata.name=="keep-workflows") | .data["honcho.yaml"] | from_yaml | .workflow.triggers[0].events | (length==1 and .[0]=="created")' "$tmp/opt" >/dev/null
test "$(yq -r .resolveOn files/rule.json)" = never
test "$(yq -r ".groupingCriteria[]" files/rule.json)" = service
yq -r .celQuery files/rule.json | grep -Fq labels.alertname
printf '%s\n' 'Keep pilot and opt-in workflow passed'
