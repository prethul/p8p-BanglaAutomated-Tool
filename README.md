# P8P — বাংলা অটোমেটেড টুল

An editable visual automation studio for manual, webhook and scheduled workflows. The canvas saves immutable graph revisions. Workers record inputs, outputs, branch decisions, timing and status. The public animation is simulated. Workspace runs use the actual configured services, including the Test buttons.

## Start locally without provider accounts

Use Git, Python 3.12–3.14, uv, Node 24 and npm. The native configuration uses SQLite, an in-process thread pool, a database schedule scan and development-only Argon2 accounts. Use one API process. No environment file is needed. Run from the repository root in separate terminals.

```powershell
Set-Location backend
uv sync --frozen
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open [P8P](http://localhost:3000) and register with an email and a password of at least eight characters. Local sessions last 12 hours in the current tab. Use hosted Supabase for verification, recovery and Google login. API docs are at [Swagger UI](http://localhost:8000/docs). Keep development services on loopback.

If the system drive has little space, set the following **from the root** in each PowerShell session first.

```powershell
New-Item -Force -ItemType Directory .cache
$env:TEMP = "$PWD\.cache"
$env:TMP = $env:TEMP
$env:npm_config_cache = "$PWD\.cache\npm"
$env:UV_CACHE_DIR = "$PWD\.cache\uv"
```

### First run

1. Create a workflow from scratch. Add Manual trigger. In its input JSON enter `{"amount":7000}`.
2. Use the plus at its output to add If / Else. The default condition compares `{{input.amount}}` to 5000.
3. Save and execute. Open the execution console and inspect the decision. This exercise makes no network requests.
4. For a live read, clone Simple Manual API Request from Templates. It calls JSONPlaceholder. To see both routing outcomes clone Conditional Data Processing and change the amount.
5. Select any node for parameters and last-run data. Use Ctrl/Cmd+K for search, S to save with Ctrl/Cmd, Z to undo, Shift+Z to redo with Ctrl/Cmd. Workflow settings holds import, export and version restore. Save before navigating away.

## Compose

Requires Docker Engine with Compose v2. Copy the example once if you do not have a root `.env`. Generate two secrets, then place the first in POSTGRES_PASSWORD and the second in CREDENTIAL_ENCRYPTION_KEY. Use different secrets per environment. Keep the encryption key backed up separately. Do not change it while credentials are stored.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -c "import secrets,base64;print(secrets.token_hex(24));print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
docker compose config --quiet
docker compose up --build
```

Stop native services first to free ports 3000 and 8000. Compose starts PostgreSQL, Redis, FastAPI, Celery worker, Beat and Next.js. The API applies migrations before serving. In another terminal run as needed.

```sh
docker compose exec backend alembic upgrade head
docker compose exec backend alembic check
docker compose exec backend python -m pytest tests
docker compose logs -f backend worker scheduler
docker compose down
```

Named volumes preserve PostgreSQL and Redis. The first database initialization installs a limited runtime role from infrastructure/postgres-init.sql. Existing clusters need that role and the matching grants. See [deployment](docs/deployment.md).

## Configuration

The API reads the root .env when run from backend. Native Next.js reads frontend/.env.local. For native development set NEXT_PUBLIC_API_URL there only if changing the default. Compose passes it at build time. Never put provider secrets in browser environment variables.

| Group | Variables |
|---|---|
| Host | APP_ENV, FRONTEND_URL, NEXT_PUBLIC_API_URL, WEBHOOK_BASE_URL, ALLOWED_ORIGINS, LOG_LEVEL |
| Storage | DATABASE_URL, REDIS_URL, CELERY_BROKER_URL, CELERY_RESULT_BACKEND, POSTGRES_PASSWORD, CREDENTIAL_ENCRYPTION_KEY |
| Identity | SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_JWKS_URL |
| Providers | OPENAI_API_KEY, OPENAI_MODEL, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI |
| Limits | RETENTION_DAYS, MAX_WORKFLOW_DURATION in seconds, MAX_NODE_EXECUTIONS, MAX_HTTP_RESPONSE_BYTES |

APP_NAME, APP_URL and API_URL are deployment metadata. Set the working host variables separately. Native SQLite defaults to backend/pilot.db and a generated backend/development.key. Do not commit either. When switching auth environments use a separate database. Set APP_ENV=production for hosted installations. Startup requires Supabase, Redis and the encryption key in that mode.

### Identity and integrations

- **Supabase** — Create a project using an asymmetric ES256 or RS256 signing key. Set the project URL and publishable key. The API discovers the JWKS endpoint under /auth/v1/.well-known/jwks.json. Enable email confirmation and password recovery. Set the site URL and allow the dashboard and reset-password redirects. Enable Google in Auth Providers and register Supabase's provider callback in Google Cloud. This login client is independent of the Sheets client.
- **OpenAI** — Set a server key with model access and an appropriate project budget. Restart backend and workers. The generator uses OPENAI_MODEL with structured outputs. AI nodes can use encrypted workspace credentials instead. Preview and review the entire proposal, especially destination URLs, before applying. Generation cannot activate a workflow.
- **Telegram** — Use @BotFather and /newbot, save the token under Credentials and click Test. Start the bot in the destination chat and obtain message.chat.id from getUpdates using a trusted local HTTP client. Keep the token out of URLs in logs, screenshots and workflow definitions. Use the Telegram node with that chat ID. Testing sends a real message.
- **Google Sheets** — Enable Sheets API, configure consent and test users, create a web OAuth client, and register GOOGLE_REDIRECT_URI exactly. Set the client ID and secret, restart services, and choose Connect Google Sheets. Paste the spreadsheet ID between /d/ and /edit, enter the tab name and a range such as A1:C10. Read or search before writing. Values are ordered by column. An append uses RAW values. Use a single-row range for an update.
- **HTTP** — Choose a provider credential for Basic, Bearer or X-API-Key authentication. Specify its exact allowed hostname. Only public HTTP(S) destinations and standard ports are supported. Credentials require HTTPS. Enter a final URL because redirects are rejected.

See [integration checks](docs/integrations.md), [API](docs/api.md), [workflow engine](docs/workflow-engine.md) and [security](docs/security.md).

## Tests and operations

```sh
cd backend
uv run python -m pytest tests
uv run ruff check app tests
uv run alembic check
cd ../frontend
npm run lint
npm run typecheck
npm test
npm run build
npm start
```

For Playwright use an isolated local development database, run both servers, then run `npx playwright install chromium` and `npm run e2e` from frontend. With Chrome installed, PowerShell can use `$env:CHROME_CHANNEL="chrome"`. The browser test registers disposable users and accesses JSONPlaceholder. Provider tests use controlled fixtures. The remaining live checks are listed in PROGRESS.md.

For Redis-backed development on Linux or WSL, set REDIS_URL and a shared PostgreSQL DATABASE_URL, run migrations and start the API. In two additional backend terminals run `uv run celery -A app.engine:celery worker --loglevel=WARNING` and `uv run celery -A app.engine:celery beat --loglevel=WARNING`. Run a single Beat instance. A scan coalesces overdue schedule occurrences into one run.

## Troubleshooting

- Check /api/v1/health and /api/v1/ready. Confirm the browser origin exactly matches ALLOWED_ORIGINS. Rebuild the frontend after changing its public API URL.
- A queued execution with Redis configured needs a running worker. Check Beat, Redis connectivity and the published version when schedules appear idle.
- To diagnose a missing variable, inspect the preceding node's output and check that the referenced node is on the selected branch.
- For OAuth errors verify scheme, domain, port, redirect path, consent test users and granted spreadsheet access. Reconnect after revoking access.
- When testing webhook URLs, publish for live traffic or listen for five minutes in the editor. A disabled or expired listener returns 404.
- Review [deployment and recovery](docs/deployment.md) before hosting. Production readiness is pending live verification.

## Repository

| Location | Contents |
|---|---|
| frontend/src | App Router, studio, editor, typed state, components and CSS |
| backend/app | Authentication, API, SQLAlchemy models, graph engine, providers and tasks |
| backend/migrations | Alembic schema and PostgreSQL policies |
| frontend/tests, backend/tests | Browser, UI and service tests |
| infrastructure, docker-compose.yml | Reverse proxy, database initialization and services |
| .github/workflows | CI checks |
| docs, TASKS.md, PROGRESS.md | Architecture, operating notes and verification status |
