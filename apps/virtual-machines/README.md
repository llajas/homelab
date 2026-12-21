# On-demand KubeVirt guests

Run from mt-silver with the intended kubeconfig. Install or refresh the pinned arm64 client with `system/kubevirt/install-virtctl.sh` from the repository root; check `virtctl version`.

## Daily use

```sh
virtctl -n virtual-machines start arch-desktop
kubectl -n virtual-machines get vmi -o wide
virtctl -n virtual-machines ssh -i ~/.ssh/id_ed25519 arch@vmi/arch-desktop
virtctl -n virtual-machines stop arch-desktop
```

Ready means the domain is up, not that SSH or Plasma has finished starting. Wait for cloud-init on first boot. Manual power state survives GitOps reconciliation. Stop rather than suspend to release RAM; disk replicas remain.

From your workstation with cluster credentials and a VNC viewer, run `virtctl -n virtual-machines vnc arch-desktop`. Alternatively run this from the workstation and connect a viewer to 127.0.0.1 TCP port 5905 (TigerVNC: `127.0.0.1::5905`):

```sh
ssh -T -o ExitOnForwardFailure=yes -L 127.0.0.1:5905:127.0.0.1:5905 red@mt-silver.lajas.tech "~/.local/bin/virtctl --kubeconfig=/home/red/.kube/kubeconfig.yaml -n virtual-machines vnc --proxy-only --port=5905 arch-desktop"
```

Close the tunnel when finished. The proxy has no VNC password: only use on trusted hosts. Console access gives an automatic local Plasma session as `desktop` (no sudo). Limit the VNC subresource via RBAC. Set a screen-unlock password with `sudo passwd desktop` from the interactive `arch` SSH session. SSH password login is disabled. Graphics are software-rendered, not GPU passthrough.

## Draft another Arch guest

From this chart directory, replace the example MAC, unused Cilium VIP and approved client CIDR. Repeat `--client` as needed. Use `ssh` for a small guest or `desktop` for a Plasma build; both initially expose only key-based SSH as `arch`. Limit desktop names to 50 characters so the full `.vm.lajas.tech` hostname fits the KRdp certificate common name.

```sh
python3 provision.py desktop lab-two --mac 02:00:00:00:ab:02 --ip 192.0.2.11 --client 198.51.100.2/32 > lab-two.json
helm template virtual-machines . -n virtual-machines --values lab-two.json
python3 test-provision.py  # includes render checks when Helm is on PATH
```

The JSON adds one `machines` entry. Only the versioned image URL and checksum come from `arch-desktop`; review that pin before importing. Use one file per name: Helm merges same-name keys before rendering. Render all files together to catch reused MACs, seeds, hostnames and VIPs. Check reservations and retained disks separately. No Secret, boot or deployment is performed by the generator.

Follow the steps below with the new name and `<name>.vm.lajas.tech`. For a desktop, finish Plasma and KRdp first. Compare the guest certificate over trusted SSH or console, then regenerate the same entry with `--verified-fingerprint 'sha256:AA:…'` (all 32 bytes) to enable native RDP. The script checks format, not identity. Add `--guacamole` explicitly for discovery (desktop uses `desktop` over TLS with that pin); add `--power` only to request power controls as well. Neither is on by default.

## Provisioning and recovery

1. Review and add the new `machines` entry to values.yaml or configure the reviewed values file explicitly. Use a unique name and seed, a versioned cloud image and a verified SHA-256. Check available worker memory for both the VM and a migration target. Plan for Longhorn replicas, scratch space and backup capacity.
2. Create the namespace if missing. For a **new** guest only, run `bash apps/virtual-machines/seed.sh ~/.ssh/id_ed25519.pub NAME` on mt-silver before starting. This creates `NAME-seed` once; omitting NAME still targets `arch-desktop`. Use only an approved admin public key: the existing `arch` account has passwordless sudo. Never commit private keys or passwords. Cloud-init is first-boot only; rotate authorized keys inside an existing guest too.
3. Lint and render with `helm lint apps/virtual-machines` and `helm template virtual-machines apps/virtual-machines -n virtual-machines`. After GitOps sync wait for `kubectl -n virtual-machines get dv,pvc` to show Succeeded and Bound. Start the VM. Verify the SSH host fingerprint against the guest console log.
4. For the Arch desktop only, from the repository root after cloud-init finishes:

```sh
ssh -T -i ~/.ssh/id_ed25519 -o IdentitiesOnly=yes -o "ProxyCommand=virtctl -n virtual-machines port-forward --stdio=true vmi/%h %p" arch@arch-desktop "sudo -n bash -s" < apps/virtual-machines/desktop.sh
# After successful install, reboot inside the guest with sudo systemctl reboot.
```

5. For a planned move check LiveMigratable, then `virtctl -n virtual-machines migrate arch-desktop`. Watch `kubectl -n virtual-machines get vmim,vmi -o wide`. Reconnect pod-specific tunnels. Confirm boot ID, guest agent and healthy Longhorn attachment on the target before stopping. See Grafana dashboard `kubevirt-homelab`; short migrations can fall between scrapes.
6. Treat the import source as immutable. Before replacement, stop the guest and verify a completed off-node backup. Restore to a separate Longhorn volume from the backup URL, wait for restore completion, and test with the original stopped and an isolated VM definition pointing at the new claim. Never attach both copies to the same guest. Removing a VM from Git does not prune its protected DataVolume. Retained volumes and seeds require deliberate cleanup; replication is not backup.

## Private VM access

Pin a unique locally administered unicast macAddress before first boot. Arch networkd matches it even after VM recreation. Changing it without updating the guest can strand SSH. Use the VNC console for recovery.

Optional access settings allocate a dedicated Service VIP. Specify hostname, unused Cilium pool ip, clients (explicit CIDRs), and ssh and/or rdp. No ports are published unless enabled. ExternalDNS updates both Pi-holes; the Cloudflare controller filters the exclude annotation. Pi-hole uses upsert-only: remove stale records at retirement before reusing an IP. Never forward the VM suffix back to UniFi from Pi-hole.

External traffic uses Local policy. The BGP peer should receive the VIP /32 from the worker with the ready endpoint. The route can change or disappear during migration or shutdown. The DNS record remains. UniFi sees a routed service, not a DHCP client. Permit only trusted sources to the VIP and matching established replies above inter-zone drops. Source ranges do not isolate cluster-internal traffic.

For Arch, enroll a verified workstation public key in the arch account and set the non-admin desktop password interactively with `sudo passwd desktop`. Keep SSH password authentication disabled. With the Plasma session running, install krdp, then run `bash rdp.sh arch.vm.lajas.tech` as desktop in that session. This uses the local account via PAM, not a password in Git. Verify the displayed certificate fingerprint before accepting it in mstsc. Renew the self-signed certificate before expiry and restart the user service after changes. With system user authentication use `mstsc /prompt /v:arch.vm.lajas.tech` and supply desktop credentials up front.

## Guacamole discovery

Opt in under `machines.<name>.access.guacamole` with `enabled: true`. Use `sshUser` for a native SSH command (`ssh: true`) and/or `rdpUser`, `rdpSecurity` (`tls` or `nla`) and a verified `fingerprint` (`rdp: true`, see Arch). Verify the SHA-256 pin independently on the guest before use or renewal. Never add passwords or private keys. These options reuse the existing Service; they do not enable new native ports, create VIPs or change the guest. Only approved RDP guests receive a launcher egress policy. The `guacamole` namespace must exist.

Arch explicitly opts in to `power: true` for the sole portal owner. Other guests default to status only. The chart binds read access to individual catalog names and start/stop to the power subset. Remove power and verify denial before changing guest ownership or reusing a name. Never put credentials into VM specs: the inventory reads the whole object. See the [portal rollback procedure](../guacamole/README.md).

After Argo sync and ConfigMap propagation, reload https://guacamole.lajas.tech/ to refresh the owner-only KubeVirt section. `vm.lajas.tech/rdp/<name>` rechecks the catalog and the RDP Service before launching. The root URL remains an alias for arch-desktop. The guest must be running to connect. Disable the opt-in to remove the entry and launcher allowance; manual connections are independent.
