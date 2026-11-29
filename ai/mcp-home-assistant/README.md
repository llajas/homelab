# mcp-home-assistant

Deploys `ghcr.io/homeassistant-ai/ha-mcp:9.3.0` in OAuth 2.1 mode at
`http://mcp-home-assistant.mcp-home-assistant.svc.cluster.local:8086/mcp`.
OpenCode and Hermes each complete their own OAuth consent flow and provide
their own Home Assistant long-lived access token. The server sets
`HOMEASSISTANT_TOKEN=oauth-mode-token`, HA-MCP's OAuth-mode sentinel rather
than a shared Home Assistant credential. The raw Home Assistant token is not
accepted as the MCP `Authorization` bearer; each client uses its HA-MCP OAuth
bearer after consent.

OAuth client registrations and signing state persist on a Longhorn PVC mounted
at `/home/mcpuser/.ha-mcp`. The server runs with `READ_ONLY_MODE=true`, disables
its settings UI, and Cilium limits backend egress to DNS and the Home Assistant
Service on TCP 8123. No HTTPRoute is created; MCP client traffic stays on the
ClusterIP Service.

For OAuth consent from a Mac browser:

1. SSH to the CloudKey and run this command, leaving it active:

   ```bash
   kubectl -n mcp-home-assistant port-forward svc/mcp-home-assistant 8086:8086
   ```

2. In a Mac terminal, open an SSH tunnel to the CloudKey:

   ```bash
   ssh -N -L 8086:127.0.0.1:8086 red@mt-silver.johto.lajas.tech
   ```

3. Add this temporary line to the Mac's `/etc/hosts` so the browser's OAuth
   URL for the ClusterIP Service resolves through the SSH tunnel while
   preserving the OAuth origin:

   ```text
   127.0.0.1 mcp-home-assistant.mcp-home-assistant.svc.cluster.local
   ```

Remove the hosts line and stop both commands after consent. The Service uses
plain HTTP inside the cluster; the Mac-to-CloudKey leg is encrypted by SSH, and
NetworkPolicies limit access to the OpenCode and Hermes pods. Do not expose the
port-forward beyond the CloudKey loopback interface.

Validate with:

```bash
helm dependency build ai/mcp-home-assistant
helm lint ai/mcp-home-assistant
helm template mcp-home-assistant ai/mcp-home-assistant --namespace mcp-home-assistant
```
