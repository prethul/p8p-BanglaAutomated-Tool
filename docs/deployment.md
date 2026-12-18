# Deployment and recovery

1. Provision an isolated Linux host with Docker Compose, TLS and a database backup destination. Restrict inbound access to the reverse proxy. Apply the egress rules in security.md before enabling outbound actions.
2. Set APP_ENV=production and all public host variables in .env. Use the same HTTPS origin for frontend and API with the sample proxy, e.g. https://automate.example.com. Set WEBHOOK_BASE_URL to that origin plus /api/v1/webhooks and GOOGLE_REDIRECT_URI to the registered callback. Provision a Supabase project, production encryption key and random database password. Set an exact ALLOWED_ORIGINS value.
3. Review infrastructure/postgres-init.sql. Compose initializes a runtime role on a fresh volume. For managed databases use a separate migration principal, grant DML to a non-superuser role, and ensure the connection can assume flowpilot_runtime if DB_RUNTIME_ROLE is set. Database and Redis stay private.
4. Run `docker compose config --quiet`, then `docker compose up -d --build --wait`. Inspect logs and readiness. Install infrastructure/nginx.conf in the host nginx configuration, replacing domain and certificate paths. Test with `nginx -t` and reload. Redirect HTTP to HTTPS. Configure trusted proxy addresses explicitly for client IP forwarding.
5. Run the integration checks before admitting external users. Monitor queues, failed runs, API latency, database growth and provider usage. Keep one Beat instance. The provided GitHub Actions file verifies builds and Compose startup when invoked on GitHub. It does not deploy automatically.

## Backup and restore

From a POSIX shell, create a PostgreSQL custom-format backup without a terminal. In Windows PowerShell use docker cp for binary archives.

```sh
docker compose exec postgres pg_dump -U pilot -Fc -f /tmp/pilot.dump pilot
docker compose cp postgres:/tmp/pilot.dump ./pilot.dump
```

Store the archive encrypted. Retain the matching credential key separately. Validate restoration in a new database with no active workers.

```sh
docker compose exec postgres createdb -U pilot restored
docker compose cp ./pilot.dump postgres:/tmp/restore.dump
docker compose exec postgres pg_restore -U pilot -d restored --exit-on-error /tmp/restore.dump
```

Validate membership, grants, version counts and credential decryption before cutover. Disable active triggers and reconcile queued or uncertain deliveries before reconnecting workers. Never connect a restore exercise to production destinations.
