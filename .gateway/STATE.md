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
- Local `make test`: **42 passed, 1 Playwright E2E skipped locally** (no local Chromium).
- `python3 -m compileall -q apps tests scripts`, `git diff --check`, secret scan, and pinned dependency audit: pass on current edits.
- GitHub Actions CI run: **success** on current commit `7244b809114ff9385ccf451a442cbe8b03f3e950`; `test` required check, Chromium install, `GATEWAY_E2E=1`, tests, compile, whitespace, secret scan, pip-audit: https://github.com/Developer3477/AI/actions/runs/50089683784
- Previous CI run `50086810227` also passed on prior head. CI is green on the current pushed head.
- New security tests cover soft tenant deletion, owner tenant protection, cap update validation/enforcement/audit, audit-disable prohibition, secret rotation rewrap/old-key rejection, and route action-bound step-up. Existing key revoke/revoke-all immediate enforcement tests pass.
- Owner reports `main` branch protection enabled with the CI check required.
- Live Ollama remains unverified in this sandbox; no target-hardware provenance/usage/ledger/audit/cap/prompt-redaction smoke evidence. Fake-provider tests are not accepted.
- Owner real passkey + TOTP enrollment, offline recovery storage, and recovery/login/step-up check remain pending.

## Remaining M0 blockers
1. Run live Ollama inference against an actually installed model on target hardware; verify provider/model provenance, usage, audit/ledger integrity, cap denial, and prompt nonlogging.
2. Owner locally enrolls a real passkey and TOTP, stores recovery code offline/off-host, and tests passkey+TOTP login, action step-up, and recovery. Never share secrets/codes in chat.
3. Before using master-key rotation in an installed service, update the external `GATEWAY_MASTER_KEY` secret store with the same new key before restart; verify readiness afterward.
4. Keep PR #1 draft. No merge, M1, or paid providers until live inference and owner verification are complete.

## Control decisions
- Audit pause/disable has no successful operation by design; chain integrity is a required safety control. Explicit attempts are refused and recorded.
- Tenant deletion means irreversible deactivation for API access, not erasure of ledger/audit history.
