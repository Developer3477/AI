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
- Local `make test`: **42 passed, 1 Playwright E2E skipped locally** (no local Chromium); focused disposable DB rotation suite: 6 passed. `test_master_secret_rotation_rewraps_and_new_key_totp_login_after_restart` opens the same DB in a subprocess: old key fails readiness, new key passes, and a fresh authenticator completes passkey + TOTP login.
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

## Remaining M0 blockers
1. Run live Ollama inference against an actually installed model on target hardware; verify provider/model provenance, usage, audit/ledger integrity, cap denial, and prompt nonlogging.
2. Owner locally enrolls a real passkey and TOTP, stores recovery code offline/off-host, and tests passkey+TOTP login, action step-up, and recovery. Never share secrets/codes in chat.
3. Before using master-key rotation in an installed service, update the external `GATEWAY_MASTER_KEY` secret store with the same new key before restart; verify readiness afterward.
4. Keep PR #1 draft. No merge, M1, or paid providers until live inference and owner verification are complete.

## Control decisions
- Audit pause/disable has no successful operation by design; chain integrity is a required safety control. Explicit attempts are refused and recorded.
- Tenant deletion means irreversible deactivation for API access, not erasure of ledger/audit history.
