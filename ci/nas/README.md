# NAS release and maintenance

**Hold this change until paired pins are reviewed.** Empty `release.agent` is a staging marker, not an installable upgrade. It leaves the 301 Pod spec and NASDependency unchanged and emits no metrics Service, Certificate, monitoring or alerts, but **does** change CRD and RBAC (including removing Application access). Never merge an image-only Renovate update. Argo follows `master`, auto-syncs and prunes. No release, host write, or operational webhook runs in this PR workflow.

Contract: [source PR 4](https://git.lajas.tech/llajas/nas-dependency-operator/pulls/4), reviewed initially at `881c2dfeb343868dcb96337f6a1426b590de08e6`. `0b79d697020c42c3e2a58518f12a420d60f63040` changes only the stop hook, its test and setup notes. Recheck the actual head, both Woodpecker workflows, generated CRD, chart templates, `internal/controller/metrics.go`, `docs/{dependencies,recovery,webhook-setup}.md` and `ci/images.sh` before promotion. Run `bash ci/unraid-test.sh` and the source workflow's envtest race suite **in isolation** for timers, retries, stale events, replacement pods, crash and restore paths. These GitOps fixtures test the signals, not the controller.

## Supply the missing pins

1. Require green checks on the approved source head, authorized merge, and the corresponding **main push** in [repo 6](https://ci.lajas.tech/repos/6). Reject PR/cron runs. Check verify-go, filesystem scan, builds, resolve, both blocking HIGH/CRITICAL scans and both `Verified` promotion lines. Match the staging and numbered manifest index digests without rebuilding. Compare the merge tree to the tested tree, and check both previous pins still pull. Use a trusted registry client with TLS validation; never paste credentials. Save the receipt outside Git.
2. On the authorized controller, `python3 "$HERMES_HOME/skills/devops/woodpecker-ci/scripts/nas_release.py" "$MERGE" > "$RECEIPT"` produces a non-secret CI receipt from the latest main push. If working elsewhere transfer just the verified JSON. `pin.py` checks consistency, **not authenticity or approval**. Use a clean worktree of this PR; `$SOURCE` is the verified merge checkout. With Bash, PyYAML 6.0.3, jq, regctl, Helm and promtool 3.5.0:

```bash
set -euo pipefail
: "${MERGE:?}" "${SOURCE:?}" "${RECEIPT:?}"
test "$(git -C "$SOURCE" rev-parse HEAD)" = "$MERGE"
test -z "$(git -C "$SOURCE" status --porcelain)"
python3 ci/nas/check.py "$SOURCE"/charts/nas-dependency-operator/crds/homelab.llajas.io_nasdependencies.yaml
number=$(jq -er '.pipeline | capture("/pipeline/(?<n>[0-9]+)$").n' "$RECEIPT")
controller=$(regctl image digest "registry.lajas.tech/nas-dependency-operator:0.0.$number")
agent=$(regctl image digest "registry.lajas.tech/nas-agent:0.0.$number")
python3 ci/nas/pin.py "$RECEIPT" "$MERGE" "$controller" "$agent"
python3 ci/nas/test_pin.py
python3 ci/nas/render.py
(cd .nas-test && promtool check rules *.yaml && promtool test rules *.test)
git diff --check
git diff -- platform/nas-dependency-operator/values.yaml
```

Only `image.tag` and `release.agent` should change. Keep `alerts` and `observe` false. Do not commit `.nas-test/`. Review on the same PR and verify `ci/woodpecker/pr/nas` against the new head. Synthetic pins exist only in tests. The agent reference records the required **external** Docker template pin, not another Kubernetes workload.

## Manager strategy transition

301 relies on Kubernetes defaults (`RollingUpdate`, 25% surge/unavailable). Server-side apply retained those fields and rejected `Recreate` even with `rollingUpdate: null`. Keep **both** the explicit null and `ServerSideApply=false` on the promoted Deployment only. [Argo CD 3.2.0's engine](https://github.com/argoproj/gitops-engine/blob/b89b0871b414/pkg/sync/sync_context.go#L1095-L1110) honors that override before the application default. Client-side apply records last-applied configuration and removes the incompatible fields. Do not force, replace, delete or disable SSA application-wide.

`ci/nas/render.py` checks the held, promoted and actual renders. For an Argo or Kubernetes upgrade, repeat the admission rehearsal against a fresh disposable API without workload controllers. Render only `-s templates/deployment.yaml` with the release and namespace below from master (301) and the candidate. With `--field-manager=argocd-controller`, apply the baseline server-side, then the candidate client-side twice, then the baseline server-side. Require one UID, Recreate without rollingUpdate, stable generation on repeat, and the original admitted spec on rollback. Check structured diff convergence too. This tests Deployment admission, not pod availability or a full chart rollback. In production retain the expanded schema as described below.

## Preflight and controlled rollout

- Schedule a quiet interval on utility power with no pending timer/maintenance, fresh backups and independent bastion access. Verify DNS for NAS and API via independent physical endpoints, positive placement capacity on metal2/metal5, real GPU pool and node identities. Do not activate node labels or change DNS here. If DNS depends on Unraid, report the risk and defer host-dependent drills. Keep any deferred DNS work separate.
- Record the current Argo revision, CRD, CR (including ignored `.spec.mode`), Deployment, actual image IDs, project windows/annotations, target UIDs, selectors, generations, desired and ready counts, PVC retention, pods and existing cordons privately. Require a single `auto`, non-dry, healthy idle owner, stable probes, no operation, stopped targets, holds, owned nodes or window. Preserve deliberate zeroes and unrelated application holds. Resolve conflicting changes first. Compare the full diff and validate server-side against a disposable cluster before approval, including transition to Recreate. Budget a single-manager webhook gap; never cut over during an outage.
- Review `helm template nas-dependency-operator platform/nas-dependency-operator -n nas-dependency-operator --include-crds`. Argo wave −3 installs the retained schema before −2 DNS-01 issuance (public CT name, no metrics Route); wave 0 includes RBAC and Cilium ingress, wave 1 recreates the manager, wave 2 starts scraping. Plain Helm upgrade **does not update crds/**. Check live CRD Established and spec parity, especially `operationId`, holds, ownership, `Draining` and `cooldownSeconds`. Check manager access to list ReplicaSets, get/patch default AppProject, get only the named evidence ConfigMap, create TokenReviews/SARs and no Application writes. Confirm `/metrics` GET for the monitoring SA. No new egress isolation: preserve API, DNS and NAS 2049/445 connectivity. Verify effective Cilium Gateway ingress → 8080, host health → 8081 and monitoring → 8443; policy selection alone isn't proof.
- Verify Argo compared and applied the authorized revision, no unrelated drift. Match the new pin and the actual platform manifest (index and child IDs can differ). Check one Ready leader and lease, unchanged webhook route Accepted/ResolvedRefs, no new actions or restarts. Do not POST a live test webhook.

```bash
ns=nas-dependency-operator
kubectl -n "$ns" rollout status deployment/$ns-controller-manager --timeout=3m
kubectl -n "$ns" get pods -o custom-columns=NODE:.spec.nodeName,IMAGE:.spec.containers[0].image,ID:.status.containerStatuses[0].imageID,READY:.status.containerStatuses[0].ready
kubectl -n "$ns" get lease,certificate,httproute,servicemonitor
kubectl -n "$ns" get nasdependency nas-workloads -o json | jq '.status | {phase,lastProbeTime,lastReconcileTime,operationId,manualHold,upsHold,shutdownHold,syncWindowId,managedNodes,matchedNodes,conditions,services}'
# Separate terminal, loopback only:
kubectl -n monitoring-system port-forward pod/prometheus-monitoring-system-kube-pro-prometheus-0 19090:9090
```

The installed PodMonitor cannot use `bearerTokenFile`; ServiceMonitor uses the rotating Prometheus token and system roots with explicit SNI. Confirm exactly one healthy `/api/v1/targets` endpoint, certificate chain/SAN and renewal, anonymous rejection from an allowed path (401/403), and denial from an unrelated client with a positive network control. Check the dashboard UID `nas-dependency` in Grafana against the rendered ConfigMap and fresh Prometheus samples. Repeat after two poll intervals:

```bash
curl -fsSG http://127.0.0.1:19090/api/v1/query --data-urlencode query@ci/nas/smoke.promql |
  jq -e '.status=="success" and (.data.result | length)==1 and .data.result[0].value[1]=="1"'
```

- Only after manager checks, update the existing **nas-agent** Unraid template to the exact `release.agent`; preserve environment, autostart and `unless-stopped`. Verify the running digest, restart count and persisted template. Follow the reviewed merge's `docs/webhook-setup.md` check → private drift review → fingerprint-guarded apply → check. Verify independent hashes of stop, helper and both NUT copies; record backup path. Never put host keys in CI. Keep this interval short: old senders may misinterpret 202 or lose ordering after numbered events.
- In a subsequent reviewed values change enable `release.alerts` only after the smoke is stable. Confirm group `nas-dependency-health` loaded and healthy in `/api/v1/rules`, Grafana `nas-dependency-infra` evaluated, contact **Discord** (`discord-infrastructure`). The bridge watches firing ALERTS, not Alertmanager delivery. With approval, use a temporary PrometheusRule named `NASDeliveryTest` (alert name; use a lowercase resource name), labels `nas_route: infrastructure, severity: warning`, expression `time() < END_UNIX_SECONDS` with a literal UTC deadline five minutes ahead. Verify one firing and resolution in infrastructure Discord, delete only the canary and confirm removal. Never send a NAS event for delivery testing. Silence or remove the Grafana bridge first on decommission; verify removal explicitly, since deleting provisioning files may leave Grafana rules persisted.
- Separately, while idle enable `release.observe`. **Observe retains legacy broad actions.** Inspect each mount and service-only candidate, listener and GPU signals, actual application I/O and backups. Zero expected counts defer coverage checks: set `expectedNodes` only after persistent worker enrollment; `expectedShares` only after trusted independent, per-UID timestamped `nas-share-health` evidence (count unique observed share keys, not pods). Missing evidence is Unknown. Never infer access from pod readiness, exempt backup claims automatically or enable Enforce here.

## Scheduled drill and rollback

First use an isolated canary with independent recovery, disabled self-heal and a deliberate zero. Compare the baseline above. Only in a separately authorized window on the **new** agent, `docker kill --signal=USR1 nas-agent` requests a manual hold. Expect journal before mutations, exact owned deny window, host-only cordons, Draining then ScaledDown. Inspect actual terminating/replacement pods and unmanaged writers; an unreachable node is not fencing. Never stop on 202, timeout or phase alone. Only a fresh waiting reply HTTP 200, success=true, phase=ScaledDown confirms discovered writers at that instant. No automatic power cut.

After independent power, host, array, share and GPU verification, `docker kill --signal=USR2 nas-agent` releases only manual intent. Startup releases nothing. ONLINE clears battery only. For an actual final shutdown or cancellation after verified return, `bash /boot/config/plugins/nas-dependency-operator/webhook-notify.sh up host_returned` needs an event ID newer than both UPS and Unraid. Retry only the same event ID for transport uncertainty; inspect 409, don't forge a newer release. Require stable probes, exact original UID/counts and selectors, no unintended uncordon, only owned window removed, readiness, application I/O and backups. Explicit mode up bypasses safety checks; see `docs/recovery.md`, never clear status.

If checks fail, halt promotion. With outstanding work retain schema, permissions, controller and journal; fix forward. When idle remove Observe first, resolve bridge alerts, then use the release's `install.sh rollback` and `check` with saved fingerprints; restore the previous agent template and digest. Do not rely on unnumbered hooks against a numbered channel. Revert the chart changes through reviewed GitOps to the saved compatible image, flags and RBAC **keeping the expanded CRD and retention annotations**. Re-render and repeat baseline checks, including effective permissions, actual image IDs, old probe cadence and absence of orphaned rules. Do not delete the CRD or downgrade during recovery.
