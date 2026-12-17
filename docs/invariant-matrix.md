# Invariant-to-test matrix (M0 remains open)

## Executable evidence

| Invariant | Test / evidence | Status |
|---|---|---|
| WebAuthn registration/login verifies signatures, challenge, RP and origin | `tests/security/test_webauthn_virtual_authenticator.py`; protocol-level CBOR/COSE virtual authenticator | Pass; browser E2E still required |
| Owner login requires passkey first, then TOTP before session | `test_passkey_totp_stepup_and_replay_guards` | Pass |
| TOTP RFC 6238 vectors | `test_rfc6238_sha1_vectors` | Pass |
| TOTP code cannot replay | `test_totp_replay_rejected`; full login flow | Pass |
| TOTP seed encrypted at rest and authenticated | `test_totp_secret_authenticated_encryption`; enrollment DB assertion | Pass |
| Recovery is one-use, hashed, then forces re-enrollment | `test_recovery_code_is_single_use_and_forces_reenrollment` | Pass |
| Step-up token is one-time, 90s, action/session-bound; replay, expiry, wrong-action/session fail | `test_passkey_totp_stepup_and_replay_guards` | Pass |
| Destructive API key revoke requires real owner session and step-up; revoked key denied immediately | `test_key_revoke_requires_stepup_and_blocks_key_immediately` | Pass |
| Dev bearer alone cannot perform destructive actions | Same key-revocation test | Pass |
| Production refuses dev bearer; requires enrolled owner + master key | `test_production_mode_refuses_dev_bearer_server`; production-ready storage check | Pass (startup guard only) |
| Owner setup requires one-time CLI bootstrap and loopback origin | owner bootstrap storage/CLI; `_auth_origin_ok`; origin test | Pass; browser ceremony E2E remains open |
| Inference is loopback-only; no wildcard CORS | `test_default_bind_is_loopback`, `test_server_refuses_non_loopback_bind`, `test_no_wildcard_cors_headers` | Pass |
| Tenant credentials scoped and hashed | `test_auth_and_tenant_scope`, `test_api_key_is_not_persisted` | Pass |
| Parallel daily quota requests cannot exceed cap | `test_parallel_http_requests_cannot_exceed_daily_cap` (24 concurrent fake-provider HTTP calls) | Pass; fake provider only |
| Ledger/audit chain tampering detected and appends blocked | `test_ledger_chain_detects_tampering`, `test_audit_chain_detects_tampering` | Pass |
| Prompt body is not logged or persisted | `test_prompt_not_persisted` | Pass |
| Provider endpoint/redirect SSRF controls | `test_remote_provider_endpoint_is_rejected`, `test_provider_redirect_is_not_followed` | Pass |

## Still required for M0 completion

| Requirement | Evidence needed | Status |
|---|---|---|
| Real browser virtual-authenticator E2E (Playwright) for enrollment, login, TOTP and step-up | `tests/security/test_owner_auth_playwright.py`; CI installs Chromium and enables `GATEWAY_E2E=1` | Configured; local run skipped because Chromium unavailable; CI check pending |
| Live Ollama inference with response provenance, usage, audit, daily-cap denial and ledger validation | Smoke on target host/model; inspect logs for prompt redaction | Blocked: Ollama unavailable in build host |
| Real owner enrollment and offline recovery-code storage confirmation | Owner performs locally after browser flow passes; never send codes in chat | Pending owner action |
| Clean-checkout CI and dependency/secret scans | Required CI check must report green on PR | Workflow added; awaiting GitHub run |
| Tenant-delete/master-secret-rotate/audit-disable/spend-cap-change destructive routes | Do not add without same step-up; absent today | Not implemented |
| External audit anchoring, bounded concurrency, backup/restore | Later hardening, not claimed by hash-chain tests | Not implemented |
