\set ON_ERROR_STOP on

-- Run manually as the PostgreSQL administrative account.
-- This script changes ownership and privileges only in orchestrai_checkpoints.

\getenv migrator_password ORCHESTRAI_CHECKPOINT_MIGRATOR_PASSWORD

\connect orchestrai_checkpoints

-- Fail before making changes if the expected LangGraph schema is incomplete.
DO $$
DECLARE
    required_table TEXT;
BEGIN
    FOREACH required_table IN ARRAY ARRAY[
        'checkpoint_blobs',
        'checkpoint_migrations',
        'checkpoint_writes',
        'checkpoints'
    ]
    LOOP
        IF to_regclass(format('public.%I', required_table)) IS NULL THEN
            RAISE EXCEPTION 'Required checkpoint table public.% is missing; migration aborted.',
                required_table;
        END IF;
    END LOOP;
END;
$$;

SELECT format(
    'CREATE ROLE orchestrai_checkpoint_migrator LOGIN PASSWORD %L',
    :'migrator_password'
)
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles
    WHERE rolname = 'orchestrai_checkpoint_migrator'
) \gexec

ALTER ROLE orchestrai_checkpoint_migrator
    PASSWORD :'migrator_password';

GRANT CONNECT ON DATABASE orchestrai_checkpoints
    TO orchestrai_checkpoint_migrator;

REVOKE CREATE ON SCHEMA public FROM PUBLIC;

GRANT USAGE, CREATE ON SCHEMA public
    TO orchestrai_checkpoint_migrator;

GRANT USAGE ON SCHEMA public
    TO orchestrai_checkpoint;

-- Transfer ownership to the dedicated schema migration account.
ALTER TABLE public.checkpoint_blobs
    OWNER TO orchestrai_checkpoint_migrator;
ALTER TABLE public.checkpoint_migrations
    OWNER TO orchestrai_checkpoint_migrator;
ALTER TABLE public.checkpoint_writes
    OWNER TO orchestrai_checkpoint_migrator;
ALTER TABLE public.checkpoints
    OWNER TO orchestrai_checkpoint_migrator;

-- Remove broad/ownership-era grants from the runtime account, then
-- restore only the DML permissions required by the application.
REVOKE ALL PRIVILEGES ON TABLE
    public.checkpoint_blobs,
    public.checkpoint_migrations,
    public.checkpoint_writes,
    public.checkpoints
FROM orchestrai_checkpoint;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    public.checkpoint_blobs,
    public.checkpoint_migrations,
    public.checkpoint_writes,
    public.checkpoints
TO orchestrai_checkpoint;

REVOKE CREATE ON SCHEMA public FROM orchestrai_checkpoint;

-- Future tables created by the migrator receive the same runtime DML grants.
ALTER DEFAULT PRIVILEGES
    FOR ROLE orchestrai_checkpoint_migrator
    IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES
    TO orchestrai_checkpoint;

SELECT
    'Checkpoint ownership and runtime privileges migrated. Verify before removing runtime setup().'
    AS result;
