# Threat model (M0)

## Assets
Tenant API credentials, owner bootstrap credential, tenant identity and quota, provider/model configuration, usage ledger, audit chain, and availability of local inference.

## Actors and trust boundaries
- Owner: controls host, environment secrets, and database.
- Tenant: untrusted caller with inference-only API key.
- Model/provider: untrusted output; M0 permits only a local Ollama endpoint.
- Gateway process: trusted enforcement boundary; SQLite file and host are trusted storage.

Admin requests are accepted only from loopback and require the owner bootstrap credential. Tenant credentials cannot access admin routes. Request bodies are not logged or retained. The model is not given tools or admin capabilities.

## Abuse cases and controls
| Abuse | M0 control | Executable evidence |
|---|---|---|
| Missing/invalid tenant key | Fail-closed API-key authentication | `test_auth_and_tenant_scope` |
| Tenant accesses admin control plane | Separate owner credential and loopback-only admin route | `test_admin_requires_owner_secret` |
| Concurrent requests overspend daily allowance | SQLite immediate transaction reserves estimated tokens before inference | `test_quota_reservation_is_atomic` |
| Provider unavailable | Fail closed; reservation released; no fabricated completion | `test_provider_failure_releases_reservation` |
| Usage record tampering | SHA-256 hash chain with verification | `test_ledger_chain_detects_tampering` |
| Audit record tampering | SHA-256 hash chain and verification | `test_audit_chain_detects_tampering` |
| Prompt or credential leaks through logs | No raw body/key logging; keys stored as SHA-256 digests | `test_api_key_is_not_persisted` |
| Remote admin exposure | Admin endpoints require loopback peer address | `test_admin_rejects_remote_peer` |

## Known gaps (must not be mistaken for controls)
- Passkey/WebAuthn and TOTP enrollment/verification, recovery-code flow, session revocation, owner identity binding, and production admin capability tokens are not implemented. The environment bearer is bootstrap/dev-only.
- No per-tenant encryption-at-rest keying; host filesystem access compromises SQLite.
- Ollama URL is configured by the operator; no arbitrary tenant URL exists. Explicit strict endpoint validation is required before any configurable remote connector is introduced.
- No streaming, provider billing reconciliation, distributed locking, semantic cache, or production rate limiting yet.
- Hash chains detect modification but do not provide non-repudiation if an attacker can rewrite the database and recompute the chain. Export/sign externally in a later gate.

## Security posture
Local development only until owner WebAuthn + TOTP and production secret management are delivered. Admin plane binds loopback by default. Paid providers are not configured or reachable in this gate.
