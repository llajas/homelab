# Woodpecker on this cluster

This directory vendors `charts/woodpecker` from `woodpecker-ci/helm` (tag 3.7.8), including both unpacked subcharts. The upstream README describes upstream defaults. Preserve this file, `values.yaml`, `templates/httproute.yaml`, `templates/secret.yaml` and `templates/onepassword-item.yaml` on refresh. Review new upstream values before merging. The ExternalSecret supplies the actual shared agent credential to both workloads; keep it last in `envFrom`. Do not prune the Secret it manages.

Also preserve `templates/ci-8-no-token.yaml`. It prevents Kubernetes API token mounts for the agent's repo 8 `validate` pods only. Keep step overrides for labels and service accounts disabled. On upgrades verify the reserved labels, actor, default account and single `/woodpecker` PVC against a real CI pod. A selector miss leaves admission unchanged, so retain the in-job credential check. Test the deny policy first, then the mutator, on an isolated API server. Roll back in reverse order with affected jobs stopped.

The 1Password operator syncs `woodpecker-grpc` separately. Only the server references its `password` field as `WOODPECKER_GRPC_SECRET`. Verify the item is Ready and the field exists before rolling the server. Rotation takes effect on restart; drain CI first.

The two subcharts independently fall back to their own appVersion, not the parent version. Both image tags now use one explicit YAML anchor in `values.yaml` to separate runtime upgrades from chart refreshes.

For chart-only changes run `helm lint .` and `helm template woodpecker . -n woodpecker` before and after, including both `ci/` values fixtures. Compare parsed manifests locally without logging Secret data. Require unchanged StatefulSet pod templates, selectors, storage identities, routes and RBAC. An offline Helm lookup generates a random default secret; compare its keys rather than its bytes. Verify pod UIDs and restarts after Argo sync.

For runtime changes, review migrations and back up server data first. Pause dispatch in Woodpecker, let running workflows finish, and check queued and dependent work. An idle observation alone is not a drain. Keep dispatch stopped until agents are updated; a server restart can clear a pause. Verify both connected agents, the server API, queue state and a safe build. Resume dispatch if still paused. Do not assume a Git revert can undo a database migration.
