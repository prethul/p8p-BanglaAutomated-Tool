# Storage

The initial Alembic revision defines users, workspaces, workspace_members, workflows, workflow_versions, executions, execution_steps, execution_events, credentials, webhooks, schedules, workflow_templates, usage_logs, audit_logs, ai_generation_history and one-use oauth_states. PostgreSQL uses UUID, JSONB and timestamp with time zone. SQLite is the single-process development option.

A workspace member is unique per user and workspace. Owner and admin can rename a workspace. Owners can grant membership to registered accounts. Viewers are read-only. Each version number is unique per workflow and each event sequence per execution. Foreign keys associate child records with their parent. Draft and published pointers are independent.

Native development defaults to `backend/pilot.db`, resolved relative to the backend package so launching from a different working directory does not create a second database. After updating the project, apply pending schema changes from `backend` with `uv run alembic upgrade head`. The Studio Database page shows workspace-scoped workflow, execution and task records; it does not expose credentials or private account data.

Migration 8201 adds forced PostgreSQL row security for tenant resources. SQLAlchemy transactions start with the internal system scope. After membership verification the API sets a transaction-local workspace ID and binds it again on subsequent transactions. This is defense in depth for scoped requests. Workers, identity bootstrap, OAuth state lookup and webhook routing need cross-tenant access. Keep credentials and privileged database access private. Table owners with BYPASSRLS and superusers bypass policies. Compose switches to a dedicated non-superuser role for SQLAlchemy sessions.

After RETENTION_DAYS the scheduler clears completed runs' input/output payloads and those of their steps. Versions, AI prompts, error messages, OAuth state rows and account metadata have separate lifetimes. Include them in your data deletion policy. An archived workflow retains its versions and history.
