-- The read-only user for AI-written SQL (task 3.1, D032). Safe to run again.
-- It can read every table and view in the public schema and nothing else:
-- no writes, no temporary tables, no new objects, 5 seconds per query.
-- Locally it logs in without a password (like the owner); a hosted database
-- will need one, stored outside the repo.

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'finsight_reader') THEN
        CREATE ROLE finsight_reader LOGIN;
    END IF;
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO finsight_reader', current_database());
    -- Every role may create temporary tables by default; the reader must not.
    EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
END $$;

ALTER ROLE finsight_reader NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS
    CONNECTION LIMIT 10;
ALTER ROLE finsight_reader SET default_transaction_read_only = on;
ALTER ROLE finsight_reader SET statement_timeout = '5s';
ALTER ROLE finsight_reader SET idle_in_transaction_session_timeout = '30s';

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO finsight_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO finsight_reader;
-- Views dropped and created again by a rebuild (create_tables) keep the grant.
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO finsight_reader;
