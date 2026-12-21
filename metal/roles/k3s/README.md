# K3s bootstrap recovery

A server directory without its server token is ambiguous: it may contain an
interrupted initialization or real cluster state. The role intentionally stops
and never generates a replacement token for it. A join-token alone does not
prove that it is safe to initialize again.

For a known fresh, interrupted first-server bootstrap, stop K3s first and
inspect the configured `k3s_data_dir/server` and every other master. Preserve
backups and verify that no cluster or peer server data needs recovery. If the
first server directory is genuinely empty, an operator may remove **only that
empty directory** with `rmdir` and rerun the first master; do not use recursive
deletion. The existing join token remains in place. If the directory is not
empty, or its history is uncertain, stop and recover the original server token
and cluster state from a trusted backup instead; do not reset or reinitialize
the cluster based on this procedure. The peer checks still run on rerun.

`k3s_data_dir` is used by K3s as well as the role. Changing it on an existing
node is not a data migration: migrate and verify state separately before changing
the setting. Do not set a conflicting `data-dir` in `k3s_server_config`.

The role records a root-readable applied-input fingerprint next to the join
token after a successful service operation. A missing or different fingerprint
causes a restart, including after an interrupted copy. The first run with this
mechanism therefore restarts each existing node once; run the serial playbooks
for servers. Do not delete the fingerprint merely to request a restart: use
`k3s_force_restart`. A crash after restart but before recording may cause one
additional restart on rerun.
