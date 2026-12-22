# Invariant-to-test matrix (M0 remains open)

## Executable evidence

| Invariant | Test / evidence | Status |
|---|---|---|
| WebAuthn registration/login verifies signatures, challenge, RP and origin | `tests/security/test_webauthn_virtual_authenticator.py`; protocol-level CBOR/COSE virtual authenticator | Pass |
| Browser real-UI passkey/TOTP/step-up uses virtual authenticator | Latest required PR run `51155280250`, job `test`, explicit step `Run explicit Playwright browser E2E (no skips allowed)`; exact path `tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke` | **PASS** on `a0a85a6`; full `test` job succeeded. Exact annotation: `PASS: tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke (1 collected, 1 run, 0 skipped)`. Historical runs `51151219188` and `50624679612` also passed. |
| Windows unittest and browser portability | PR run `51155280250`, job `windows-portability`; exact unittest command and cross-platform entrypoint ran in one combined step | **FAIL, dominant cause indicated; fix pending CI**: 52 tests, 1 failure and 30 errors. In-step traceback excerpts repeatedly show `PermissionError: [WinError 32]` during Windows temp-directory deletion, consistent with standard SQLite connection context managers leaving handles open. Only five traceback excerpts were annotated, so the remaining failures are not independently classified. `_ClosingConnection` now closes on context exit; regression and gateway tests pass locally. No Windows E2E pass claimed until a clean CI run. |
| Owner login requires passkey first, then TOTP before session | `test_passkey_totp_stepup_and_replay_guards` | Pass |
| TOTP RFC 6238 vectors, no replay | `test_rfc6238_sha1_vectors`, `test_totp_replay_rejected` | Pass |
| TOTP seed encrypted at rest, authenticated, and rewrapped on master rotation | `test_master_secret_rotation_rewraps_and_new_key_totp_login_after_restart` on disposable SQLite DB | Pass locally; subprocess proves old key fails/new key readiness, fresh authenticator completes passkey + TOTP login |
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

## Owner-reported evidence (not independently verified)

| Report | Scope boundary | Status |
|---|---|---|
| “Owner reports admin access checked; exact scope and remaining owner-only checks must be listed.” | Exact routes, factors, environment, and actions checked have not been specified. This report does not prove passkey/TOTP enrollment or login, action-bound step-up, recovery, or offline/off-host recovery-code storage. | Owner-reported only; clarify scope and complete the listed owner-only checks. |

## Still required for M0 completion

| Requirement | Evidence needed | Status |
|---|---|---|
| Live Ollama inference, response provenance, usage, audit, daily-cap denial, ledger validation, prompt redaction | `.venv/bin/python scripts/verify_m0_automatable.py` on target host using its real local model and a disposable DB | Pending target-host run. Synthetic local harness passed all verifier branches, but is not live inference evidence; sandbox has no Ollama service. |
| Verifier isolation and output hygiene | `tests.test_m0_verifier.M0VerifierHarnessTests.test_verifier_uses_disposable_state_and_redacts_output` | Pass against synthetic-only Ollama stub: confirms operator DB remains unchanged and test auth values do not print; does not substitute for target-host inference. |
| Real owner passkey + TOTP enrollment and offline recovery storage | Owner performs locally; tests login, recovery, and destructive step-up; never send secrets in chat | Pending owner |
| Explicit Playwright E2E within required GitHub Actions `test` check | Dedicated step runs exact path and fails if skipped or uncollected | Pass: latest required PR run `51155280250` on `a0a85a6`; exact check annotation proves one collected/run, zero skipped. Windows job is separate and failed; no Windows E2E pass claimed. |
| Master key after rotation | Update external secret manager before service restart; perform controlled restart/readiness check | Disposable instance test passes; installed-service procedure pending owner |
| Required `test` branch protection check | Repository ruleset configuration | Owner-managed; do not change GitHub rulesets |
| External audit anchoring, bounded concurrency, backup/restore | Later hardening; hash-chain tests do not claim these controls | Not implemented |
