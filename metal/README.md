# Node bootstrap

Run from `metal/` on mt-silver. PXE uses Docker on `pkmn-box.johto.lajas.tech`; generated assets and Fedora media are staged on Unraid.

For an existing cluster with existing VMs, skip Terraform:

```sh
ansible-playbook -i inventories/prod.yml boot.yml -e '{"has_virtual_machines":false,"has_gpu_nodes":false}'
ansible-playbook -i inventories/prod.yml cluster.yml --limit metal
```

The boot play starts PXE and sends wake packets; it does not drain, delete, or reboot an already running node. Prepare the target, then reboot it into its network boot entry. The PXE menu defaults to an unattended destructive install on the selected inventory disk. After the installer fetches the kickstart, stop DHCP/TFTP with `docker stop files-dnsmasq-1`; keep `files-http-1` running through installation.

For control-plane replacement, temporarily put a surviving master first in the inventory and restore the order after rejoin. Reinstalled hosts have new SSH host keys. Existing Ansible configuration disables host-key checking; independently authenticate replacement keys where possible.

The older controller Ansible is incompatible with Fedora 45 Python 3.15, so Python 3.13 is bootstrapped before facts. The Fedora Server DVD repository does not include Python 3.13; the idempotent fallback installs it from Fedora repositories for PXE and other installations. Remove this workaround after upgrading controller Ansible. Package tasks use `dnf5` because that interpreter lacks system DNF bindings. GPU roles run only on virtual GPU nodes. Both current Unraid VMs use OVMF pure-efi with `secure=no`; inventory permits the firmware reporting Secure Boot unsupported, not enabled or unknown.

Fedora 45 PXE/rejoin was exercised on metal4 and metal5. All inventory hosts passed the boot wait and cluster roles; CUDA and ClusterPlex NVENC worked on existing GPU nodes. Fresh GPU installation, ground-zero initialization, and Terraform VM creation were not exercised. The Cilium addon play is excluded by `--limit metal`; use the unfiltered cluster play to initialize addons for a new cluster.

### Restricting an installation to selected nodes

For a replacement, supply an explicit list such as `-e '{"pxe_install_targets":["metal3"]}'` to `boot.yml`. The PXE DHCP configuration and unattended GRUB menu are limited to those inventory MACs, and stale kickstarts are removed from the generated and remote staged directories. The wake/connectivity play still uses the full `metal` inventory. Omitting the variable retains the original all-inventory PXE behavior for initial bootstrap; it is not safe for a single-node replacement. Do not use `--limit` as a substitute for the PXE target list. MAC filtering is an accidental-client safeguard, not authentication. Stop or isolate any previously running, broader PXE service before relying on newly staged scope; the play does not make old active service configurations safe retroactively. Confirm the selected target's MAC, disk and recovery path before an unattended install.
