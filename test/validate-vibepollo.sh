#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
chart=charts/vibepollo-access
render() {
  helm template vibepollo-access "$chart" -n vibepollo-access --set enabled=true \
    -f "$chart/values-sector-nu.yaml" -f "$chart/values-aku.yaml" "$@"
}

# Old per-host applications must never create a second listener during handoff.
for host in sector-nu aku; do
  legacy=$(helm template legacy "$chart" -f "$chart/values-$host.yaml")
  test -z "$legacy"
done
out=$(render)
contains() { printf '%s\n' "$out" | grep -Fq -- "$1"; }
contains 'type: LoadBalancer'
contains 'externalTrafficPolicy: Local'
# Home and VLAN 925 must pass both ingress filters.
contains 'loadBalancerSourceRanges: ["10.13.33.0/24","172.16.1.0/29"]' || {
  echo 'Expected only Home and VLAN 925 (172.16.1.0/29) on the LoadBalancer' >&2
  exit 1
}
contains '- ipBlock: {cidr: "10.13.33.0/24"}'
contains '- ipBlock: {cidr: "172.16.1.0/29"}'
if render --set-json 'clientCIDRs=[]' >/dev/null 2>&1; then exit 1; fi
contains 'external-dns.alpha.kubernetes.io/exclude: "true"'
contains 'external-dns.alpha.kubernetes.io/hostname: "aku.lajas.tech,sector-nu.lajas.tech"'
contains 'kind: NetworkPolicy'
contains 'kind: Certificate'
contains 'watched_directory: {path: /tls}'
if contains 'kind: HTTPRoute' || contains 'public-gateway'; then exit 1; fi
test "$(printf '%s\n' "$out" | grep -c verify_certificate_spki)" -eq 2
if render --set instances.aku.spki=bad >/dev/null 2>&1; then exit 1; fi
out=$(render --set instances.aku-02.ip=10.13.33.239 --set instances.aku-02.port=12001 \
  --set-string instances.aku-02.spki=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=)
contains 'domains: ["aku-02.lajas.tech"]'
contains 'port_value: 12001'
contains 'ports: [{protocol: TCP, port: 12001}]'
echo 'Private console render checks passed'
