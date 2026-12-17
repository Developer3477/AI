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
- GitHub Actions CI run: **success**, `test` check, commit `b9ecfea5df45eaa2181b1289562dd89c2f0c0754`; workflow installed Chromium and ran tests with `GATEWAY_E2E=1`: https://github.com/Developer3477/AI/actions/runs/50086810227
- CI steps passed: dependency install, Chromium install, tests, compile, whitespace check, secret scan, pip-audit. Current changes still require another green run.
- New security tests cover soft tenant deletion, owner tenant protection, cap update validation/audit, audit-disable prohibition, secret rotation rewrap/old-key rejection, and route action-bound step-up. Existing key revoke/revoke-all immediate enforcement tests pass.
- Owner reports branch protection enabled on `main` requiring the CI check; direct API read is not available to this integration.
- Live Ollama remains unverified in this sandbox; no target-hardware provenance/usage/ledger/audit/cap/prompt-redaction smoke evidence. Fake-provider tests are not accepted.
- Owner real passkey + TOTP enrollment, offline recovery storage, and recovery/login/step-up check remain pending.

## Remaining M0 blockers
1. Run live Ollama inference against an actually installed model on target hardware; verify provider/model provenance, usage, audit/ledger integrity, cap denial, and prompt nonlogging.
2. Owner locally enrolls a real passkey and TOTP, stores recovery code offline/off-host, and tests passkey+TOTP login, action step-up, and recovery. Never share secrets/codes in chat.
3. After a master-key rotation, ensure the new key is persisted in the operator's external secret store before service restart; rotation cannot safely mutate service-manager configuration from the app.
4. Run local verification after current edits and push the M0 action-control changes to this branch; require green CI for the new head.
5. Keep PR #1 draft. No merge, M1, or paid providers until all blockers are resolved.

## Control decisions
- Audit pause/disable has no successful operation by design; chain integrity is a required safety control. Explicit attempts are refused and recorded.
- Tenant deletion means irreversible deactivation for API access, not erasure of ledger/audit history.
