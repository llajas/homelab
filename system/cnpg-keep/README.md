# Keep writer

Confirm `cnpg-system` watches `cnpg-keep` and both controllers are ready before starting Keep. Check `kubectl -n cnpg-keep get cluster pg-keep` for three ready instances and the `pg-keep-rw` endpoint. [Keep v0.55.0 tests](https://github.com/keephq/keep/blob/v0.55.0/tests/e2e_tests/docker-compose-e2e-postgres.yml) use stock PostgreSQL 13; its migrations show no extra extension requirement. Use the fleet's PostgreSQL 17 with database owner `keep`, not superuser.

## Application handoff

As an authorized operator, export **only the public CA** after bootstrap and at CA rotation. From the application checkout, verify its fingerprint before committing the certificate. Never grant the reader access to the CA Secret (it holds a private key).

```bash
set -euo pipefail
mkdir -p platform/keep/files
ca=platform/keep/files/pg-keep-ca.crt
kubectl -n cnpg-keep get secret pg-keep-ca -o jsonpath='{.data.ca\.crt}' | base64 -d | openssl x509 -outform PEM -out "$ca"
openssl x509 -in "$ca" -noout -fingerprint -sha256 -dates
```

Like Atuin, have ESO use `keep/keep-cnpg-reader` to select `fqdn-uri` from `cnpg-keep/pg-keep-app` (RBAC authorizes that Secret, not individual keys). Mount the public file, set `sslmode=verify-full` and `sslrootcert` to its mounted path, and reconnect on rotation. Check TLS, a writable connection and migrations from the API before accepting events. Verify other components cannot connect.

## Private backups (off at bootstrap)

1. Before accepting durable writes, provision an empty private Garage bucket `cnpg-keep` and dedicated bucket-only read/write key, no owner or global create. Store `username`, `password`, `region` in `homelab/cnpg-keep-barman` in 1Password.
2. Review and sync `archive: preflight`. Verify the generated Secret's ownership and fields, CA and signed HTTPS put/get/list/delete on the allowed path from each eligible node, spare sidecar capacity and unused `pg17-v1/pg-keep` prefix. Use a fresh prefix on reinitialization.
3. Only then review `archive: enabled` together with `backups: true` for pg-keep in `system/cnpg-system/values.yaml`. Verify remote WAL, `kubectl -n cnpg-keep get backups.postgresql.cnpg.io`, backup freshness metrics and isolated recovery. The immediate backup repeats daily at 03:45 UTC; retention is seven days.

On archive failure stop incoming writes and check WAL backlog and disk space. If disabling, return to preflight and turn off the inventory flag; explicitly suspend the retained schedule first. Preserve the archive, cluster, operator registration and PVCs during rollback; do not revert tenant registration under a live database.
