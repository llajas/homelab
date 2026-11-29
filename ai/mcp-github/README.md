# mcp-github

Deploys the official GitHub MCP server as a private Streamable HTTP service at
`http://mcp-github.mcp-github.svc.cluster.local:8082`. HTTP mode enables
OAuth-protected resource challenges and reads the bearer token on each request;
the server has no shared GitHub token. OpenCode and Hermes are the only allowed
workload callers. No public route is configured.

The clients must provide their own GitHub access tokens. The server's OAuth
resource metadata does not provide client registration or client login, so
clients that require Dynamic Client Registration cannot complete OAuth with
GitHub's authorization server through this private endpoint. Client OAuth setup
and token provisioning are deliberately not included here.

The server uses image `ghcr.io/github/github-mcp-server:v2.3.0` and listens on
TCP 8082. Cilium allows DNS and HTTPS only to `api.github.com`; Kubernetes
NetworkPolicy and Cilium both limit ingress to OpenCode and Hermes.

Validate with:

```bash
helm dependency build ai/mcp-github
helm lint ai/mcp-github
helm template mcp-github ai/mcp-github --namespace mcp-github
```
