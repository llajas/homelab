# ExternalDNS

`bootstrap/root/values.yaml` declares four Helm children of the existing `system`
ApplicationSet. Edit the parent for per-instance changes. The original wrappers
retain their standalone defaults so a parent rollback needs no coordinated deploy.
Only `ednsp-1` installs the shared DNSEndpoint CRD. Run `python3 bootstrap/root/test_dns.py`
after `helm dependency build` on the four paths in `externalDNS`.

## UniFi

**The webhook writes even with `--dry-run`.** ExternalDNS v0.21.0 does not
pass that flag to the webhook provider. Preview uses `inmemory` with no
webhook container, API key in the pod or gateway egress. Manual Argo sync
controls deployment only. A running controller continues to reconcile.

The parent selects the live webhook with `extraArgs: []` to clear the preview
flags. It reconciles on Kubernetes events and every five minutes. Only the
webhook uses `UNIFI_API_KEY` from the dedicated Network-only account. Argo CD
sync stays manual. The standalone chart defaults to the isolated preview.

- Before syncing a writer, compare the preview's `CREATE:` list with both
  Pi-holes and a read-only UniFi inventory. Reject unmanaged collisions,
  tunnel targets and names at or below the `vm.lajas.tech` delegation.
- After sync, check both containers and verify `guacamole.lajas.tech` →
  `10.138.0.226` over both gateway transports. Gateway DNS is shared across
  VLANs and does not enforce Pi-hole filtering on unrelated queries.
- To stop writes, confirm auto-sync is disabled and no sync is underway,
  run `kubectl -n external-dns-unifi scale deploy/external-dns-unifi --replicas=0`
  and confirm no pods remain. Revert the activation change and sync the
  isolated preview. Upsert-only leaves records behind; clean up only reviewed
  `homelab-unifi` records with matching ownership TXT entries.
