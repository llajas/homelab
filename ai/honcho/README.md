# Honcho

Argo CD discovers this chart through the repository `ai/*` ApplicationSet. It deploys an isolated Honcho memory stack into the `honcho` namespace: a private API, a private deriver worker, and a single-replica pgvector PostgreSQL StatefulSet. The API is available only through the in-cluster `honcho-api` ClusterIP Service on TCP 8000. The database uses the headless `honcho-postgres` service for stable StatefulSet DNS and is not exposed outside the namespace.

## Deliberate Redis omission

Redis is intentionally not deployed. Both Honcho Deployments set `CACHE_ENABLED=false`; no cache Service, workload, or persistence is created. This keeps the initial state surface limited to PostgreSQL and avoids introducing a second data store before the memory path has been validated.

## Required 1Password item and Kubernetes Secret

The chart declares two OnePasswordItems. The runtime Secret `honcho-runtime` in namespace `honcho` needs these fields:

- `POSTGRES_PASSWORD`
- `DB_CONNECTION_URI`
- `LLM_OPENAI_API_KEY`
- `AUTH_JWT_SECRET`

Keep `LLM_OPENAI_API_KEY` a placeholder (`ollama`). Only API and deriver receive `honcho-openai` field `apiKey` as `HONCHO_TERRA_KEY`. All generation uses GPT-6.1 Terra (Chat Completions, reasoning effort none for tool support). Relevant conversation and memory context goes to OpenAI. Embeddings use local `qwen3-embedding:4b` at 1536 dimensions with a separate placeholder; do not rebuild the index.

Manual rollout: sync the honcho-openai OnePasswordItem first, wait for Ready, then selectively sync honcho-api and honcho-deriver Deployments. Check readiness, retrieval and queue failures. For rollback revert the change, sync both Deployments before removing the unused Secret source. Keep the previous Ollama chat alias available until verified.

Use this exact `DB_CONNECTION_URI` format, replacing only `<POSTGRES_PASSWORD>` with the matching item value and percent-encoding it when required by a PostgreSQL URI:

```text
postgresql+psycopg://honcho:<POSTGRES_PASSWORD>@honcho-postgres.honcho.svc.cluster.local:5432/honcho
```

This SQLAlchemy URI is for Honcho; PostgreSQL readiness does not consume it. `POSTGRES_PASSWORD` initializes PostgreSQL as the fixed `honcho` database user. The API and deriver load the runtime Secret, while PostgreSQL reads only `POSTGRES_PASSWORD`. No credential material or OnePassword item identifier belongs in Git.

## Creation order

1. Create the `honcho` namespace and both 1Password items.
2. Sync the chart's OnePasswordItems for `honcho-runtime` and `honcho-openai`.
3. Confirm both are Ready before syncing workloads.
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

Every workload disables service-account token automount and uses the `honcho` ServiceAccount, which has no RBAC bindings. Default-deny NetworkPolicies apply to all pods. Only same-namespace traffic may reach the API on TCP 8000. The API and deriver may reach PostgreSQL on TCP 5432, kube-dns on TCP/UDP 53, and the `open-webui` namespace's Ollama Service on TCP 11434 for embeddings, plus outbound TCP 443 including OpenAI for generation; the migration Job may reach only PostgreSQL and kube-dns. PostgreSQL accepts TCP 5432 only from the API, deriver, and migration Job. No public ingress is created.

This PR deploys only the isolated service. It does not enable Honcho in the Hermes profile; provider configuration is a separate post-validation change.
