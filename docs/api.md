# API notes

FastAPI serves the generated OpenAPI schema at /openapi.json and Swagger UI at /docs. All HTTP resources are under /api/v1. Use Authorization Bearer with a Supabase access token or the token from POST /local/login in development. Call GET /workspaces and send the chosen ID in X-Workspace. Errors include detail. Request IDs appear in response headers.

- POST /workflows accepts schemaVersion, name, description, nodes, edges and viewport. PATCH /workflows/{id}?base={current_version_id} guards against overwriting a newer revision. POST /activate on that resource publishes. Executing uses the draft.
- GET /workflows supports q, limit and offset. GET /executions supports workflow_id, status, limit and offset. Both use recent-first ordering. Execution details include ordered step data. Use /events?after=0 for replay.
- Add credentials through POST /credentials using name, provider and secret. HTTP credentials require hostname. Credential listing returns metadata only. The Google authorization endpoint returns a redirect URL.
- Production webhooks use the published URL in workflow details. POST /workflows/{id}/listen enables a separate five-minute test URL. Supply X-Webhook-Secret when configured. Send an Idempotency-Key for retryable deliveries. The accepted response contains the execution ID.
- POST /ai/generate-workflow and /ai/modify-workflow accept prompt and optional graph. Responses contain a graph for review. Use /nodes for supported configuration defaults.
- Connect to /ws/executions/{id} with WSS in hosted environments. The first JSON frame must contain token and optionally after. Messages include seq, type and data. A reconnect can resume from the last sequence. Polling GET /executions/{id} remains authoritative.
