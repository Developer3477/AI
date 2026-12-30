# GATEWAY milestones and file ownership

This plan is ordered and approval-gated. A milestone is not accepted from documentation alone: its working files, tests, local checks, CI checks, commit, push, PR evidence, and state updates must be recorded before stopping for owner approval. PR #1 stays OPEN + DRAFT; do not merge, weaken branch protection, enable paid providers, or call M0 complete before the required owner/target-host evidence exists.

## Milestone sequence

| Milestone | Scope | Entry condition | Exit condition / stop |
|---|---|---|---|
| **M0 — local-only gateway and production-readiness evidence** | Existing single-host Python/SQLite app: Ollama-only inference, tenant keys, usage reservations/ledger/audit, WebAuthn + TOTP + recovery + step-up, no-skip tests, and owner runbooks. Step 1 in the current directive adds the four governing docs; it does not finish M0. | Current branch and PR #1; preserve existing gate constraints. | Code and Linux/Windows CI are green; Linux and Windows browser E2E evidence is explicit; security/compile/whitespace/secret/dependency gates pass; target-host verifier passes against real Ollama on disposable state; owner reports exact admin-check scope and personally verifies passkey/TOTP/login, action step-up, recovery, and offline/off-host recovery-code storage; installed-service key-rotation readiness is confirmed. Keep PR draft and stop for owner approval. |
| **M1 — measured local routing and bounded cache** | Add local-only deterministic routing and a bounded cache only after M0 approval. No paid or remote providers are included. Quality/cost claims require held-out synthetic evaluation as described by `.gateway/EVALS.md`. | M0 gates are genuinely satisfied and owner approves M1. | Cache isolation/expiry/bounds and deterministic routing pass their functional/security tests; held-out evaluation and rollback evidence are recorded; Linux/Windows CI and docs agree with behavior; commit/push/update draft PR, report exact evidence, then stop for owner approval. |
| **M2 — clean GitHub clone launch proof** | Verify a clean clone can install, initialize disposable state, start the gateway, and answer readiness; document exact clone/run sequence in README and `docs/launch.md`; make CI execute that proof. This milestone does not authorize production deployment or paid providers. | M1 is approved (or owner explicitly reorders this independent launch milestone); M0 remains verified. | A CI job starts from a fresh clone, executes the published commands using generated disposable keys/database, verifies `/healthz` and `/readyz`, shuts down cleanly, and succeeds on supported platforms; docs match exact output. Commit/push/update draft PR, show command/output evidence, then stop. |

No milestone after M2 is specified by this plan. Add future milestones only through an owner-approved plan update; do not create speculative directories/files.

## File-to-milestone map

The **create/make working** column assigns every file in `docs/project-structure.md`. “Existing M0” means that file is already in the repository and belongs to the M0 implementation; “Step 1 M0 docs” means it is being authored now as a complete document. Planned M1/M2 files are not created before their approved milestone. Existing files may be updated later only when needed; related gate docs are updated in the same milestone commit.

### M0 — existing implementation and Step 1 documents

| Path | Created / made working in | Role in M0 |
|---|---|---|
| `.gateway/BACKLOG.md` | Existing M0 | Ordered gate checklist; keep incomplete evidence unchecked. |
| `.gateway/EVALS.md` | Existing M0 | Defines evaluation approach; M1 will extend it with actual results. |
| `.gateway/OWNER_INPUTS.md` | Existing M0 | Lists owner-only actions without requesting or storing secrets. |
| `.gateway/RISKS.md` | Existing M0 | Tracks unresolved safety and operational risks. |
| `.gateway/STATE.md` | Existing M0; updated for Step 1 | Canonical current gate/CI/workspace evidence and doc links. |
| `.github/workflows/ci.yml` | Existing M0 | Active Linux and Windows CI gates. M2 may extend it for the clean-clone smoke. |
| `apps/__init__.py` | Existing M0 | Python application package marker. |
| `apps/admin/admin.js` | Existing M0 | Working same-origin owner-console behavior. |
| `apps/admin/index.html` | Existing M0 | Working local owner-console document. |
| `apps/api/__init__.py` | Existing M0 | Python API package marker. |
| `apps/api/gateway/__init__.py` | Existing M0 | Gateway package marker. |
| `apps/api/gateway/__main__.py` | Existing M0 | Module launch entry point. |
| `apps/api/gateway/cli.py` | Existing M0 | Local database bootstrap and one-time owner bootstrap. |
| `apps/api/gateway/owner_auth.py` | Existing M0 | Owner ceremonies, TOTP, sessions, recovery, step-up, and cryptographic rotation. |
| `apps/api/gateway/provider.py` | Existing M0 | Loopback-only Ollama adapter. |
| `apps/api/gateway/requirements-test.txt` | Existing M0 | Pinned browser-test requirements. |
| `apps/api/gateway/requirements.txt` | Existing M0 | Pinned runtime requirements. |
| `apps/api/gateway/server.py` | Existing M0 | Loopback HTTP API, provider invocation, request caps, admin controls, and startup guards. |
| `apps/api/gateway/storage.py` | Existing M0 | SQLite state, hashed credentials, quotas, ledger, audit, and tenant lifecycle. |
| `docs/adr/ADR-0001-architecture-baseline.md` | Existing M0 | Local-first modular-monolith decision. |
| `docs/adr/ADR-0002-owner-authentication-is-a-production-blocker.md` | Existing M0 | Keeps dev bearer out of production. |
| `docs/adr/ADR-0003-owner-webauthn-totp.md` | Existing M0 | Owner authentication and recovery decision. |
| `docs/adr/ADR-0004-cross-platform-no-skip-test-evidence.md` | Existing M0 | Exact CI evidence and no-skip testing policy. |
| `docs/api.md` | Existing M0 | Publicly documented M0 API contract. |
| `docs/ci/github-actions.yml` | Existing M0 | Human-readable copy; not active workflow configuration. |
| `docs/invariant-matrix.md` | Existing M0 | Maps controls to evidence; update with every milestone. |
| `docs/launch.md` | Step 1 M0 docs | Complete current local/clone prerequisites, configuration, run, tests, and CI status; clearly marks unproven clean-clone smoke. |
| `docs/milestones.md` | Step 1 M0 docs | This ordered file allocation and gate plan. |
| `docs/project-structure.md` | Step 1 M0 docs | Authoritative tree and one-line file purpose inventory. |
| `docs/runbook.md` | Existing M0 | Operational procedures, recovery, and key rotation. |
| `docs/threat-model.md` | Existing M0 | Trust boundaries, controls, and open risks. |
| `docs/workflow.md` | Step 1 M0 docs | End-to-end current request, auth, tenant, quota, rotation, and launch flows. |
| `scripts/run_browser_e2e.py` | Existing M0 | Explicit Playwright test runner; fails if the exact test skips or is missing. |
| `scripts/run_tests.py` | Existing M0 | Full cross-platform zero-skip test entry point and Windows annotation integration. |
| `scripts/secret_scan.py` | Existing M0 | Source credential-pattern scan. |
| `scripts/summarize_test_output.py` | Existing M0 | Compact redacted CI failure summaries. |
| `scripts/verify_m0_automatable.py` | Existing M0 | Isolated target-host verifier; synthetic tests do not count as live Ollama proof. |
| `state/` | M0 runtime output | Created by bootstrap only; never check in runtime state. |
| `state/gateway.sqlite3` | M0 runtime output | Initialized SQLite state DB, generated locally. |
| `state/gateway.sqlite3-shm` | M0 runtime output | SQLite WAL shared-memory sidecar when generated. |
| `state/gateway.sqlite3-wal` | M0 runtime output | SQLite write-ahead log when generated. |
| `tests/security/__init__.py` | Existing M0 | Security test package marker. |
| `tests/security/test_owner_auth_crypto.py` | Existing M0 | TOTP, recovery-code, and encryption tests. |
| `tests/security/test_owner_auth_playwright.py` | Existing M0 | Real browser owner-authentication and destructive-step-up E2E. |
| `tests/security/test_startup_guards.py` | Existing M0 | Production, loopback, and origin guard tests. |
| `tests/security/test_webauthn_virtual_authenticator.py` | Existing M0 | Protocol-level passkey, recovery, and rotation tests. |
| `tests/test_gateway.py` | Existing M0 | API, tenant, cap, quota, audit/ledger, storage, and provider behavior tests. |
| `tests/test_m0_verifier.py` | Existing M0 | Disposable verifier isolation and redaction harness. |
| `tests/test_provider_security.py` | Existing M0 | Local endpoint and redirect-security tests. |
| `tests/test_test_output_summary.py` | Existing M0 | Formatter, annotation, skip, traceback-cap, and redaction tests. |
| `.gitignore` | Existing M0 | Excludes generated state, secrets, virtualenv, and Python caches. |
| `Makefile` | Existing M0 | Unix install, test, init, and server targets. |
| `README.md` | Existing M0; update in M2 | Status and development quickstart; M2 adds the tested clean-clone command sequence. |

### M1 — planned, gated local routing/cache implementation

| Path | Create/make working in | Required working behavior |
|---|---|---|
| `apps/api/gateway/cache.py` | M1 only | Bounded, expiry-aware local completion cache with tenant/request safety; no cross-tenant response leakage. |
| `apps/api/gateway/router.py` | M1 only | Deterministic routing among explicitly configured local Ollama models/providers; fail closed for unknown destinations. |
| `docs/adr/ADR-0005-routing-and-cache-policy.md` | M1 only | Accepted routing/cache semantics and measured trade-offs. |
| `tests/test_cache.py` | M1 only | Isolation, expiry, bounds, invalidation, and no-secret/prompt persistence tests. |
| `tests/test_routing.py` | M1 only | Deterministic policy, provenance, unavailable-local-route behavior, and no remote egress tests. |

M1 also updates existing `.gateway/EVALS.md`, `.gateway/BACKLOG.md`, `.gateway/STATE.md`, `docs/api.md`, `docs/invariant-matrix.md`, `docs/threat-model.md`, and `docs/workflow.md` only as required to describe implemented behavior and evidence. Update `docs/project-structure.md` in the same commit if files change.

### M2 — planned, gated clean-clone launch verification

| Path | Create/make working in | Required working behavior |
|---|---|---|
| `scripts/verify_clean_clone.py` | M2 only | Clone the current tested tree into a temporary directory, install/use documented commands and disposable generated configuration, start the service, verify readiness, and cleanly terminate without touching operator state. |
| `tests/test_clean_clone.py` | M2 only | Exercise smoke harness success, failure detection, process cleanup, and disposable-state isolation. |

M2 updates existing `.github/workflows/ci.yml` with a clean-clone verification job, `README.md` with the verified clone/run sequence, `docs/launch.md` with exact CI-proven commands/results, and `.gateway/STATE.md`, `docs/invariant-matrix.md`, and `docs/threat-model.md` with the evidence and remaining limitations. Do not make an active workflow change during Step 1.

## Change-control rules

1. Finish the current milestone only; do not implement files from a later section early.
2. At milestone completion run the documented tests and CI, review exact outputs, commit/push/update PR #1, update gate documents, and stop for owner approval.
3. If actual code or behavior requires another file, make the file complete and working in that same approved milestone and update this map/tree in the same commit.
4. Never check in API keys, master keys, passkey private material, recovery codes, production databases, or real user prompts.
