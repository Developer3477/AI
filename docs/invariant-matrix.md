# Invariant-to-test matrix (M0 remains open)

## Executable evidence

| Invariant | Test / evidence | Status |
|---|---|---|
| WebAuthn registration/login verifies signatures, challenge, RP and origin | `tests/security/test_webauthn_virtual_authenticator.py`; protocol-level CBOR/COSE virtual authenticator | Pass |
| Browser real-UI passkey/TOTP/step-up uses virtual authenticator | Dedicated CI step must run `.venv/bin/python scripts/run_browser_e2e.py tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke`; runner enforces exactly one collected, one run, zero skipped | **NOT RUN** until explicit step passes; earlier unittest-discovery CI is not evidence |
| Owner login requires passkey first, then TOTP before session | `test_passkey_totp_stepup_and_replay_guards` | Pass |
| TOTP RFC 6238 vectors, no replay | `test_rfc6238_sha1_vectors`, `test_totp_replay_rejected` | Pass |
| TOTP seed encrypted at rest, authenticated, and rewrapped on master rotation | `test_master_secret_rotation_rewraps_and_new_key_totp_login_after_restart` on a disposable SQLite instance | Pass in local suite; verifies old key fails, new key starts fresh authenticator and passkey+TOTP login succeeds |
| Recovery is one-use, hashed, then forces re-enrollment | `test_recovery_code_is_single_use_and_forces_reenrollment` | Pass |
| Step-up token is one-time, 90s, action/session-bound; replay, expiry, wrong-action/session fail | `test_passkey_totp_stepup_and_replay_guards`; HTTP action-matching tests | Pass |
| Individual/all API-key revoke requires step-up and revoked keys fail immediately | `test_key_revoke_requires_stepup_and_blocks_key_immediately`, `test_revoke_all_requires_fresh_stepup_and_disables_every_key` | Pass |
| Tenant delete requires matching step-up; OWNER protected; key access disabled and history preserved | `test_tenant_delete_requires_action_stepup_and_preserves_history` | Pass |
| Spend cap change requires matching step-up, validates bounds and audits | `test_spend_cap_change_requires_action_stepup_and_audits` | Pass |
| Master-secret rotation route requires matching action step-up; rewrap is transactional | `test_master_rotation_route_requires_matching_stepup`; rotation unit test | Pass; external secret-store update still operator task |
| Audit pause/disable cannot be performed, attempt is audited | `test_audit_disable_is_forbidden_even_with_matching_stepup` | Pass; prohibited by policy |
| Dev bearer alone cannot perform destructive actions | destructive route HTTP tests | Pass |
| Production refuses dev bearer; requires enrolled owner + master key | startup and production-ready tests | Pass |
| Owner setup requires one-time CLI bootstrap and loopback origin | bootstrap/CLI, exact Origin/Host/peer test | Pass |
| Inference is loopback-only; no wildcard CORS | startup and gateway tests | Pass |
| Tenant credentials scoped and hashed | `test_auth_and_tenant_scope`, `test_api_key_is_not_persisted` | Pass |
| Parallel daily quota requests cannot exceed cap | `test_parallel_http_requests_cannot_exceed_daily_cap` (24 concurrent fake-provider HTTP calls) | Pass; fake provider only |
| Ledger/audit chain tampering detected and appends blocked | ledger/audit tamper tests | Pass |
| Prompt body / submitted master key are not logged or persisted | `test_prompt_not_persisted`, `test_master_rotation_route_requires_matching_stepup` (asserts key absent from logs/audit details), `test_api_key_is_not_persisted`, secret scan | Pass |
| Provider endpoint/redirect SSRF controls | provider endpoint/redirect tests | Pass |

## Still required for M0 completion

| Requirement | Evidence needed | Status |
|---|---|---|
| Live Ollama inference, response provenance, usage, audit, daily-cap denial, ledger validation, prompt redaction | Smoke against real local model on target host | Pending owner; not available in build sandbox |
| Real owner passkey + TOTP enrollment and offline recovery storage | Owner performs locally; tests login, recovery, and destructive step-up; never send secrets in chat | Pending owner |
| Explicit Playwright E2E within required GitHub Actions `test` check | Named dedicated step runs exact path and fails if skipped or uncollected | NOT RUN; new workflow step awaiting CI execution |
| Master key after rotation | Update external secret manager before service restart; perform controlled restart/readiness check | Disposable instance test passes; installed-service procedure pending owner |
| Required `test` branch protection check | Repository ruleset configuration | Owner-managed; do not change GitHub rulesets |
| External audit anchoring, bounded concurrency, backup/restore | Later hardening; hash-chain tests do not claim these controls | Not implemented |
