# mcp-home-assistant

Deploys `ghcr.io/homeassistant-ai/ha-mcp:9.3.0` in OAuth 2.1 mode at
`https://mcp-home-assistant.lajas.tech/mcp`. OpenCode and Hermes each complete
their own OAuth consent flow and provide their own Home Assistant long-lived
access token. The server sets `HOMEASSISTANT_TOKEN=oauth-mode-token`, HA-MCP's
OAuth-mode sentinel rather than a shared Home Assistant credential. The raw
Home Assistant token is not accepted as the MCP `Authorization` bearer; each
client uses its own HA-MCP OAuth bearer after consent.

OAuth client registrations and signing state persist on a Longhorn PVC mounted
at `/home/mcpuser/.ha-mcp`. The server runs with `READ_ONLY_MODE=false` to permit authenticated clients to manage Home Assistant,
disables its settings UI, and Cilium limits backend egress to DNS and the Home Assistant
Service on TCP 8123.

The HTTPS route uses the existing `public-gateway` VIP and is excluded from
Cloudflare ExternalDNS; local DNS controllers can still publish it for LAN/VPN
clients. Cloudflared's `*.lajas.tech` wildcard remains unchanged, so the route
can be reached through the tunnel if DNS directs the hostname there. The route
covers `/` because OAuth discovery, registration, authorization, and token
endpoints are separate from `/mcp`.

OpenCode and Hermes connect to the MCP over the HTTPS Gateway hostname. On
first use, each client completes its own OAuth consent flow in a browser; that
browser must be able to resolve and reach `mcp-home-assistant.lajas.tech` and
the user must provide a Home Assistant long-lived access token during consent.
The HTTPRoute targets the ClusterIP Service on port 8086; the Service itself
remains cluster-only.

Validate with:

```bash
helm dependency build ai/mcp-home-assistant
helm lint ai/mcp-home-assistant
helm template mcp-home-assistant ai/mcp-home-assistant --namespace mcp-home-assistant
```
