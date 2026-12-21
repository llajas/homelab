# Keycloak writer switch — preparation only

`useCnpg: false` keeps Keycloak on `keycloak-postgresql` database `keycloak`.
The separate `cnpg-keycloak` chart can create Database `keycloak-mixed` on sync
**even while the switch is off**. Its SQL name is `keycloak_mixed`. Leave the
`pg-keycloak` bootstrap database `keycloak` and initdb settings untouched.
Both databases share owner `keycloak`; the generated app URI/dbname still points
to the bootstrap database. Explicitly select `keycloak_mixed` for all CNPG
clients, restores, probes and logical backups. Retain the source Deployment,
Service, credentials and directly managed `keycloak` PVC in both modes.

## Before activation

1. Rebuild pinned dependencies, lint and compare both modes against Argo inputs.
   Check auto-sync, active operations and drift. Before publication rule out a
   conflicting Database CR **and** SQL database, check storage headroom, and
   strictly server-dry-run the rendered Database. After approved sync require
   `status.applied: true` and verify the actual catalog, not just Argo health.
   Locale is immutable; stop on mismatch. Never drop, rename or reinitialize
   either database. Retention is not a backup.
2. Verify tenant grants (reader limited to `pg-keycloak-app`), primary ingress,
   SecretStore and ESO projection (`password`, `ca.crt`). Check the public root
   in `files/pg-keycloak-ca.crt`, fingerprint, expiry and writer SAN; recheck
   trust and restart Keycloak on credential or CA rotation. Use the deployed
   driver in a tokenless probe outside Service selectors, not Keycloak startup:
   `jdbc:postgresql://pg-keycloak-rw.cnpg-keycloak.svc.cluster.local:5432/keycloak_mixed?sslmode=verify-full&sslrootcert=/etc/keycloak-db/ca.crt`.
   Require a read-only transaction as `keycloak`, TLS in `pg_stat_ssl` for this
   backend and a primary with the client label. Require denial without the label
   and failures for bad trust, wrong hostname and plaintext.
3. On the primary and independently on each caught-up standby, connect to
   `keycloak_mixed` and check the following (expect recovery only on standbys,
   owner `keycloak`, UTF8, `c`, `C`, `en_US.UTF-8`):

   ```sql
   SELECT current_database(), pg_is_in_recovery(), pg_get_userbyid(datdba),
          pg_encoding_to_char(encoding), datlocprovider, datcollate, datctype
   FROM pg_database WHERE datname = current_database();
   ```

4. Rehearse on an isolated clone, including realm import, identity lookup,
   broker login and rollback. The mixed-locale drill matched stored values,
   ordering and case transforms on the sampled data, **not all future inputs**.
   Synthetic `UPPER('ß')` changed from `ẞ` to `ß` and `UPPER('Straße')` from
   `STRAẞE` to `STRAßE`. Synthetic ordering and `LOWER` matched. Review this
   difference before cutover; SQL parity does not prove application behavior.

## Approved maintenance window only

1. Arrange independent admin access and a login tester. Hold traffic, automation
   and all writers, stop only Keycloak and confirm no writers remain. Protect a
   fresh `pg_dump -Fc -d keycloak` from the **source** and frozen parity report.
   Verify checksum and archive contents. On the CNPG writer verify the sibling
   is empty, then restore once as `keycloak` with `pg_restore -d keycloak_mixed
   --single-transaction --exit-on-error --no-owner --no-acl` (no `--create`).
   Compare schema, ownership, grants, rows, sequences, indexes, realm-local
   order, folded duplicates and case-insensitive lookups against the frozen
   source. Verify quorum, replay through the restore LSN and both replicas.
2. Before reopening require a completed **populated** Barman base backup of
   `pg-keycloak` and verify remote WAL coverage through the recovery point.
   Physical backups cover the whole cluster, not just the sibling. Record the
   backup ID, timeline and UTC target. Prove PITR on a separate isolated cluster
   with no writes to the source archive: connect explicitly to `keycloak_mixed`,
   repeat catalog and frozen parity checks and verify index integrity. An empty
   bootstrap DB or a successful backup alone proves no such recovery.
3. Under hold switch only the Keycloak Deployment (`useCnpg: true`, no prune).
   Check health, issuer discovery, TLS sessions on `keycloak_mixed`, no old
   clients, authenticated broker login and archiving of accepted writes.
   Startup and login may write. Revert to `false` only if no durable changes
   need preserving; otherwise or if uncertain, isolate and reconcile both sides
   first. Require proven populated recovery and separate approval for retirement.
