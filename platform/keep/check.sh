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
yq -i 'del(.privateGateway, .investigation, .discordFamilies,
  .app-template.controllers.api.containers.discord,
  .app-template.controllers.api.containers.app.env.KEEP_EVENT_WORKERS,
  .app-template.controllers.api.containers.app.env.KEEP_PROVIDER_INFRA, .app-template.persistence.workflows,
  .app-template.controllers.api.containers.app.env.HERMES_TOKEN,
  .app-template.controllers.api.containers.app.env.KEEP_PROVIDERS,
  .app-template.controllers.api.containers.app.env.KEEP_WORKFLOWS_DIRECTORY)' "$tmp/chart/values.yaml"
helm template keep "$tmp/chart" -n keep > "$tmp/base"
helm template keep "$tmp/chart" -n keep --set privateGateway=keep-private-gateway > "$tmp/private"
helm template keep "$tmp/chart" -n keep -f investigation.yaml --set privateGateway=keep-private-gateway > "$tmp/opt"
# Compile the independent source and destination selections before checking either.
helm template keep "$tmp/chart" -n keep -f notifications.yaml --set privateGateway=keep-private-gateway > "$tmp/notify"
helm template keep "$tmp/chart" -n keep -f investigation.yaml -f notifications.yaml --set privateGateway=keep-private-gateway \
  --set-json 'discordFamilies=["unraid","honcho","cnpg","grafana","btrfs"]' > "$tmp/both"
if grep -Eq 'KEEP_EVENT_WORKERS|KEEP_PROVIDER_INFRA|keep-discord|discord.com' "$tmp/base" "$tmp/private" "$tmp/opt"; then exit 1; fi
for render in "$tmp/notify" "$tmp/both"; do
  # Keep's non-Redis event pool is local to each Gunicorn worker.
  if grep -qw REDIS "$render"; then exit 1; fi
  yq -e 'select(.kind=="Deployment" and .metadata.name=="keep-api") |
    select((.spec.replicas // 1)==1 and .spec.strategy.type=="Recreate") |
    .spec.template.spec.containers[] | select(.args[0]=="gunicorn" and (.args | join(" ") | contains(" --workers 1 "))) |
    .env[] | select(.name=="KEEP_EVENT_WORKERS") | .value=="1"' "$render" >/dev/null
  yq -e 'select(.kind=="ConfigMap" and .metadata.name=="keep-workflows") | .data["discord.yaml"] | from_yaml | .workflow.triggers[0].only_on_change | (length==1 and .[0]=="status")' "$render" >/dev/null
  yq -e 'select(.kind=="ConfigMap" and .metadata.name=="keep-workflows") | .data["discord.yaml"] | from_yaml | .workflow.triggers[0].cel' "$render" > "$render.cel"
  grep -Fq '"UnraidArrayHealth"' "$render.cel"
  yq -e 'select(.kind=="Deployment" and .metadata.name=="keep-api") | .spec.template.spec.containers[] | select(.name=="discord") | .env[] | select(.name=="DISCORD_HOOK") | .valueFrom.secretKeyRef.name=="keep-discord"' "$render" >/dev/null
  yq -e 'select(.kind=="CiliumNetworkPolicy" and .metadata.name=="keep-api") | .spec.egress[] | select(.toFQDNs[0].matchName=="discord.com") | .toPorts[0].ports[0].port=="443"' "$render" >/dev/null
done
grep -q 'honcho.yaml:' "$tmp/both"
if grep -q 'honcho.yaml:' "$tmp/notify"; then exit 1; fi
for alert in HonchoApiUnavailable CNPGPrimaryUnavailable KubePodCrashLooping 'BTRFS I/O Error on Unraid'; do
  grep -Fq "\"$alert\"" "$tmp/both.cel"
  if grep -Fq "\"$alert\"" "$tmp/notify.cel"; then exit 1; fi
done
if helm template keep "$tmp/chart" -n keep -f notifications.yaml --set privateGateway=keep-private-gateway \
  --set-json 'discordFamilies=["unraid","unknown"]' >/dev/null 2> "$tmp/error"; then exit 1; fi
grep -q 'unknown Discord family' "$tmp/error"
# Remove the managed file and restart with the mount present before retiring the provider.
helm template keep "$tmp/chart" -n keep -f notifications.yaml --set-json 'discordFamilies=[]' --set privateGateway=keep-private-gateway > "$tmp/retire"
yq -e 'select(.kind=="ConfigMap" and .metadata.name=="keep-workflows") | (.kind=="ConfigMap" and (.data | length)==0)' "$tmp/retire" >/dev/null
if grep -Eq 'discord.yaml:|matchName: discord.com' "$tmp/retire"; then exit 1; fi
# Outage detection must survive staging and retiring the Keep notification workflow.
for file in current base private opt notify both retire; do
  yq -e 'select(.kind=="PrometheusRule" and .metadata.name=="keep-watchdog") |
    .metadata.namespace=="grafana" and .spec.groups[0].rules[0].alert=="KeepUnavailable"' "$tmp/$file" >/dev/null
  yq -e 'select(.kind=="AlertmanagerConfig" and .metadata.name=="keep-watchdog") |
    .metadata.namespace=="grafana" and .spec.route.receiver==.spec.receivers[0].name and
    (.spec.route.matchers | map(.name + .matchType + .value) | sort | join(","))=="alertname=KeepUnavailable,service=keep" and
    .spec.receivers[0].webhookConfigs==null and .spec.receivers[0].discordConfigs[0].sendResolved==true and
    .spec.receivers[0].discordConfigs[0].apiURL.name=="grafana-onepassword" and
    .spec.receivers[0].discordConfigs[0].apiURL.key=="credential"' "$tmp/$file" >/dev/null
done
# The shipping values must match a complete fixture, not a partial promotion.
has_gateway=$(yq 'has("privateGateway")' values.yaml)
if [ "$has_gateway" = true ]; then
  yq -e '.privateGateway | (tag == "!!str" and length > 0)' values.yaml >/dev/null
  helm template keep . -n keep --set privateGateway=keep-private-gateway > "$tmp/normalized"
  actual=normalized
  expected="private opt"
  if yq -e 'has("discordFamilies")' values.yaml >/dev/null; then
    yq '{"discordFamilies": .discordFamilies}' values.yaml > "$tmp/selection.yaml"
    for file in notify both; do
      extra=''
      if [ "$file" = both ]; then extra='-f investigation.yaml'; fi
      helm template keep "$tmp/chart" -n keep $extra -f notifications.yaml -f "$tmp/selection.yaml" --set privateGateway=keep-private-gateway > "$tmp/$file-live"
    done
    expected="notify-live both-live"
  fi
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
