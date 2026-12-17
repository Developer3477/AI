# Threat model (M0)

## Assets
Tenant API credentials, owner bootstrap credential, tenant identity and quota, provider/model configuration, usage ledger, audit chain, and availability of local inference.

## Actors and trust boundaries
- Owner: controls host, environment secrets, and database.
- Tenant: untrusted caller with inference-only API key.
- Model/provider: untrusted output; M0 permits only a local Ollama endpoint.
- Gateway process: trusted enforcement boundary; SQLite file and host are trusted storage.

Admin requests are accepted only from loopback and require the explicitly development-only `ADMIN_DEV_BEARER`. Both server entry points reject `GATEWAY_MODE=production`; production owner auth is absent. Tenant credentials cannot access admin routes. Request bodies are not logged or retained. The model is not given tools or admin capabilities. No CORS headers are enabled.

## Abuse cases and controls
| Abuse | M0 control | Executable evidence |
|---|---|---|
| Missing/invalid tenant key | Fail-closed API-key authentication | `test_auth_and_tenant_scope` |
| Tenant accesses admin control plane | Separate owner credential and loopback-only admin route | `test_admin_requires_owner_secret` |
| Concurrent requests overspend daily allowance | SQLite immediate transaction reserves estimated tokens before inference | `test_quota_reservation_is_atomic`; `test_parallel_http_requests_cannot_exceed_daily_cap` |
| Provider unavailable | Fail closed; reservation released; no fabricated completion | `test_provider_failure_releases_reservation` |
| Usage record tampering | SHA-256 hash chain with verification | `test_ledger_chain_detects_tampering` |
| Audit record tampering | SHA-256 hash chain and verification | `test_audit_chain_detects_tampering` |
| Prompt leaks through logs or SQLite | Request body is omitted from HTTP logs and storage | `test_prompt_not_persisted` |
| API credential stored in plaintext | SHA-256 key digest only | `test_api_key_is_not_persisted` |
| Dev bearer enabled in production | Startup refuses production mode | `test_production_mode_refuses_dev_bearer_server` |
| Wildcard browser access | No CORS middleware or allow-origin header | `test_no_wildcard_cors_headers` |
| Remote admin exposure | Admin endpoints require loopback peer address | `test_admin_rejects_remote_peer` |

## Known gaps (must not be mistaken for controls)
- Passkey/WebAuthn and TOTP enrollment/verification, recovery-code flow, session revocation, owner identity binding, action-bound step-up, and production admin capabilities are not implemented. The environment bearer is development-only.
- Tenant API keys are SHA-256 hashed and scoped, but no revocation endpoint exists yet. Key revocation must be step-up protected; do not use this slice for production tenants.
- No per-tenant encryption-at-rest keying; host filesystem access compromises SQLite.
- Ollama URL is configured by the operator; no arbitrary tenant URL exists. Explicit strict endpoint validation is required before any configurable remote connector is introduced.
- No streaming, provider billing reconciliation, distributed locking, semantic cache, or production rate limiting yet.
- Hash chains detect modification but do not provide non-repudiation if an attacker can rewrite the database and recompute the chain. Export/sign externally in a later gate.

## Security posture
Local development only until owner WebAuthn + TOTP and production secret management are delivered. Admin plane binds loopback by default. Paid providers are not configured or reachable in this gate.
