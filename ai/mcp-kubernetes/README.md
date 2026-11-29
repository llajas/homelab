# mcp-kubernetes

Deploys the Kubernetes MCP server inside the cluster as a private service for the OpenCode server and optional local access through `kubectl port-forward`.

This chart lives under `ai/*` so Argo CD manages it with the other AI workloads. Its ApplicationSet-derived app and service namespace remain `mcp-kubernetes`.

Most workload configuration is passed through under the upstream subchart key `kubernetes-mcp-server`.

The default access model is deliberately private:

- no external route by default (`HTTPRoute` disabled)
- in-cluster access is limited to the OpenCode and Hermes Agent pods by
  `NetworkPolicy`
- local access can use `kubectl port-forward`, but the tunnel alone does not
  authenticate MCP requests; callers must send a Kubernetes bearer token
  accepted by the API server
- bearer-token authentication is required, and the MCP server forwards the
  caller's token to the Kubernetes API server
- no upstream `config` toolset, so clients cannot request kubeconfig inspection
- the MCP server mounts its ServiceAccount token to initialize the in-cluster
  provider, but this chart grants it no RBAC; caller requests require a bearer
  token and cannot fall back to the server identity
- OpenCode and Hermes Agent each authenticate with separate ServiceAccount
  tokens, currently bound to `cluster-admin`; each can access Secrets and all
  other cluster objects without sharing credentials

Recommended local workflow:

```bash
kubectl -n mcp-kubernetes port-forward svc/mcp-kubernetes 8080:8080
```

Then point your MCP client at:

- `http://127.0.0.1:8080/mcp`

Configure the client's `Authorization` header as `Bearer <Kubernetes token>`.
Do not use an arbitrary API key: passthrough sends this credential to the
Kubernetes API server for authentication and RBAC authorization.

The OpenCode server connects internally to:

- `http://mcp-kubernetes.mcp-kubernetes.svc.cluster.local:8080/mcp`

Hermes Agent uses the same endpoint with its own `KUBERNETES_TOKEN` bearer
header and its own cluster-admin ServiceAccount identity.

Other workloads must have their own Kubernetes ServiceAccount token and RBAC
binding before they can authenticate through this endpoint. Do not give another
workload OpenCode's token.

If you later decide to expose it through the cluster gateway, re-enable `httpRoute.enabled` and explicitly add the gateway workload to `networkPolicy.allowedClients`.
