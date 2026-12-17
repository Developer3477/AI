# Ordered backlog — M0 frozen

**PR #1 remains OPEN + DRAFT. Continue M0 only. Do not start M1, enable paid providers, merge, or call M0 complete before all evidence below is complete.**

## M0 implementation and verification
- [x] Local-only WebAuthn/passkey registration/login, TOTP encrypted at rest, one-use recovery, replay prevention, production startup guards.
- [x] Fresh 90-second action-bound one-time passkey step-up.
- [x] Step-up-protected individual and revoke-all tenant API keys; immediate key enforcement.
- [x] Step-up-protected tenant soft-delete; OWNER protected, tenant keys revoked, open reservations released, ledger/audit history preserved.
- [x] Step-up-protected spend-cap change with strict bounds and audit.
- [x] Step-up-protected master-secret rotation rewraps TOTP seed and rejects old wrapping key; operator must update external secret store before restart.
- [x] Audit disable/pause deliberately prohibited, including matching step-up; attempts audited.
- [x] Security tests for each implemented operation, its action binding, owner-tenant protection, history preservation, invalid cap, and cryptographic key rotation.
- [x] **Explicit browser E2E step passed** in required CI `test` on run [50119575391](https://github.com/Developer3477/AI/actions/runs/50119575391), head `f2ce1dce7068c2d061b7d99a4cc014a91f33983e`; Chromium/system dependencies and `Run explicit Playwright browser E2E (no skips allowed)` both succeeded. The exact raw log archive was not retrievable (GitHub log API EOF). The runner's success format is `PASS: tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke (1 collected, 1 run, 0 skipped)`; do not describe this as an independently observed log line.
- [ ] Verify the runner's GitHub notice annotation in a new required `test` run after the runner change is pushed; then capture that exact annotation from check details if available.
- [ ] Owner personally tests a real local passkey/TOTP enrollment and login, step-up, recovery; recovery code stored offline/off-host. Never send secrets or codes in chat.
- [ ] Live Ollama smoke on target hardware and real installed model. Verify local response/provenance, usage, audit and ledger, cap denial, and prompt nonlogging. Fakes do not satisfy this.
- [ ] Before restarting after master-key rotation, operator updates `GATEWAY_MASTER_KEY` in the external service secret store with the same new key; app does not persist secrets into service-manager configuration.

## M1 — blocked
No cache, multi-provider routing, paid-provider adapters, or other M1 work until M0 is verified and merged.
