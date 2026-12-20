# GATEWAY build state

**Gate:** M0 — remains OPEN; implementation and required evidence are in progress.
**Branch/PR:** `arena/9f209aff-ai`, PR #1 OPEN + DRAFT.
**Freeze:** Continue M0 only. Do not start M1, enable paid providers, merge, or mark M0 complete before live Ollama and owner verification pass.

## Implemented and verified in this continuation
- All owner destructive routes consume a fresh, one-use 90-second step-up bound to the active owner session and exact action.
- Tenant deletion is a soft delete: sets inactive, revokes all tenant keys, releases open reservations, and preserves ledger/audit history. OWNER-tier tenant deletion is prohibited.
- Spend-cap change is action-bound (`spend_cap.change`), validated, and audited. Values must be integer token caps from 1 to 10,000,000; OWNER tenant is protected.
- Master-secret rotation is action-bound (`master_secret.rotate`), re-encrypts the owner TOTP seed under a distinct 32-byte key, updates this process's in-memory key only after transaction commit, and audits without storing/logging keys. Operator must update the external secret store before restart.
- Audit disable/pause is deliberately prohibited even with a matching step-up. Attempt is audited; integrity failures fail closed.
- Individual and all-key revocation remain step-up protected and immediately enforced.
- TOTP enrollment confirmation requires short-lived, single-use token; schema migration supports pending token hash/expiry.

## Verification evidence
- Local `make test`: **42 passed, 1 Playwright E2E skipped** because no local browser binary is installed. Focused `test_master_secret_rotation_rewraps_and_new_key_totp_login_after_restart`: **1 passed** with generated ephemeral keys; it verifies old-key readiness rejection and new-key readiness plus fresh virtual passkey/TOTP login.
- The exact local browser runner was attempted with `GATEWAY_E2E=1`; it failed because Playwright's Chromium executable was absent. Downloading it failed with `ECONNRESET` from `cdn.playwright.dev` (not available under this sandbox's outbound-host restrictions). This local attempt is not browser pass evidence; required CI remains authoritative.
- New `scripts/verify_m0_automatable.py` uses an isolated temporary DB and generated service/test keys. Its synthetic loopback Ollama harness passed all seven checks, but this is verifier logic only—not live Ollama evidence. Running it against this sandbox correctly failed live Ollama/provenance/usage/prompt checks because no Ollama endpoint/model is available; GATEWAY startup, HTTP 429 audited cap denial, and disposable master-key rotation passed.
- `python3 -m compileall -q apps tests scripts`, `git diff --check`, secret scan, and pinned dependency audit: pass.
- The no-skip E2E runner, updated subprocess rotation test, rotation runbook, and evidence docs are pushed through `8a857c3`. Workflow-step patch remains local only because GitHub rejected workflow-file push for missing `workflows` permission; do not count existing CI runs as E2E evidence.
- GitHub Actions CI browser E2E = **PASS** on annotated run https://github.com/Developer3477/AI/actions/runs/50124905898, commit `7cf491648656ffa341ee95df4bcc06ab0198a2da`, required job/check `test`; explicit step `Run explicit Playwright browser E2E (no skips allowed)` succeeded after Chromium + system-dependency installation. Earlier qualifying run `50119575391` also passed before annotation was added.
- Exact test: `tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke`. The success annotation was retrieved from the completed `test` job: `PASS: tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke (1 collected, 1 run, 0 skipped)`. The no-skip runner exits zero only after one test is collected/run, zero skipped, and zero failures/errors.
- Raw log archive retrieval with `gh run view --log` returned EOF, but the exact output is now independently verified via the GitHub check annotation on run `50124905898`; all 11 CI steps, including dependency audit, passed.
- Required status check name: `test`; its passing run on the branch head includes the explicit browser-E2E step.
- New security tests cover soft tenant deletion, owner tenant protection, cap update validation/enforcement/audit, audit-disable prohibition, secret rotation rewrap/old-key rejection across subprocess restart, and action-bound step-up. Individual/revoke-all keys are immediately unusable after revocation.
- Branch protection required check = owner-managed; no GitHub rulesets were modified.
- Live Ollama smoke test = pending owner; no target-hardware provenance/usage/ledger/audit/cap/prompt-redaction evidence. Fake-provider tests do not count.
- Owner passkey/TOTP/recovery verification = pending owner; enrollment, offline recovery storage, login, step-up and recovery remain to be tested locally.

## Owner-reported evidence and remaining M0 blockers
- **Owner reports admin access checked; exact scope and remaining owner-only checks must be listed.** This is owner-reported only; exact routes, factors, actions, and environment covered are unspecified. It does not establish passkey or TOTP enrollment/login, action-bound step-up, recovery, or offline recovery-code storage.
1. Run `.venv/bin/python scripts/verify_m0_automatable.py` on target hardware for live Ollama inference against an actually installed model; verify provider/model/cache provenance, usage, audit/ledger integrity, cap denial, prompt nonlogging, and disposable master-key rotation. The script uses only a temporary DB and ephemeral test credentials; its output is redacted and it exits nonzero on failure. This report is not yet run against target hardware.
2. Owner supplies the exact scope of the reported admin-access check, then locally verifies real passkey and TOTP enrollment/login, action-bound step-up, recovery, and offline/off-host recovery-code storage. Never share secrets/codes in chat.
3. For an installed service, operator must update the external `GATEWAY_MASTER_KEY` secret store with the same rotated key before restart and verify readiness afterward. The automated disposable rotation check does not verify an installed service.
4. Keep PR #1 draft. No merge, M1, or paid providers until all M0 evidence is complete.

## Control decisions
- Audit pause/disable has no successful operation by design; chain integrity is a required safety control. Explicit attempts are refused and recorded.
- Tenant deletion means irreversible deactivation for API access, not erasure of ledger/audit history.
