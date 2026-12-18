\set ON_ERROR_STOP on

\getenv app_password ORCHESTRAI_APP_PASSWORD
\getenv checkpoint_password ORCHESTRAI_CHECKPOINT_PASSWORD
\getenv checkpoint_migrator_password ORCHESTRAI_CHECKPOINT_MIGRATOR_PASSWORD
\getenv readonly_password ORCHESTRAI_READONLY_PASSWORD

SELECT format('CREATE ROLE orchestrai_app LOGIN PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'orchestrai_app') \gexec

SELECT format('CREATE ROLE orchestrai_checkpoint LOGIN PASSWORD %L', :'checkpoint_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'orchestrai_checkpoint') \gexec

SELECT format('CREATE ROLE orchestrai_checkpoint_migrator LOGIN PASSWORD %L', :'checkpoint_migrator_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'orchestrai_checkpoint_migrator') \gexec

SELECT format('CREATE ROLE orchestrai_readonly LOGIN PASSWORD %L', :'readonly_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'orchestrai_readonly') \gexec

ALTER ROLE orchestrai_app PASSWORD :'app_password';
ALTER ROLE orchestrai_checkpoint PASSWORD :'checkpoint_password';
ALTER ROLE orchestrai_checkpoint_migrator PASSWORD :'checkpoint_migrator_password';
ALTER ROLE orchestrai_readonly PASSWORD :'readonly_password';

ALTER ROLE orchestrai_readonly SET default_transaction_read_only = on;
ALTER ROLE orchestrai_readonly SET statement_timeout = '15s';

GRANT CONNECT ON DATABASE orchestrai_business TO orchestrai_app;
GRANT CONNECT ON DATABASE orchestrai_business TO orchestrai_readonly;
GRANT CONNECT ON DATABASE orchestrai_checkpoints TO orchestrai_checkpoint;
GRANT CONNECT ON DATABASE orchestrai_checkpoints TO orchestrai_checkpoint_migrator;

\connect orchestrai_business

GRANT USAGE, CREATE ON SCHEMA public TO orchestrai_app;
GRANT USAGE ON SCHEMA public TO orchestrai_readonly;

GRANT SELECT ON ALL TABLES IN SCHEMA public TO orchestrai_readonly;
GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO orchestrai_readonly;

ALTER DEFAULT PRIVILEGES FOR ROLE orchestrai_app IN SCHEMA public
GRANT SELECT ON TABLES TO orchestrai_readonly;

\connect orchestrai_checkpoints

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO orchestrai_checkpoint;
GRANT USAGE, CREATE ON SCHEMA public TO orchestrai_checkpoint_migrator;

ALTER DEFAULT PRIVILEGES FOR ROLE orchestrai_checkpoint_migrator IN SCHEMA public
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO orchestrai_checkpoint;

SELECT 'Database roles and permissions configured successfully.' AS result;
