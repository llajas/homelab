# mcp-kubernetes

Deploys the Kubernetes MCP server inside the cluster as a private, read-only service for the OpenCode server and optional local access through `kubectl port-forward`.

This chart lives under `ai/*` so Argo CD manages it with the other AI workloads. Its ApplicationSet-derived app and service namespace remain `mcp-kubernetes`.

Most workload configuration is passed through under the upstream subchart key `kubernetes-mcp-server`.

The default access model is deliberately private:

- no external route by default (`HTTPRoute` disabled)
- in-cluster access is limited to the OpenCode and Hermes Agent pods by
  `NetworkPolicy`
- local access uses `kubectl port-forward`, authorized by the caller's kubeconfig
- read-only MCP server mode
- no upstream `config` toolset, so clients cannot request kubeconfig inspection
- a dedicated ServiceAccount supplies in-cluster credentials and cluster-wide read-only RBAC
- an additional namespaced Role grants that ServiceAccount read-only access to Argo CD Applications in the `argocd` namespace
- Secrets are denied by both Kubernetes RBAC and MCP resource filtering

Recommended local workflow:

```bash
kubectl -n mcp-kubernetes port-forward svc/mcp-kubernetes 8080:8080
```

Then point your MCP client at:

- `http://127.0.0.1:8080/mcp`

The OpenCode server connects internally to:

- `http://mcp-kubernetes.mcp-kubernetes.svc.cluster.local:8080/mcp`

Hermes Agent uses the same in-cluster MCP service; both its egress policy and
this chart's `networkPolicy.allowedClients` must allow the connection.

If you later decide to expose it through the cluster gateway, re-enable `httpRoute.enabled` and explicitly add the gateway workload to `networkPolicy.allowedClients`.
