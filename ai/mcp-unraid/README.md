# Unraid MCP

Private, read-only [Unraid MCP](https://github.com/tarakanof/Unraid-MCP) v0.14.0 uses Unraid's GraphQL API; no SSH or host mounts. Only Hermes may reach the ClusterIP service. Mutations, dangerous operations and raw GraphQL are explicitly disabled; use a dedicated Unraid guest/read-only API key. `/health` is a process probe, not a downstream authorization check. No external route is created.

## Required before activation

1. Confirm the Unraid GraphQL API version is compatible and that an HTTPS URL with a trusted certificate resolves directly to `10.33.0.5:443` from the cluster. This address comes from `apps/lan/values.yaml`; the API's TLS endpoint, routing and certificate are **not verified**. Cilium permits only that IP and port. Configure a trusted CA if needed; do not disable TLS verification.
2. Create a dedicated guest/read-scoped API key in the Unraid UI (Settings → Management Access → API Keys). No SSH is required.
3. Create a 1Password item with fields `UNRAID_API_URL` (the verified HTTPS GraphQL URL) and `UNRAID_API_KEY` (the guest key), then add an actual `OnePasswordItem` referencing the item to this chart with metadata name `mcp-unraid-upstream`. No item ID is guessed here.
4. Create a separate 1Password item with a cryptographically random bearer token of at least 32 characters in field `UNRAID_MCP_BEARER_TOKEN`. Add `OnePasswordItem` resources pointing to the **same** item named `mcp-unraid-auth` in both `mcp-unraid` and `hermes-agent` namespaces. No credential values belong in Git. Until these resources are added, the MCP pod cannot start. The Hermes reference is optional to avoid breaking the existing agent before provisioning.
5. Merge only after the preceding follow-up is ready and approval obtained. Merging the Hermes values change restarts the Hermes gateway, including any conversation using it. The ClusterIP bearer connection is HTTP, not encrypted in transit; network policy is a restriction, not encryption. Use in-cluster transport TLS if that threat model requires it.
6. After reconciliation, verify image/pod readiness, DNS, connectivity and policy in both directions; then `hermes mcp list`, `hermes mcp test unraid`, and perform one harmless read-only tool call. Confirm the discovered set has no mutation/raw-query tools and the guest key is sufficiently scoped. A health response alone does not verify Unraid access.

The pinned image is the Docker Hub multi-architecture 0.14.0 manifest. Keep `UNRAID_MCP_ALLOWED_HOSTS` and the Hermes URL aligned with the Service DNS name. Changes in Unraid's IP, HTTPS port, DNS or CA need a corresponding policy/configuration update.
