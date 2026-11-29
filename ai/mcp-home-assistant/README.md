# mcp-home-assistant

Deploys `ghcr.io/homeassistant-ai/ha-mcp:9.3.0` in OAuth 2.1 mode at
`https://mcp-home-assistant.lajas.tech/mcp`. OpenCode and Hermes each complete
their own OAuth consent flow and provide their own Home Assistant long-lived
access token. The server sets `HOMEASSISTANT_TOKEN=oauth-mode-token`, HA-MCP's
OAuth-mode sentinel rather than a shared Home Assistant credential.

OAuth client registrations and signing state persist on a Longhorn PVC mounted
at `/home/mcpuser/.ha-mcp`. The server runs with `READ_ONLY_MODE=true`, disables
its settings UI, and Cilium limits backend egress to DNS and the Home Assistant
Service on TCP 8123.

The HTTPS route uses the existing `public-gateway` VIP and is excluded from
Cloudflare ExternalDNS; local DNS controllers can still publish it for LAN/VPN
clients. Cloudflared's existing `*.lajas.tech` rule remains unchanged, so this
hostname follows that wildcard route if DNS directs a request through the
tunnel. The route covers `/` because OAuth discovery, registration,
authorization, and token endpoints are separate from `/mcp`.

Validate with:

```bash
helm dependency build ai/mcp-home-assistant
helm lint ai/mcp-home-assistant
helm template mcp-home-assistant ai/mcp-home-assistant --namespace mcp-home-assistant
```
