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
ssh -T -o ExitOnForwardFailure=yes -L 127.0.0.1:5905:127.0.0.1:5905 red@mt-silver.lajas.tech "~/.local/bin/virtctl -n virtual-machines vnc --proxy-only --port=5905 arch-desktop"
```

Close the tunnel when finished. The proxy has no VNC password: only use on trusted hosts. Console access gives an automatic local Plasma session as `desktop` (no sudo). Limit the VNC subresource via RBAC. Set a screen-unlock password with `sudo passwd desktop` from the interactive `arch` SSH session. SSH password login is disabled. Graphics are software-rendered, not GPU passthrough.

## Provisioning and recovery

1. Add an entry to `machines` in values.yaml. Use a unique name and seed, a versioned cloud image and a verified SHA-256. Check available worker memory for both the VM and a migration target. Plan for Longhorn replicas, scratch space and backup capacity.
2. Create the namespace if missing. For a **new** arch-desktop run `bash apps/virtual-machines/seed.sh` on mt-silver before starting. It creates the seed once from the local public key. Adapt secret name, users and image requirements for other guests. Never commit private keys or passwords. Cloud-init is first-boot only; rotate authorized keys inside an existing guest too.
3. Lint and render with `helm lint apps/virtual-machines` and `helm template virtual-machines apps/virtual-machines -n virtual-machines`. After GitOps sync wait for `kubectl -n virtual-machines get dv,pvc` to show Succeeded and Bound. Start the VM. Verify the SSH host fingerprint against the guest console log.
4. For the Arch desktop only, from the repository root after cloud-init finishes:

```sh
ssh -T -i ~/.ssh/id_ed25519 -o IdentitiesOnly=yes -o "ProxyCommand=virtctl -n virtual-machines port-forward --stdio=true vmi/%h %p" arch@arch-desktop "sudo -n bash -s" < apps/virtual-machines/desktop.sh
# After successful install, reboot inside the guest with sudo systemctl reboot.
```

5. For a planned move check LiveMigratable, then `virtctl -n virtual-machines migrate arch-desktop`. Watch `kubectl -n virtual-machines get vmim,vmi -o wide`. Reconnect pod-specific tunnels. Confirm boot ID, guest agent and healthy Longhorn attachment on the target before stopping. See Grafana dashboard `kubevirt-homelab`; short migrations can fall between scrapes.
6. Treat the import source as immutable. Before replacement, stop the guest and verify a completed off-node backup. Restore to a separate Longhorn volume from the backup URL, wait for restore completion, and test with the original stopped and an isolated VM definition pointing at the new claim. Never attach both copies to the same guest. Removing a VM from Git does not prune its protected DataVolume. Retained volumes and seeds require deliberate cleanup; replication is not backup.
