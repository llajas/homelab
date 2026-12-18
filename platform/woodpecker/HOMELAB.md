# Woodpecker on this cluster

This directory vendors `charts/woodpecker` from `woodpecker-ci/helm` (tag 3.7.8), including both unpacked subcharts. The upstream README describes upstream defaults. Preserve this file, `values.yaml`, `templates/httproute.yaml` and `templates/secret.yaml` on refresh. Review new upstream values before merging. The ExternalSecret supplies the actual shared agent credential to both workloads; keep it last in `envFrom`. Do not prune the Secret it manages.

The two subcharts independently fall back to their own appVersion, not the parent version. Both image tags now use one explicit YAML anchor in `values.yaml` to separate runtime upgrades from chart refreshes.

For chart-only changes run `helm lint .` and `helm template woodpecker . -n woodpecker` before and after, including both `ci/` values fixtures. Compare parsed manifests locally without logging Secret data. Require unchanged StatefulSet pod templates, selectors, storage identities, routes and RBAC. An offline Helm lookup generates a random default secret; compare its keys rather than its bytes. Verify pod UIDs and restarts after Argo sync.

For runtime changes, review migrations and back up server data first. Pause dispatch in Woodpecker, let running workflows finish, and check queued and dependent work. An idle observation alone is not a drain. Keep dispatch stopped until agents are updated; a server restart can clear a pause. Verify both connected agents, the server API, queue state and a safe build. Resume dispatch if still paused. Do not assume a Git revert can undo a database migration.
