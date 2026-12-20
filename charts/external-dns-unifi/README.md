# ExternalDNS

`bootstrap/root/values.yaml` declares four Helm children of the existing `system`
ApplicationSet. Edit the parent for per-instance changes. The original wrappers
retain their standalone defaults so a parent rollback needs no coordinated deploy.
Only `ednsp-1` installs the shared DNSEndpoint CRD. Run `python3 bootstrap/root/test_dns.py`
after `helm dependency build` on the four paths in `externalDNS`.

UniFi is manual and dry-run until a dedicated **local** API key exists in the
cluster vault (`external-dns-unifi`, field `UNIFI_API_KEY`). Use a separate
account, reduced to Site Admin after creation. The webhook uses the local
`static-dns` API, not the cloud connector. A working key is required even to list.

1. Run `argocd app sync external-dns-unifi` with `--dry-run` still in the controller
   arguments. Check `kubectl -n external-dns-unifi logs deploy/external-dns-unifi -c webhook`
   and `kubectl -n external-dns-unifi logs deploy/external-dns-unifi -c external-dns`.
2. Review **all** proposed A and ownership TXT records against existing UniFi
   records. Expect `guacamole.lajas.tech` → `10.138.0.226`, no tunnel targets,
   no `vm.lajas.tech` subtree and no replacements of unmanaged records.
3. Only then change `manual` to false and set `extraArgs: []` in the parent.
   Check `dig @10.13.33.1 guacamole.lajas.tech A` and the Home IPv6 resolver,
   then retest Automatic DNS. UniFi answers are shared, not VLAN-scoped;
   this does not make unrelated UniFi lookups pass through Pi-hole.

To stop writes, restore `extraArgs: [--dry-run]` and sync the child before
returning to manual. Upsert-only leaves records behind. Remove only verified
`homelab-unifi` records and matching ownership TXT entries if reverting.
