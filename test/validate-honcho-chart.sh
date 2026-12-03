#!/usr/bin/env sh
set -eu

chart=apps/honcho
values=test/fixtures/honcho-validation-values.yaml
rendered=$(mktemp)
trap 'rm -f "$rendered"' EXIT HUP INT TERM

helm lint "$chart"
# The fixture Secret is emitted only into this disposable render stream.
helm template honcho "$chart" --namespace honcho -f "$values" > "$rendered"

fail() {
  printf '%s\n' "$1" >&2
  exit 1
}

if grep -Eq '^kind: (HTTPRoute|Ingress|Role|RoleBinding|ClusterRole|ClusterRoleBinding)$|^  type: LoadBalancer$' "$rendered"; then
  fail "forbidden exposed or RBAC resource rendered"
fi

grep -A1 'name: CACHE_ENABLED' "$rendered" | grep -q 'value: "false"' || fail "CACHE_ENABLED is not false"
for workload in 'kind: Deployment' 'name: honcho-api' 'name: honcho-deriver' 'kind: StatefulSet' 'name: honcho-postgres'; do
  grep -q "$workload" "$rendered" || fail "missing required workload marker: $workload"
done

workloads=$(grep -Ec '^kind: (Deployment|StatefulSet)$' "$rendered")
[ "$workloads" -eq 3 ] || fail "expected exactly three workloads, found $workloads"

jobs=$(grep -c '^kind: Job$' "$rendered")
[ "$jobs" -eq 1 ] || fail "expected exactly one Job, found $jobs"
migrations=$(grep -c '^  name: honcho-migrate$' "$rendered")
[ "$migrations" -eq 1 ] || fail "expected exactly one honcho-migrate Job, found $migrations"
grep -B5 -A35 '^  name: honcho-migrate$' "$rendered" | grep -q '^kind: Job$' || fail "honcho-migrate is not a Job"
grep -A35 '^  name: honcho-migrate$' "$rendered" | grep -q 'scripts/provision_db.py' || fail "honcho-migrate does not provision the database"

automounts=$(grep -c 'automountServiceAccountToken: false' "$rendered")
[ "$automounts" -ge 5 ] || fail "service account token automount is not disabled everywhere"

policies=$(grep -c '^kind: NetworkPolicy$' "$rendered")
[ "$policies" -ge 4 ] || fail "NetworkPolicies are missing"

printf '%s\n' 'honcho chart render validation passed'
