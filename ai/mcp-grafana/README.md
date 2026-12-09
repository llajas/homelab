# Grafana MCP

Standalone internal MCP for Grafana dashboards, alerts, Prometheus and Loki. Deployment defaults to zero replicas until credentials and networking are provisioned. This chart never grants Hermes direct Grafana access. Queries may expose sensitive metrics and logs; viewer access is not a per-stream restriction.

## Activation

1. Create a dedicated Grafana service account with Viewer (or narrower read/query permissions) and an access token. Ensure its Grafana datasource permissions permit only the intended data. Do not commit tokens.
2. Use the existing secret operator to materialize Secret `mcp-grafana-runtime` in namespace `mcp-grafana` with keys `GRAFANA_SERVICE_ACCOUNT_TOKEN` and an independently generated `MCP_GRAFANA_SERVER_TOKEN`. Add its real OnePasswordItem once its actual item path exists; none is fabricated here.
3. Set replicas to 1 in this chart. Add Hermes egress only to namespace `mcp-grafana`, pod label `app.kubernetes.io/name: mcp-grafana`, TCP 8000. Configure Hermes MCP URL `http://mcp-grafana.mcp-grafana.svc:8000/mcp` and Authorization Bearer using the separate MCP server token. Provision the client token securely; never the Grafana token. Restart gateway externally after sequencing the rollout.
4. Verify live NetworkPolicies both directions and Grafana access, then `hermes mcp list`, `hermes mcp test <exact-name>`, a harmless read and write denial. No current test proves authorization.

Both in-cluster hops use HTTP: NetworkPolicy narrows paths but does not encrypt tokens. Use TLS or trusted transport before exposing outside the trusted cluster. Health probes check TCP liveness only, not Grafana connectivity. The Grafana service routes port 80 to pod port 3000; verify target port against the live deployment. The chart deliberately disables generic API and write tools; do not enable raw SQL or generic API for read-only access.
