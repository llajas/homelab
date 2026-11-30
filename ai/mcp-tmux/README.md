# mcp-tmux

Runs `tmux-mcp-rs` behind Supergateway in the dedicated `mcp-tmux` image. The
endpoint is private and available at
`http://mcp-tmux.mcp-tmux.svc.cluster.local:8080/mcp` using stateful Streamable
HTTP. A single replica is required because Supergateway keeps MCP sessions in
pod memory.

The workload uses the `mcp-tmux-ssh` 1Password item for its private key and
pinned `known_hosts`, and the dedicated `mcp-tmux-auth` item for its gateway API
key. OpenSSH strict host-key checking is enabled. Rotating the tmux API key does
not affect OpenCode server authentication.

The tmux MCP server's runtime policy exposes read, command, input, and tmux
session-management tools. Cilium permits ingress only from the OpenCode and
Hermes Agent pods, and egress only for DNS and the pinned SSH target. OpenCode
and Hermes send the API key independently from their own runtime configuration.
OpenShell can be added later as another authenticated HTTP client by allowing
its pod identity in Cilium and configuring the same Streamable HTTP endpoint;
it is not required by this deployment.

The upstream chart is pinned as an OCI Helm dependency at
`oci://ghcr.io/javdet/charts`, version `0.6.0`. Helm fetches it while building
dependencies during Argo CD manifest generation. To update it, change the
dependency version, run `helm dependency update ai/mcp-tmux`, and render the
chart before syncing Argo CD.

The dedicated image source and Woodpecker build pipeline live in the private
[`ops/tmux-mcp-container`](https://git.lajas.tech/ops/tmux-mcp-container)
repository. It publishes `registry.lajas.tech/mcp-tmux`; keep this chart's image
tag in sync with its releases. The target is
`red@mt-silver.johto.lajas.tech`, matching the existing OpenCode tmux
configuration; it needs tmux 3.0+ and a non-interactive SSH account.

Validate with:

```bash
helm dependency build ai/mcp-tmux
helm lint ai/mcp-tmux
helm template mcp-tmux ai/mcp-tmux --namespace mcp-tmux
```
