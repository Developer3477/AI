# Ordered backlog — M0 frozen

**PR #1 remains OPEN + DRAFT. Continue M0 only. Do not start M1, enable paid providers, merge, or call M0 complete before all evidence below is complete.**

## M0 implementation and verification
- [x] Add a cross-platform no-skip test entrypoint and Windows PowerShell README/runbook instructions; latest Linux CI on `a0a85a6` passes.
- [x] Diagnose and fix Windows SQLite handle leak. Run `51155280250` annotations showed 1 failure/30 errors and repeated `PermissionError [WinError 32]` during temporary cleanup. `_ClosingConnection` closes handles on context exit; follow-up PR run `51156872952` passed on Windows: both exact unittest discovery and no-skip entrypoint ran 53 tests and reported `OK`. The entrypoint verifies the exact browser E2E was discovered and fails on any skip; its successful result confirms the E2E ran as part of those 53 tests. Complete artifact `17587573392` was uploaded but download returned EOF; check annotations independently confirm both command summaries.
- [x] Required Linux PR `test` check passed on run `51156872952`: exact E2E annotation confirms `1 collected, 1 run, 0 skipped`; full no-skip entrypoint, compile, whitespace, secret scan, and audit passed.
- [x] Local-only WebAuthn/passkey registration/login, TOTP encrypted at rest, one-use recovery, replay prevention, production startup guards.
- [x] Fresh 90-second action-bound one-time passkey step-up.
- [x] Step-up-protected individual and revoke-all tenant API keys; immediate key enforcement.
- [x] Step-up-protected tenant soft-delete; OWNER protected, tenant keys revoked, open reservations released, ledger/audit history preserved.
- [x] Step-up-protected spend-cap change with strict bounds and audit.
- [x] Step-up-protected master-secret rotation rewraps TOTP seed and rejects old wrapping key; operator must update external secret store before restart.
- [x] Audit disable/pause deliberately prohibited, including matching step-up; attempts audited.
- [x] Security tests for each implemented operation, its action binding, owner-tenant protection, history preservation, invalid cap, and cryptographic key rotation.
- [x] **Explicit browser E2E passed with exact proof** in required CI `test` on run [50624675342](https://github.com/Developer3477/AI/actions/runs/50624675342), PR check run [50624679612](https://github.com/Developer3477/AI/actions/runs/50624679612), head `7b74726a5249bab5c88de80b9c3b82c2edf2a543`; Chromium/system dependencies and `Run explicit Playwright browser E2E (no skips allowed)` succeeded. Retrieved GitHub check annotation: `PASS: tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke (1 collected, 1 run, 0 skipped)`. Raw log archive endpoint returned EOF, but exact proof is available as the check annotation.
- [ ] Owner-reported evidence: “Owner reports admin access checked; exact scope and remaining owner-only checks must be listed.” Scope is currently unspecified. Do not count it as passkey/TOTP enrollment or login, action-bound step-up, recovery, or offline recovery-code storage.
- [ ] Owner supplies exact scope for the reported admin-access check and personally tests real local passkey/TOTP enrollment and login, action step-up, recovery, and offline/off-host recovery-code storage. Never send secrets or codes in chat.
- [ ] Owner runs `.venv/bin/python scripts/verify_m0_automatable.py` on target hardware with the real installed Ollama model. It verifies live response/provenance, usage, audit/ledger, cap denial, prompt nonlogging, and disposable-key rotation. Synthetic harnesses/fakes do not satisfy target-host evidence.
- [ ] Before restarting after master-key rotation, operator updates `GATEWAY_MASTER_KEY` in the external service secret store with the same new key; app does not persist secrets into service-manager configuration.

## M1 — blocked
No cache, multi-provider routing, paid-provider adapters, or other M1 work until M0 is verified and merged.
