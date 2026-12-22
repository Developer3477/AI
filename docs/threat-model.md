# Threat model (M0, gate still open)

## Assets and actors
Owner passkeys/public credentials, TOTP seed, master encryption key, one-time bootstrap/recovery codes, short-lived sessions/step-up tokens, tenant API keys, quotas, ledger/audit chain, and local inference. Owner controls the host and external secret store; tenants and model output are untrusted. No model tools or admin capabilities exist.

## Boundaries
- HTTP server binds only loopback; WebAuthn/recovery enrollment additionally requires loopback peer, exact localhost `Origin`, and matching `Host`.
- Tenant keys authorize inference and own usage only. Owner admin requires a short-lived session minted only after WebAuthn user verification plus TOTP. Dev bearer exists only outside production and cannot invoke destructive routes.
- External provider egress is absent. The Ollama connector accepts an operator-configured loopback HTTP root only and refuses redirects; no tenant URL can be supplied.
- No CORS headers or third-party admin scripts. JSON/UI responses use no-store and restrictive CSP/security headers. Prompt bodies and auth codes are excluded from logs and database records.

## Controls and evidence
| Abuse | Control | Evidence |
|---|---|---|
| Forged or wrong-origin WebAuthn | py_webauthn verifies one-use challenge, localhost RP/origin, UV, public key and signature | protocol virtual authenticator and browser E2E (CI run 50086810227 on prior head) |
| TOTP guessing/replay | HMAC RFC 6238; bounded attempts during login; monotonic last accepted counter | RFC vector and replay tests |
| Reused recovery code | 256-bit random code; only SHA-256 stored; atomic consume and forced re-enrollment | recovery flow test |
| TOTP seed disclosure | AES-GCM with operator-held 32-byte master key and fixed AAD | encrypted-at-rest and rewrap tests |
| Stale/replayed/wrong-action/session step-up | 90-second token bound to session and exact action, conditional one-time consume, audit denial | step-up flow tests and HTTP destructive-action tests |
| Tenant deletion | Soft-deactivate tenant, revoke keys, release reservations, preserve ledger/audit; owner-tier deletion forbidden | tenant-delete action-step-up test |
| Spend-cap tampering | Strict integer bounds, transaction update and audit; exact step-up action required | spend-cap change test |
| Master-key rotation | Decrypt/re-encrypt TOTP seed atomically under distinct 32-byte key; switch process key only after commit; never log or persist supplied key | rewrap/old-key-rejection test and protected route test |
| Master-key configuration drift | Rotation endpoint cannot mutate external service-manager secret store; owner must persist same new key before restart | documented operational step; deployment restart check still pending |
| Audit disable/pause | No successful operation exists; exact-action step-up still required to reach refusal; refusal is recorded, integrity failure fails closed | audit disable prohibition test |
| Dev bearer in production | Production refuses configured `ADMIN_DEV_BEARER`; production requires enrolled owner + decryptable TOTP seed | startup and production-ready tests |
| Key theft/reuse after revoke | Public key ID, high-entropy secret digest at rest, immediate revoked flag; all destructive revokes require matching step-up | individual/all-key revoke tests |
| Quota race | SQLite immediate transaction reservations before provider | parallel quota test (fake provider only) |
| Request prompt leakage | No body logging/persistence | prompt redaction test |
| Audit/ledger tampering | Hash-chain verification; invalid chain blocks append/readiness; chain cannot be disabled | chain tamper tests and audit-disable policy test |
| Provider URL SSRF/redirect | Only exact loopback root endpoint accepted; all redirects refused | provider endpoint and redirect tests |

## Known limitations
- **Owner-reported only:** “Owner reports admin access checked; exact scope and remaining owner-only checks must be listed.” The scope is unspecified. It does not establish passkey/TOTP enrollment or login, action-bound step-up, recovery, or offline/off-host recovery-code storage.
- **Required Linux CI browser E2E = PASS** on latest PR run `51155280250`, job `test`, explicit step `Run explicit Playwright browser E2E (no skips allowed)`. The check annotation states `PASS: tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke (1 collected, 1 run, 0 skipped)`. Full no-skip Linux suite passed.
- **Windows portability CI = FAIL on run `51155280250`; cause identified, fix pending CI.** Setup/dependencies/Chromium passed, then the Windows test step reported one failure and 30 errors. Surfaced tracebacks repeatedly show `PermissionError: [WinError 32]` during `TemporaryDirectory` cleanup, consistent with native SQLite connection context managers leaving file handles open; only five traceback excerpts were annotated, so remaining failures are not independently classified. `Storage.connect()` now uses a closing connection context, with local regression and gateway tests passing. Do not claim Windows E2E passed until CI verifies the fix.
- **Live Ollama smoke test = pending target-host run.** Owner can run `.venv/bin/python scripts/verify_m0_automatable.py`; it uses disposable storage and generated test keys and checks real target-host provenance, usage, chains, cap, and redaction. A synthetic local harness validated the script only; fake-provider tests are not live evidence.
- **Owner passkey/TOTP/recovery verification = pending owner.** Owner must locally test enrollment, login, step-up and recovery, with the recovery code stored offline/off-host.
- **Branch protection required check = owner-managed.** Do not modify repository rulesets.
- Master-secret rewrap updates this process only. Operator must update the external `GATEWAY_MASTER_KEY` store before restart and verify production readiness after restart. There is no automated service-manager secret rotation.
- Tenant deletion is soft deactivation, not erasure of historical ledger/audit records. Owner tier cannot be deactivated.
- API keys are hashed but not peppered. The ledger/audit chains are not externally anchored: an attacker with DB write access can rewrite history and recompute hashes.
- Threading server has a larger accept backlog but no measured per-tenant concurrency/queue governance. Rate limiting, backup/restore, audit export/signing, and denial-of-service testing remain open.

## Gate posture
M0 remains development-only until live Ollama is verified on target hardware, the owner completes offline recovery/passkey checks, and installed-service master-key rotation is confirmed. The explicit no-skip browser E2E passed in required CI on the M0 verifier commit (run `50624675342`); this does not complete the remaining M0 gates. Never run production with the dev bearer; no paid providers or M1 features are enabled.
