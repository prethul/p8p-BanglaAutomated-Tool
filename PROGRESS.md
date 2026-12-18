# Implementation
Local development build implemented and exercised on Windows with Node 24 and Python 3.14. See TASKS.md and README.md for scope and commands. Native development uses SQLite and local threads. Hosting uses a separate Compose configuration.

## Latest checks

- 17 backend tests passed. Coverage includes tenant permissions, idempotency, event replay, schedules, branching, retries, concurrent execution, AI memory and correction with deterministic models, integration fixtures and redaction.
- 2 frontend unit tests passed. TypeScript, ESLint and Ruff passed. Next.js production compilation succeeded.
- 2 Playwright tests passed on Chrome. Registration, workspace creation, graph editing, live JSONPlaceholder data, execution details, reload, webhook routing and automatic scheduling ran locally. The browser AI preview used a fixture.
- Applied Alembic revisions through 8201 to a fresh SQLite database. Alembic check found no drift. PostgreSQL SQL generated offline. Compose YAML parsed. Docker, Postgres and Redis were unavailable for service verification.

## Outstanding verification and limits

Use docs/integrations.md for hosted Supabase email confirmation, Google sign-in, reset, live OpenAI, Telegram and Google OAuth tests. These need administrator configuration and test accounts. The live AI generator uses the server key. External credentials have not been supplied.

No public deployment has been performed. Validate Postgres policies under the runtime role, Redis notifications, Beat and Celery with real services, backup recovery, outbound firewall restrictions and concurrency under load. Run the GitHub Actions workflow in the target repository. The system drive had no free space during development. Use the project drive cache settings in README.md.

Advanced JSON fields use CodeMirror. Variable selection covers upstream nodes and common paths. Full field discovery, inline expression highlighting, spreadsheet browsing, AI price estimates, drag-group clipboard remapping and comprehensive accessibility review remain limited. Sheets uses manual ID and tab entry. Clock is the sole AI tool. Memory is limited to manual runs of the same revision. Automatic retries cover safe reads. Cancellation cannot recall delivered writes. Checkout data, provider secrets and runtime databases are excluded from source control.
