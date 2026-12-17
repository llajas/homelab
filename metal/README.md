# Node bootstrap

Run from `metal/` on mt-silver. Put the controller venv (Ansible 15.1.0, core 2.22.1, Python 3.15.2) first on `PATH`; check `ansible-playbook --version` and the loaded `ansible.cfg`. Core 2.22 uses normal interpreter discovery on Fedora 45. Older cores (including system 2.19) still bootstrap Python 3.13 from Fedora repositories before facts, not from the DVD. Fedora 45 package tasks use `dnf5` to avoid alternate-interpreter binding issues.

## Replace metal1 only (existing cluster and VMs)

1. **Identify and prepare.** Verify the kubectl context and independent management/recovery access. Record `kubectl get node metal1 -o yaml` (UID, boot ID, labels and taints). Using trusted root SSH to `10.137.0.11`, check `ip -br link`, `lsblk -o NAME,SIZE,MODEL,SERIAL`, `efibootmgr -v` and WoL. Confirm `eno1`, `00:23:24:ab:8e:05`, disposable `sda`, disk-first normal boot and the matching IPv4 PXE entry. Verify `~/.ssh/id_ed25519.pub` matches a usable private key. Stop on a mismatch.
2. **Protect quorum and data.** On a survivor use matching `etcdctl` with K3s client TLS: check `member list -w table` and `endpoint status --cluster -w table` for three healthy voters, converging applied indexes and a leader. If metal1 leads, transfer with `move-leader <healthy-survivor-ID>` against the leader and verify. Run `k3s etcd-snapshot save` and `k3s etcd-snapshot ls` on a survivor; privately copy the snapshot and matching `/var/lib/rancher/k3s/server/token` off-node and verify checksums and restrictive permissions. Never print or regenerate the token. Two survivors tolerate no further loss.
3. **Evacuate.** Cordon metal1. Check pod owners, PDBs, local data and backups. Disable Longhorn scheduling there and request replica eviction. Confirm affected volumes have their required RW replicas on distinct other hosts, not rebuilding WO copies. Drain with `kubectl drain metal1 --ignore-daemonsets`; resolve blockers without forcing data loss. Verify no remaining attachments or replicas there.
4. **Retire the old identity.** On metal1 run `systemctl disable --now k3s` and verify it stays stopped. Run `kubectl delete node metal1`. Verify the old etcd member, Node and `kube-system` Secret `metal1.node-password.k3s` are gone, both survivors agree on a leader, and Longhorn has reconciled stale node/disk records. Stop if any check fails.

### Boot and monitor

Use a second terminal for monitoring and cleanup. Confirm only metal1 will network-boot. The offer is unattended and wipes the inventory disk; offering it does not reboot running hosts. `boot.yml` starts PXE and sends WoL to **all** inventory hosts. Do not limit it or start partway through. Skip Terraform and GPU detection:

```sh
unset DOCKER_CONTEXT
export DOCKER_HOST=ssh://root@pkmn-box.johto.lajas.tech
docker info --format "{{.Name}} {{.ID}}"  # verify Unraid before continuing
ansible-playbook -i inventories/prod.yml boot.yml -e '{"has_virtual_machines":false,"has_gpu_nodes":false}'
```

For an online machine wait for `boot.yml` to finish, check the served `http://10.137.0.155/init-config/00:23:24:ab:8e:05.ks` against disk, network, root public key and Fedora media, then set `efibootmgr -n XXXX` on metal1 (replace XXXX with its IPv4 entry), verify BootNext and reboot. For a cold wake, set and verify BootNext **before** poweroff, then run the same play; WoL can start installation immediately. BootNext is one-shot. A successful wait might be the old OS.

On the same verified Docker endpoint, follow `docker logs -f files-dnsmasq-1` and `docker logs -f files-http-1`. Match MAC, DHCP lease, TFTP and Kickstart GET. Once the installer has fetched its boot files and Kickstart and has working networking (router supplies DHCP), run `docker stop files-dnsmasq-1`. Keep HTTP through package installation and disk reboot, then `docker stop files-http-1`. Verify both stopped with `docker ps -a`. These services persist if the play fails: repeat cleanup on interruption, retaining HTTP for an active installer. A GET is not completion. If stranded, check boot order and logs before retrying; power cycling does not re-arm BootNext. If the old OS returns keep K3s disabled, re-cordon any recreated Node and recheck storage before retrying.

### Rejoin

Authenticate the new host fingerprint independently where possible. Back up known_hosts, replace only the obsolete metal1 name/IP entries (`ssh-keygen -R 10.137.0.11` and the corresponding hostname), and pin the verified key. First-use trust risks impersonation; `ansible.cfg` disables host-key checking by default. Keep existing trust for metal0. Close stale SSH control connections before checking both keys. Check fresh root SSH with `~/.ssh/id_ed25519`, Fedora 45, disk boot and changed boot ID. Verify the API VIP `10.137.0.100:6443` and strict root SSH to metal0 (`10.137.0.10`). Leave metal0 first: even with the limit it supplies the server token by delegation. Never substitute `/etc/rancher/node/password`.

```sh
ANSIBLE_HOST_KEY_CHECKING=True ansible-playbook -i inventories/prod.yml cluster.yml --limit metal1
```

The new Node can register schedulable. Cordon it promptly, check its new UID and match the boot ID to `/proc/sys/kernel/random/boot_id`. Restore placement labels and taints, including the legacy label through the API (not K3s `node-label`):

```sh
kubectl label node metal1 node-role.kubernetes.io/master=true --overwrite
kubectl get node metal1 --show-labels
```

Verify Ready, active K3s, three healthy etcd voters including the new member, `iscsid`, `dm_crypt`, Longhorn manager and disk health. Clear eviction, restore storage scheduling, `kubectl uncordon metal1` and verify replicas and workloads recover. On failure inspect K3s logs and [token and restart recovery](roles/k3s/README.md) before retrying the limited join. Do not reinitialize or widen the limit: missing fingerprints trigger restarts. This limit skips kubeconfig refresh and localhost Cilium.

## Scope and prior evidence

GPU roles run only on virtual GPU nodes. Both current Unraid VMs use OVMF pure-efi with `secure=no`; inventory permits the firmware reporting Secure Boot unsupported, not enabled or unknown.

On an earlier revision, Fedora 45 PXE/rejoin was exercised on metal4 and metal5. All inventory hosts passed the boot wait and cluster roles; CUDA and ClusterPlex NVENC worked on existing GPU nodes. Fresh GPU installation, ground-zero initialization, and Terraform VM creation were not exercised. For replacement of the first master, temporarily put a healthy survivor first and restore inventory order after rejoin. Use the unfiltered cluster play to initialize addons for a new cluster.
