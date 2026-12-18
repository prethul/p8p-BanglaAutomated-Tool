-- Run once on an empty Compose database before exposing the application.
CREATE ROLE flowpilot_runtime NOLOGIN NOSUPERUSER NOBYPASSRLS;
GRANT flowpilot_runtime TO pilot;
GRANT USAGE, CREATE ON SCHEMA public TO flowpilot_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE pilot IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO flowpilot_runtime;
