# Ordered backlog — gate-frozen

**Do not start M1. PR #1 remains a draft M0 development slice. Do not enable paid providers or mark M0 complete until the owner-auth and live-inference acceptance checks below pass.**

## M0 blockers — ordered
- [ ] Implement localhost-only WebAuthn/passkey registration and login; accept only configured localhost origin/RP; bootstrap is local-only and one-time.
- [ ] Implement TOTP enrollment: server-generated secret, encrypted at rest using an owner-held master key, reveal once, confirmation required, replay prevented.
- [ ] Implement single-use high-entropy recovery code: reveal once, hash at rest, consume atomically, audit use.
- [ ] Implement short-lived, action-bound passkey step-up tokens for destructive operations; consume atomically; reject replay/expiry; keep four-eyes disabled.
- [ ] Replace development bearer for real owner sessions; ensure `GATEWAY_MODE=production` refuses any dev-only authentication path.
- [ ] Audit logins, enrollment, TOTP/recovery use, step-up, key changes, quota changes, and destructive actions; fail closed on audit errors.
- [ ] Tests: virtual-authenticator/browser E2E, TOTP RFC vectors/replay, expired and replayed step-up, recovery single-use, encryption-at-rest, redaction, production refusal, chain tamper.
- [ ] Add safe, step-up-protected API-key revocation; currently keys are hashed and tenant-scoped but not revocable.
- [ ] Verify live Ollama on target hardware. The current environment has no Ollama binary/server; fakes are not live-inference evidence.
- [ ] From clean checkout: `make test`, compile check, `git diff --check`, CI green; inspect threat model, invariant matrix, ADRs, runbook, API docs for accuracy.
- [ ] Owner locally enrolls passkey + TOTP and confirms recovery code is stored offline/off-host; never send secrets in chat.
- [ ] Keep PR #1 draft until all checks pass; then merge only as “M0.0 development slice” unless every M0 acceptance item truly passes.

## M1 — explicitly blocked
- Do not implement cache, multi-provider routing, paid provider adapters, or any M1 feature until M0 is completed and merged.
