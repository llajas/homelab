# Honcho

Argo CD discovers this chart through the repository `apps/*` ApplicationSet. It deploys an isolated Honcho memory stack into the `honcho` namespace: a private API, a private deriver worker, and a single-replica pgvector PostgreSQL StatefulSet. The API is available only through the in-cluster `honcho-api` ClusterIP Service on TCP 8000. The database uses the headless `honcho-postgres` service for stable StatefulSet DNS and is not exposed outside the namespace.

## Deliberate Redis omission

Redis is intentionally not deployed. Both Honcho Deployments set `CACHE_ENABLED=false`; no cache Service, workload, or persistence is created. This keeps the initial state surface limited to PostgreSQL and avoids introducing a second data store before the memory path has been validated.

## Required 1Password item and Kubernetes Secret

This chart does not create a OnePasswordItem because the dedicated item has not yet been created and no item UUID is fabricated here. Before an Argo CD sync, create and sync a dedicated 1Password item so the existing Kubernetes Secret `honcho-runtime` in namespace `honcho` contains exactly these field names:

- `POSTGRES_PASSWORD`
- `DB_CONNECTION_URI`
- `LLM_OPENAI_API_KEY`
- `AUTH_JWT_SECRET`

`LLM_OPENAI_API_KEY` does not need to be a real OpenAI key: every Honcho LLM feature (deriver, dialectic, summary, dream, embeddings) is redirected via `values.yaml`'s `llm` block to the in-cluster Ollama service (`open-webui-ollama.open-webui.svc.cluster.local:11434`), which only checks this field for truthiness. Use any non-empty placeholder, e.g. `ollama`.

Use this exact `DB_CONNECTION_URI` format, replacing only `<POSTGRES_PASSWORD>` with the matching item value and percent-encoding it when required by a PostgreSQL URI:

```text
postgresql+psycopg://honcho:<POSTGRES_PASSWORD>@honcho-postgres.honcho.svc.cluster.local:5432/honcho
```

This SQLAlchemy URI is for Honcho; PostgreSQL readiness does not consume it. `POSTGRES_PASSWORD` initializes PostgreSQL as the fixed `honcho` database user. The API and deriver load the runtime Secret, while PostgreSQL reads only `POSTGRES_PASSWORD`. No credential material or OnePassword item identifier belongs in Git.

## Creation order

1. Create the `honcho` namespace and the dedicated 1Password item.
2. Configure the external secret sync to create `honcho-runtime` with the four fields above.
3. Confirm the Secret exists before syncing this chart.
4. Argo CD applies the ServiceAccount, PostgreSQL init ConfigMap, and database Service at sync wave `-2`; PostgreSQL at `-1`; then runs the `honcho-migrate` Sync hook at `0` and waits for it to succeed before starting the API and deriver at `1`.
5. PostgreSQL initialization creates `vector`, `pg_trgm`, and `btree_gin`. The migration Job waits with `pg_isready`, runs `scripts/provision_db.py` idempotently to create the Honcho schema, and is deleted after succeeding.

## Backup and restore

The PostgreSQL PVC is a single 10Gi ReadWriteOnce claim. Back up logical PostgreSQL data and test restores before relying on memory data; application images and manifests do not replace database backups. Restore only while the API and deriver are stopped, into a compatible pgvector PostgreSQL 17 instance, then restart the workloads and verify `/health`. The extension initialization SQL is first-boot only and does not replace an application-data restore.

## Validation after the Secret is synced

```bash
kubectl -n honcho get secret honcho-runtime
kubectl -n honcho get pods
kubectl -n honcho get networkpolicy
kubectl -n honcho wait --for=condition=ready pod -l app.kubernetes.io/component=postgres --timeout=5m
kubectl -n honcho wait --for=condition=available deployment/honcho-api --timeout=5m
kubectl -n honcho get endpoints honcho-api
```

Run an in-namespace client pod if an API request must be tested; there is deliberately no route, ingress, LoadBalancer, or public path. Confirm the API `/health` endpoint succeeds through `honcho-api:8000` from an allowed same-namespace workload.

## Isolation boundaries

Every workload disables service-account token automount and uses the `honcho` ServiceAccount, which has no RBAC bindings. Default-deny NetworkPolicies apply to all pods. Only same-namespace traffic may reach the API on TCP 8000. The API and deriver may reach PostgreSQL on TCP 5432, kube-dns on TCP/UDP 53, and the `open-webui` namespace's Ollama Service on TCP 11434 for all LLM/embedding calls; the migration Job may reach only PostgreSQL and kube-dns. PostgreSQL accepts TCP 5432 only from the API, deriver, and migration Job. No public ingress is created.

This PR deploys only the isolated service. It does not enable Honcho in the Hermes profile; provider configuration is a separate post-validation change.
