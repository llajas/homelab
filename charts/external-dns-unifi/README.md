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

1. Verify the effective provider is `inmemory` before syncing the preview.
   Compare `CREATE:` entries from `kubectl -n external-dns-unifi logs deploy/external-dns-unifi -c external-dns`
   with both Pi-holes and a separate read-only inventory of UniFi static DNS.
   This is a source list, not a diff. Check all A and ownership TXT records;
   reject unmanaged collisions, tunnel targets and the `vm.lajas.tech` subtree.
2. Require a dedicated local Network-only key in `external-dns-unifi` field
   `UNIFI_API_KEY`. After approval, set `provider: {name: webhook}` and
   `extraArgs: []` in the parent, update the staged assertion in `test_dns.py`
   and review the render. Syncing this release **immediately enables writes**.
   Verify `guacamole.lajas.tech` → `10.138.0.226` over both gateway transports,
   retest Automatic DNS, then consider automatic sync. Gateway answers are
   shared across VLANs; unrelated queries may still bypass Pi-hole filtering.
3. To stop writes, verify automated sync is disabled and no sync is underway,
   run `kubectl -n external-dns-unifi scale deploy/external-dns-unifi --replicas=0`
   and confirm no pods remain. Restore the parent preview settings before
   syncing again. Upsert-only leaves records behind; clean up only reviewed
   `homelab-unifi` records with matching ownership TXT entries.
