# GATEWAY build state

**Gate:** M0 — development slice only; gate remains OPEN.
**Branch/PR:** `arena/9f209aff-ai`, PR #1 OPEN + DRAFT.
**Freeze:** Do not start M1, enable paid providers, or mark M0 complete before real owner WebAuthn/passkey + TOTP + recovery + destructive-action step-up are implemented, tested, and merged.

## Review findings
- The code binds to `127.0.0.1` by default and refuses non-loopback binds.
- The former ambiguous owner bearer is now named `ADMIN_DEV_BEARER`, is documented development-only, and both `main()` and `create_server()` refuse `GATEWAY_MODE=production`.
- Added `tests/security/` startup guards, no-CORS assertion, HTTP-level parallel low-cap test, and prompt-log capture. A concurrent test exposed the default HTTP accept backlog; it is now enlarged to absorb the test burst. This is not production concurrency governance.
- No CORS wildcard or default owner password. No actual secrets found in tracked files; secret-pattern scan matches documentation, names, and synthetic test fixture strings only.
- API keys are SHA-256 hashed and tenant-scoped but currently are **not revocable**; no revoke route is exposed before step-up exists.
- Hash-chained ledger/audit checks are exercised, but are not externally anchored/non-repudiating.

## Verified
- `make test`: 22 passed from the current PR checkout.
- `python3 -m compileall -q apps tests`: passed.
- `git diff --check`: passed.
- Quota HTTP concurrency test: 24 simultaneous fake-provider requests; admitted ledger token sum remained <= tenant daily cap, excess returned 429.
- Production startup refusal and loopback binding tests pass.
- Clean live Ollama verification **not run**: `ollama` is not installed and port 11434 is not listening. The fake provider is not accepted as live inference proof.
- Working checkout is the active PR branch; no branch switch was made. PR is still draft; no merge.

## M0 blockers / next work
1. Implement true localhost WebAuthn/passkey registration and login, TOTP enrollment/confirmation with encryption at rest and replay prevention, single-use hashed recovery, action-bound short-lived passkey step-up, and audit coverage.
2. Add browser virtual-authenticator/E2E tests plus RFC TOTP vectors, recovery/step-up replay/expiry tests, encrypted secret-at-rest and redaction tests.
3. Add owner-controlled API-key revocation only when destructive-action step-up is available.
4. Run live Ollama on a target host with a model actually available there; verify provenance, usage, audit, cap, ledger and prompt nonlogging.
5. Keep PR #1 draft until all of the above, clean-checkout tests, CI, and docs pass. Merge as M0 development slice only if appropriate; never label current state M0 complete.

## Owner-only enrollment (later, never via chat secrets)
The code/enrollment flow is not ready. Once it is, owner must use a real passkey, enroll TOTP, store recovery offline off-host, and locally test login/step-up/recovery. Do not send authentication secrets or codes in chat.
