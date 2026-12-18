# Deployment security review

Secrets are encrypted with Fernet and stored with key version 1. Never paste credentials into a prompt, URL, JSON or literal field. Redaction checks common secret names and known values. It cannot detect arbitrary secrets embedded in prose or transformed by external services. Logs should exclude request bodies, query parameters, webhook URLs and provider endpoints. Keep tracing disabled for sensitive workflows.

Users with editor permissions are trusted to use connected accounts. Restrict membership accordingly. An HTTP credential is bound to a fixed HTTPS hostname. Resolution checks all addresses before connecting directly to a validated IP with the original Host and TLS server name. Redirects and compressed responses are refused. Enforce outbound network policy independently at the host or cloud firewall. Deny private, special-use, metadata and internal service destinations from internet-bound traffic on IPv4 and IPv6. Permit explicit database, DNS and broker dependencies separately. This repository cannot configure a cloud perimeter.

Use an isolated database account per environment, TLS termination, a private broker and Supabase asymmetric JWT verification. Protect service secrets with a secret manager. Keep the prior encryption key until a planned offline re-encryption of all rows and a restore test have succeeded. No automatic key rotation is provided.

Before public use, test isolation with two real identities under the deployed database role. Exercise revoked memberships, OAuth replay rejection, webhook abuse limits, credential rotation, upstream failures, cancellation and worker termination. Apply cost and rate limits per customer at the gateway. The built-in request limiter is IP-based.
