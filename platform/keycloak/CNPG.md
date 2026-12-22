# Keycloak database recovery

`pg-keycloak` in `cnpg-keycloak` is authoritative. Use `keycloak_mixed`
explicitly for Keycloak, probes, logical backups and recovery. The generated
app URI defaults to the separate bootstrap database `keycloak`.

The old PostgreSQL workload and Service are retired. The unmounted `keycloak`
PVC holds pre-cutover data only. Do not roll back to a pre-cutover ReplicaSet
or point traffic at that copy: reconcile later writes first. Removing the PVC
requires separate approval; the volume has a Delete reclaim policy.

## Verify the writer

1. Verify tenant grants (reader limited to `pg-keycloak-app`), primary ingress,
   SecretStore and ESO projection (`password`, `ca.crt`). Check the public root
   in `files/pg-keycloak-ca.crt`, fingerprint, expiry and writer SAN; recheck
   trust and restart Keycloak on credential or CA rotation. Use the deployed
   driver in a tokenless probe outside Service selectors, not Keycloak startup:
   `jdbc:postgresql://pg-keycloak-rw.cnpg-keycloak.svc.cluster.local:5432/keycloak_mixed?sslmode=verify-full&sslrootcert=/etc/keycloak-db/ca.crt`.
   Require a read-only transaction as `keycloak`, TLS in `pg_stat_ssl` for this
   backend and a primary with the client label. Require denial without the label
   and failures for bad trust, wrong hostname and plaintext.
2. On the primary and independently on each caught-up standby, connect to
   `keycloak_mixed` and check the following (expect recovery only on standbys,
   owner `keycloak`, UTF8, `c`, `C`, `en_US.UTF-8`):

   ```sql
   SELECT current_database(), pg_is_in_recovery(), pg_get_userbyid(datdba),
          pg_encoding_to_char(encoding), datlocprovider, datcollate, datctype
   FROM pg_database WHERE datname = current_database();
   ```

## Recovery

Physical backups cover the entire cluster. Restore a populated Barman backup
and contiguous WAL into an isolated cluster with read-only archive access.
Check timeline, recovery point, catalog, data parity and index integrity in
`keycloak_mixed` before considering promotion. Keep writers isolated until
changes since the recovery point are accounted for. Check TLS, issuer discovery
and broker login after reopening.

The mixed locale preserved stored ordering and case mappings during migration.
Synthetic SQL `UPPER('ß')` returned `ẞ` on Alpine and `ß` on glibc.
