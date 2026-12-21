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

The 100 Mi `atuin-config` claim at `/config` is separate from PostgreSQL
and its backups.

## Verification and recovery

Check the Argo applications, `GET /healthz`, a normal client `atuin sync`,
the server's TLS session on the primary and the most recent archived WAL.

`pg-atuin` is authoritative. A Git revert cannot recover sync records.
For database recovery, stop Atuin in Git and confirm zero writers. Restore
from Garage into an isolated CNPG cluster with a fresh archive prefix.
Verify the recovery point, records and TLS trust before redirecting Atuin
and resuming sync.
