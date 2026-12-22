# Keep v0.55.0 · push only

These flags enable copies, not Discord cutover. Check current values first.
See [Keep notification ownership](../keep/README.md#local-notifications-opt-in) for the native Unraid agent, destination checks and rollback.
Use separate reviewed syncs, not a single cross-Application flip.
Do not activate until the private route passes an isolated synthetic pilot. No admin
or telemetry read credential is needed.

1. From Grafana and Alertmanager check internal DNS, trusted TLS and both
   `https://keep.lajas.tech/backend/alerts/event/{grafana,prometheus}` paths.
   Check public DNS separately; public exposure is not required. Reject redirects,
   login pages and unauthenticated ingestion. In isolation require 202 for synthetic
   firing/recovery with a webhook-only API key and denial for privileged operations.
2. Bootstrap that key in Keep with role `webhook`. Store only `password` in
   `keep-alert-ingest` in Grafana's vault. Set `grafana.keepStage` first. Verify
   the operator projection and nonempty key without printing it. Keep it staged
   throughout: missing Secret references can reject the whole Discord receiver
   or prevent Grafana starting. `keep-protocol` holds only the fixed Basic username.
3. Set `grafana.keepMirror` in platform/grafana. Schedule a Grafana Recreate;
   verify `Discord + Keep` contains both integrations and `Discord` is unchanged.
   Grafana 12.1.1 custom headers are ordinary settings. Only a loopback sidecar
   reads the key and adds X-API-KEY on the fixed HTTPS hop. It exposes no Service,
   follows no redirects and accepts only POST /grafana. Treat other containers and
   Grafana webhook editors as able to submit events. Restart the pod on rotation;
   confirm Alertmanager reconciled before retiring the old key.
4. Set `keepMirror` in ai/honcho (check Argo's sync window). Only the queue rule
   selects the dedicated contact. The two Prometheus alerts retain their existing
   Discord integration and add a parallel webhook. `namespace=grafana` is routing,
   `source_namespace` identifies the workload. Prometheus adds `cluster=homelab`;
   the queue has no cluster. Check both destinations and resolutions; correlate
   queue + OOM by service and alert name, not API availability. Never force a live failure.
5. Only after acceptance, enable separately: `keepMirror` in system/cnpg-system
   (existing CNPG allowlist), `grafana.keepUnraid` (BTRFS I/O only), or
   `grafana.keepKubernetes` (Grafana namespace crash loops and deployment replica
   mismatch only). No NAS operator alert exists on the baseline. Reassess after
   its rule PR lands. Do not broaden namespace enforcement.

Rollback in reverse. Disable infrastructure flags and Honcho first; confirm both
rules point to Discord and Alertmanager no longer references Keep. Then switch
`grafana.keepMirror` off and `grafana.keepRemoveContact` on in the same sync.
Verify both private integration UIDs disappear and shared Discord remains. Clear
`keepRemoveContact` and `keepStage` only then. Revoke the unused key. Simply
removing a provisioning file does not delete persisted Grafana contacts.

From repo root with Helm, PyYAML and promtool: build both Helm dependencies
(`helm dependency build platform/grafana` and `helm dependency build system/cnpg-system`),
then run `python3 test/validate-honcho-monitoring.py` and `python3 test/validate-keep-mirror.py`.
