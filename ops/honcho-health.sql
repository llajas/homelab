WITH live AS (
  SELECT public_id, workspace_name, tenant_id, created_at
  FROM public.messages
  WHERE deleted_at IS NULL AND workspace_name='lajas-tech-homelab'
), coverage AS (
  SELECT m.public_id,m.tenant_id,m.created_at,
         count(e.message_id) FILTER (WHERE e.embedding IS NOT NULL AND
           (vector_dims(e.embedding)<>1536 OR vector_norm(e.embedding)=0)) AS bad,
         bool_and(e.message_id IS NOT NULL AND e.sync_state IS NOT DISTINCT FROM 'synced'
           AND e.embedding IS NOT NULL AND vector_dims(e.embedding)=1536
           AND vector_norm(e.embedding)>0) AS complete
  FROM live m LEFT JOIN public.message_embeddings e
    ON e.message_id=m.public_id AND e.workspace_name=m.workspace_name
    AND e.tenant_id IS NOT DISTINCT FROM m.tenant_id
  GROUP BY m.public_id,m.tenant_id,m.created_at
), q AS (
  SELECT count(*) FILTER (WHERE NOT processed AND error IS NULL) AS pending,
         count(*) FILTER (WHERE processed AND error IS NULL) AS succeeded,
         count(*) FILTER (WHERE processed AND error IS NOT NULL) AS failed
  FROM public.queue WHERE workspace_name='lajas-tech-homelab' AND task_type='representation'
)
SELECT count(*) AS messages,
       count(*) FILTER (WHERE complete IS NOT TRUE AND created_at<now()-interval '15 minutes') AS overdue,
       coalesce(sum(bad),0) AS invalid_chunks,
       (SELECT count(*) FROM public.documents WHERE workspace_name='lajas-tech-homelab'
         AND deleted_at IS NULL AND embedding IS NOT NULL
         AND (vector_dims(embedding)<>1536 OR vector_norm(embedding)=0)) AS invalid_observations,
       (SELECT pending FROM q) AS pending,(SELECT succeeded FROM q) AS succeeded,(SELECT failed FROM q) AS failed
FROM coverage;
