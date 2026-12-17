# Ordered backlog — M0 frozen

**Do not start M1. Do not enable paid providers. PR #1 stays OPEN + DRAFT. Do not call M0 complete or merge before required live/browser/owner evidence is green.**

## M0 remaining acceptance tasks
- [x] WebAuthn/passkey registration/login bound to localhost origin, challenge, RP ID and user verification.
- [x] TOTP server seed, encrypted-at-rest AES-GCM with operator master key, enrollment token, confirmation, replay protection and RFC vectors.
- [x] Single-use high-entropy recovery code, SHA-256 hash at rest, recovery audit, session/passkey invalidation, mandatory re-enrollment.
- [x] Fifteen-minute owner sessions and fresh 90-second one-time action/session-bound passkey step-up.
- [x] Individual/revoke-all API-key operations with public IDs, hashed secrets, immediate enforcement and audit; dev bearer cannot authorize destructive changes.
- [x] Refuse production when dev bearer is set; allow production only with enrolled owner and usable master key.
- [x] Local-only owner UI, CLI bootstrap, localhost Origin/Host and peer checks; no default password/no remote bootstrap.
- [x] Add pinned runtime/test dependency manifests, CI workflow, compile, whitespace, secret and dependency-audit steps, and Playwright virtual-authenticator E2E job.
- [x] Add cryptographic protocol-level virtual authenticator and extensive TOTP/recovery/step-up/key-revocation tests.
- [ ] Run actual Playwright Chromium E2E in CI and require a green check; local browser test was skipped because Chromium is unavailable here.
- [ ] Live Ollama smoke on target hardware. Verify real local response, provenance, usage, ledger/audit, cap denial and prompt nonlogging. Fakes do not satisfy this.
- [ ] Owner locally enrolls real passkey + TOTP, stores recovery code offline/off-host, and tests login/recovery/step-up. Never send secrets or codes in chat.
- [ ] Implement destructive endpoints for tenant delete, master-secret rotation, audit disable (prefer permanent prohibition), and spend-cap changes only if needed; every available mutation requires matching step-up. None exists today.
- [ ] Resolve any CI/test/doc findings; keep PR draft until all required evidence passes.

## M1 — blocked
No exact cache, multi-provider routing, paid-provider adapters, or other M1 work until M0 is verified and merged.
