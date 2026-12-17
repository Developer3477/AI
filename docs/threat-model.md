# Threat model (M0, gate still open)

## Assets and actors
Owner passkeys/public credentials, TOTP seed, master encryption key, one-time bootstrap/recovery codes, short-lived sessions/step-up tokens, tenant API keys, quotas, ledger/audit chain, and local inference. Owner controls the host and secret store; tenants and model output are untrusted. No model tools or admin capabilities exist.

## Boundaries
- HTTP server binds only loopback; WebAuthn/recovery enrollment additionally requires loopback peer, exact localhost `Origin`, and matching `Host`.
- Tenant keys authorize inference and own usage only. Owner admin requires a short-lived session minted only after WebAuthn user verification plus TOTP. Dev bearer exists only outside production and cannot invoke destructive routes.
- External provider egress is absent. The Ollama connector accepts an operator-configured loopback HTTP root only and refuses redirects; no tenant URL can be supplied.
- No CORS headers or third-party admin scripts. JSON/UI responses use no-store and restrictive CSP/security headers. Prompt bodies and auth codes are excluded from logs and database records.

## Controls and evidence
| Abuse | Control | Evidence |
|---|---|---|
| Forged or wrong-origin WebAuthn | py_webauthn verifies one-use challenge, localhost RP/origin, UV, public key and signature | `test_webauthn_wrong_origin_fails`; virtual authenticator registration/login tests |
| TOTP guessing/replay | HMAC RFC 6238; bounded attempts during login; monotonic last accepted counter | RFC vector, `test_totp_replay_guards`, flow tests |
| Reused recovery code | 256-bit random code; only SHA-256 stored; atomic consume and forced re-enrollment | `test_recovery_code_is_single_use_and_forces_reenrollment` |
| TOTP seed disclosure | AES-GCM with operator-held 32-byte master key and fixed AAD | encrypted-at-rest test |
| Stale/replayed/wrong-action/session step-up | 90-second token bound to session and action, conditional one-time consume, audit denial | `test_passkey_totp_stepup_and_replay_guards` |
| Dev bearer in production | Production refuses configured `ADMIN_DEV_BEARER`; production requires enrolled owner + decryptable TOTP seed | `test_production_mode_refuses_dev_bearer_server` |
| Key theft/reuse after revoke | Public key ID, high-entropy secret digest at rest, immediate revoked flag; destructive operations require step-up | `test_key_revoke_requires_stepup_and_blocks_key_immediately` |
| Quota race | SQLite immediate transaction reservations before provider | `test_parallel_http_requests_cannot_exceed_daily_cap` |
| Request prompt leakage | No body logging/persistence | `test_prompt_not_persisted` |
| Audit/ledger tampering | Hash-chain verification; invalid chain blocks append/readiness | audit/ledger tamper tests |
| Provider URL SSRF/redirect | Only exact loopback root endpoint accepted; all redirects refused | provider endpoint and redirect tests |

## Known limitations
- WebAuthn tests use a cryptographic protocol-level virtual authenticator (COSE/CBOR registration and actual ECDSA assertions), not Playwright/browser E2E. Add a real browser virtual-authenticator job before M0 passes.
- Tenant delete, master-secret rotation, audit disable, and spend-cap change routes are not implemented. If added, each must require fresh action-bound passkey step-up.
- API keys are hashed and now revocable, but not peppered. Master-key rotation is not available. The ledger/audit chains are not externally anchored: an attacker with DB write access can rewrite history and recompute hashes.
- Threading server has a larger accept backlog but no measured per-tenant concurrency/queue governance. Rate limiting, backup/restore, audit export/signing, and denial-of-service testing remain open.
- Target-host live Ollama inference has not been verified in this environment. Fake-provider tests are not accepted as local model evidence.

## Gate posture
M0 remains development-only until browser-level passkey/TOTP/recovery/step-up tests, live Ollama on target hardware, clean-checkout CI and owner offline recovery enrollment are verified. Never run production with the dev bearer; no paid providers or M1 features are enabled.
