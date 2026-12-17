# GATEWAY build state

**Current gate:** M0 — single-host vertical slice (implemented development slice; production auth blocker remains)
**Branch:** `arena/9f209aff-ai`

## Done
- Repository reconciled (initially just README; no existing application work overwritten).
- Python 3.11 standard-library modular monolith, SQLite WAL, forward migration for reservation expiry.
- OpenAI-shaped local chat, models, health/readiness and own-usage API; replaceable Ollama adapter rejects non-loopback endpoints and redirects.
- Hashed tenant keys; sole seeded owner and FREE demo tenant; owner-only loopback bootstrap admin; one-time API key return.
- Daily quota reservations are transactional and concurrent-safe; conservative pre-call admission bound; failed provider calls release holds; actual usage exceeding reservation is rejected.
- Append-only usage and audit tables with verified hash chains; chain damage blocks append and readiness.
- Prompt bodies are not persisted; inference provenance, zero local cost and request ID are returned.
- Runbook, API contract, threat model, ADRs, risks, backlog, eval plan and invariant matrix created.

## Next
1. Implement owner WebAuthn/passkey enrollment/assertion, TOTP, recovery and step-up with tests; do not relax ADR-0002.
2. Finish M0 owner-login/demo flow and test restart/crash/expiry and red-team controls.
3. Only after M0 passes, proceed to M1 exact cache, canonical adapter registry and static router.

## Blockers / owner-gated
- Production owner identity and actual passkey + TOTP enrollment plus confirmation the recovery code is stored offline. Current environment bearer is development-only; M0 is not complete and remote admin/deployment is prohibited.
- Target hardware/model presence unknown; default connector is Ollama loopback and fails closed when unavailable.
- Production provider accounts, pricing, caps, billing, domain, legal facts and release signing are deliberately not requested before their gates.

## Evidence
- `make test`: 16 tests pass (API/auth, owner boundary, race-safe quotas, provider outage, prompt/key redaction, audit/ledger tampering, SSRF endpoint/redirect checks).
- `python3 -m compileall -q apps tests`: pass.
- `git diff --check`: pass.
- Tests use fake local provider; no live Ollama/model download validated.
