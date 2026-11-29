# OpenShell

Argo CD discovers this application through the `ai/*` ApplicationSet. The
upstream Helm chart is pinned to `v0.1.10`; the OpenShell Service remains
`ClusterIP`. A dedicated Cilium Gateway serves only its gRPC endpoint at
`openshell.lajas.tech` on the private LAN/VPN. There is no WAN forwarding,
Cloudflare route, public DNS record, or annotation on the GRPCRoute. Kubernetes
sandbox user namespaces are enabled on K3s `v1.36.6+k3s1`.

The chart requires the Agent Sandbox controller/CRD and enforced Kubernetes
NetworkPolicies. The pinned Agent Sandbox controller is already deployed in
`agent-sandbox-system`, and live Cilium configuration has
`enable-k8s-networkpolicy: "true"`. The chart's `agentSandbox.preflight` checks
for the API during installation.

## Identity provider

Keycloak at `keycloak.lajas.tech` brokers authentication to Kanidm. The private
`homelab-identity` repository owns the confidential `openshell-broker` client,
its exact Keycloak callback URI, OpenShell access groups, and the
`openid`/`groups` scopes. Apply that repository first: its trusted `main` apply
publishes the client secret to
`homelab-kanidm-openshell-broker-oidc-client-secret`; the Keycloak chart reads
the item through the global-secrets store before the pod starts.

Keycloak imports the `openshell` realm on first startup. Its Kanidm group
mappers translate upstream group SPNs into the exact `groups` claim values
OpenShell expects. Startup import skips an existing realm, so future realm
changes require an explicit update through Keycloak's Admin API.

The pinned Kanidm Terraform provider does not expose the localhost-redirect
setting required by the OpenShell CLI's loopback PKCE callback. The identity
repository manages this property through Terraform and enables it during the
trusted `main` apply; do not change it with an untracked command.

The gateway validates the `groups` claim produced by Keycloak. Add intended
users to Kanidm groups `openshell_users` and/or `openshell_admins`; Keycloak
maps those memberships to the OpenShell role values. Platform admins bypass
workspace membership checks, so restrict `openshell_admins` to trusted
operators. The groups and upstream client are managed in the identity
repository.

The gateway stores provider credentials as Kubernetes Secrets in the dedicated
`openshell-credentials` namespace. Its generated Role is confined to that
namespace. The chart also creates a ClusterRole for `tokenreviews.create` and
read-only node access, required by the Kubernetes driver.

## Internal TLS

The OpenShell Service uses the chart's built-in PKI for gateway-to-sandbox TLS.
The private Cilium Gateway has a separate cert-manager private CA and a leaf
certificate for `openshell.lajas.tech`; a `BackendTLSPolicy` re-encrypts traffic
to the OpenShell Service and validates it with the chart-generated backend CA.
The CLI trusts the private Gateway CA from the `openshell-gateway-ca` Secret.
Neither CA is stored in Git, and no Cloudflare certificate or route is used.

## Connect the CLI

The CLI binary is installed from the dotfiles `.chezmoiexternal.yaml`. For the
private hostname, Pi-hole DNS, and headless CloudKey/Mac browser setup, see the
[OpenShell CLI access how-to](../../docs/how-to-guides/openshell-cli-access.md)
and its [private Gateway decision](../../docs/reference/architecture/decision-records.md#keep-openshell-on-a-private-grpc-gateway-hostname).
