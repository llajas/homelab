# mcp-argocd

Deploys `ghcr.io/argoproj-labs/mcp-for-argocd:0.9.0` as a private,
read-only Streamable HTTP MCP service at
`http://mcp-argocd.mcp-argocd.svc.cluster.local:3000/mcp`. It connects to
Argo CD through `http://argocd-server.argocd:80`.

The server does not store an Argo CD API token. Each client must send its own
`x-argocd-api-token` HTTP header; the server accepts the fixed
`x-argocd-base-url` header only if clients need to override the configured
service URL. The MCP HTTP listener is unauthenticated, so only the OpenCode
and Hermes Agent pods are allowed by both Kubernetes and Cilium NetworkPolicy.
The Argo CD token is the backend credential and should be scoped to the
minimum permissions needed. MCP mutating tools are disabled.

Validate with:

```bash
helm dependency build ai/mcp-argocd
helm lint ai/mcp-argocd
helm template mcp-argocd ai/mcp-argocd --namespace mcp-argocd
```
