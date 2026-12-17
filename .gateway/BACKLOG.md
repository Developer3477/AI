# Ordered backlog

## M0 — single-host local slice
- [x] Implement canonical chat/models/health API; fake-provider contract and outage tests pass. Live Ollama remains untested.
- [x] Implement tenant API-key auth and owner-only loopback bootstrap admin; tenant cannot access admin and missing keys are denied.
- [x] Implement atomic daily token reservations, append-only usage ledger and audit chain; concurrency and tamper tests pass.
- [x] Implement bootstrap CLI for sole owner and seeded FREE tenant; key digests only are persisted.
- [x] Run M0 security/contract tests; `make test` passes.
- [ ] Implement genuine WebAuthn/passkey + TOTP authentication, recovery, and destructive-operation step-up. Required before M0 is complete or production use.

## M1 — adapters, cache, routing
- [ ] Canonical provider protocol and capability matrix; add three official-API connectors only after policy and credentials are configured.
- [ ] Per-tenant exact-match cache with provenance and invalidation tests.
- [ ] Static cheap-first router, deterministic fallback, and labeled eval corpus.

## M2+
- [ ] Semantic cache, policy evaluation, budgets/kill switches; [ ] BYOK encryption; [ ] wallet/free global cap/dashboard; [ ] USB portability; [ ] held-out eval promotion/rollback; [ ] backup/restore, SBOM, signed release, load and outage drills.
