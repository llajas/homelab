# Atuin

The `apps/*` ApplicationSet deploys the sync server with registration closed.
Atuin listens on port 8888 behind the HTTPS route. Client configuration is unchanged:

```toml
sync_address = "https://atuin.lajas.tech"
```

## PostgreSQL

The `cnpg-atuin` application owns PostgreSQL and its Garage backups. The
`atuin-cnpg-reader` service account lets External Secrets read only the CNPG
application Secret. The resulting `atuin-cnpg` Secret supplies `ATUIN_DB_URI`
and the public CA for `verify-full`. Check `files/pg-atuin-ca.crt` against
`cnpg-atuin/pg-atuin-ca` (`ca.crt` only) when renewing trust. On credential
or CA rotation verify Secret sync and restart the server: the environment
is read at startup. Never copy a CA key or database URI into Git.

The old PostgreSQL Deployment is stopped. Keep its `atuin-database` claim
and original `atuin-secrets` item unchanged pending acceptance. The 100 Mi
`atuin-config` claim is separate and remains mounted at `/config`.

## Verification and rollback

Check the Argo applications, `GET /healthz`, a normal client `atuin sync`,
the server's TLS session on the primary and the most recent archived WAL.

If reverting, first set the Atuin controller to zero replicas in Git and
verify zero writers. Before new writes, revert to the stopped-app revision
and wait for the old PostgreSQL Deployment to be ready before restoring
the original app replica count. If writes have occurred or are uncertain,
preserve both databases and reconcile first; starting the old writer
would discard new sync records. Do not reuse a populated archive prefix
for a new cluster.
