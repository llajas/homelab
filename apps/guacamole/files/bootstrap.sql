BEGIN;
SELECT pg_advisory_xact_lock(714021);
SELECT to_regclass($$public.guacamole_entity$$) IS NULL AS fresh \gset
\if :fresh
  \i /schema/001.sql
  -- Only the verified Kanidm subject; never import the default admin.
  INSERT INTO guacamole_entity(name,type) VALUES (:'owner',$$USER$$) RETURNING entity_id \gset
  INSERT INTO guacamole_user(entity_id,password_hash,password_date)
    VALUES (:entity_id,sha256(gen_random_uuid()::text::bytea),now());
  INSERT INTO guacamole_system_permission(entity_id,permission) VALUES (:entity_id,$$ADMINISTER$$);
  INSERT INTO guacamole_connection_group(connection_group_name) VALUES ($$KubeVirt$$);
\endif
COMMIT;
