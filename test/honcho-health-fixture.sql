-- Disposable loopback DB only. Expected -XqAt output: 6|4|2|1|1|1|1
\set ON_ERROR_STOP on
SELECT current_database()='honcho_fixture' AND inet_server_addr() = '127.0.0.1'::inet AS isolated \gset
\if :isolated
\else
  DO $$ BEGIN RAISE EXCEPTION 'Expected a disposable local honcho_fixture database'; END $$;
\endif
BEGIN;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE public.messages(public_id text, workspace_name text, tenant_id text, created_at timestamptz, deleted_at timestamptz);
CREATE TABLE public.message_embeddings(message_id text, workspace_name text, tenant_id text, embedding vector, sync_state text);
CREATE TABLE public.documents(workspace_name text, deleted_at timestamptz, embedding vector);
CREATE TABLE public.queue(workspace_name text, task_type text, processed boolean, error text, created_at timestamptz);
INSERT INTO public.messages SELECT id,'lajas-tech-homelab',NULL,now()-interval '1 hour',NULL FROM unnest(ARRAY['ok','partial','missing','zero','wrong']) id;
INSERT INTO public.messages VALUES ('fresh','lajas-tech-homelab',NULL,now(),NULL),('gone','lajas-tech-homelab',NULL,now()-interval '1 hour',now());
INSERT INTO public.message_embeddings SELECT id,'lajas-tech-homelab',NULL,array_fill(1::real,ARRAY[1536])::vector,'synced' FROM unnest(ARRAY['ok','ok','partial']) id;
INSERT INTO public.message_embeddings VALUES
 ('partial','lajas-tech-homelab',NULL,NULL,'pending'),
 ('missing','lajas-tech-homelab','other',array_fill(1::real,ARRAY[1536])::vector,'synced'),
 ('zero','lajas-tech-homelab',NULL,array_fill(0::real,ARRAY[1536])::vector,'synced'),
 ('wrong','lajas-tech-homelab',NULL,'[1,2]'::vector,'synced');
INSERT INTO public.documents VALUES ('lajas-tech-homelab',NULL,'[1,2]'::vector);
INSERT INTO public.queue SELECT 'lajas-tech-homelab','representation',done,err,now()-interval '1 hour'
FROM (VALUES (true,NULL::text),(true,'synthetic'),(false,NULL::text)) x(done,err);
\ir ../ops/honcho-health.sql
ROLLBACK;
