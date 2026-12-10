# Grafana MCP

Standalone internal, read-only MCP for Grafana dashboards, alerts, Prometheus and Loki. Hermes must not access Grafana directly or receive its service-account token. Queries may expose sensitive metrics and logs; Viewer access is not a per-stream restriction.

The chart syncs the dedicated 1Password item into `global-secrets/mcp-grafana-source` and selects its two fields into `mcp-grafana/mcp-grafana-runtime`. The server validates its own bearer-token environment before binding; empty or malformed tokens fail closed. The official 2.6.0 image uses Debian and `/bin/sh`; changing images requires rechecking that shell and `/app/mcp-grafana` exist. The caller token is loaded at container startup; restart the server after rotating it. The Grafana token is mounted separately and reloaded by the server.

Configure Hermes separately with egress only to namespace `mcp-grafana`, pod label `app.kubernetes.io/name: mcp-grafana`, TCP 8000, and MCP URL `http://mcp-grafana.mcp-grafana.svc:8000/mcp`. Provision only the independent MCP bearer token to the client, never the Grafana token. Restart the gateway externally after sequencing its rollout.

Verify live policies in both directions, unauthorized rejection, authenticated tool discovery, a harmless Grafana read and write denial. TCP probes establish liveness, not Grafana authorization. The Grafana service routes port 80 to pod port 3000. Generic API and write tools are disabled; do not enable raw SQL or generic API for read-only access. Both in-cluster hops use HTTP: NetworkPolicy narrows paths but does not encrypt tokens; use TLS or trusted transport before exposing outside the trusted cluster.
