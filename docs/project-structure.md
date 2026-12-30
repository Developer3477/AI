# GATEWAY project structure

**Authority:** this file is the inventory of the intended repository layout for the current M0 single-host app and the explicitly planned M1/M2 additions below. A `planned` entry is documentation only: its file is not created until its milestone is approved and the implementation is working. No incomplete source files are created to reserve paths. `.git` and local virtual environments are tooling/runtime internals, not project deliverables.

## Repository tree and file purposes

```text
/
├── .gateway/                                      # project gate state and decision-support notes
│   ├── BACKLOG.md                                 # ordered M0 gate checklist and blocked later milestones
│   ├── EVALS.md                                   # evaluation method and M1 routing evidence requirements
│   ├── OWNER_INPUTS.md                            # owner-only evidence required; explicitly excludes secret values
│   ├── RISKS.md                                   # current risks, mitigations, and unresolved evidence
│   └── STATE.md                                   # current project state, evidence, and next permitted work
├── .github/
│   └── workflows/
│       └── ci.yml                                 # Linux security/test gates and Windows portability job
├── apps/
│   ├── __init__.py                                # Python package marker for application modules
│   ├── admin/
│   │   ├── admin.js                               # localhost owner console, ceremonies, tenant/key controls
│   │   └── index.html                             # static owner-console document served by the gateway
│   └── api/
│       ├── __init__.py                            # Python package marker for API modules
│       └── gateway/
│           ├── __init__.py                        # gateway package marker
│           ├── __main__.py                        # `python -m apps.api.gateway` entry point
│           ├── cli.py                             # local-only initialization and owner-bootstrap commands
│           ├── cache.py                           # planned M1 bounded response-cache implementation
│           ├── owner_auth.py                      # WebAuthn, TOTP, session, recovery, step-up, and key rotation logic
│           ├── provider.py                        # loopback-only Ollama provider adapter and response model
│           ├── router.py                          # planned M1 deterministic local-provider routing policy
│           ├── requirements-test.txt              # pinned browser-test dependencies
│           ├── requirements.txt                   # pinned runtime dependency set
│           ├── server.py                           # loopback HTTP API, request validation, quotas, and startup guards
│           └── storage.py                          # SQLite schema, tenant/key lifecycle, reservations, ledger, and audit
├── docs/
│   ├── adr/
│   │   ├── ADR-0001-architecture-baseline.md      # accepted local-first modular-monolith decision
│   │   ├── ADR-0002-owner-authentication-is-a-production-blocker.md # dev-only bootstrap-auth decision and production gate
│   │   ├── ADR-0003-owner-webauthn-totp.md        # owner authentication and recovery design decision
│   │   ├── ADR-0004-cross-platform-no-skip-test-evidence.md # exact cross-platform no-skip test evidence decision
│   │   └── ADR-0005-routing-and-cache-policy.md   # planned M1 decision record; created only with working M1 code
│   ├── api.md                                     # M0 inference and owner API contract
│   ├── ci/
│   │   └── github-actions.yml                     # readable documentation copy of CI, not an active workflow
│   ├── invariant-matrix.md                        # invariant-to-test/evidence traceability matrix
│   ├── launch.md                                  # prerequisites, configuration, clone/run, tests, and CI guide
│   ├── milestones.md                              # file-to-milestone allocation and approval gates
│   ├── project-structure.md                       # authoritative repository file and directory inventory
│   ├── runbook.md                                 # operator procedures, backup/recovery, and rotation
│   ├── threat-model.md                            # assets, trust boundaries, controls, and open risks
│   └── workflow.md                                # request, identity, quota, lifecycle, rotation, and launch walkthrough
├── scripts/
│   ├── run_browser_e2e.py                         # exact Playwright E2E runner that fails on skip/uncollected test
│   ├── run_tests.py                               # cross-platform complete no-skip unittest entry point
│   ├── secret_scan.py                             # high-confidence source credential-pattern scan
│   ├── summarize_test_output.py                   # redacted Windows test failure/skip annotations
│   ├── verify_m0_automatable.py                   # isolated target-host real Ollama, usage, audit, quota, and rotation verifier
│   └── verify_clean_clone.py                      # planned M2 clean-clone start/readiness smoke command
├── state/                                         # runtime-created, ignored local database directory
│   ├── gateway.sqlite3                            # generated SQLite service database; never commit production data
│   ├── gateway.sqlite3-shm                         # generated SQLite shared-memory sidecar when WAL is active
│   └── gateway.sqlite3-wal                         # generated SQLite write-ahead log when WAL is active
├── tests/
│   ├── security/
│   │   ├── __init__.py                            # security test package marker
│   │   ├── test_owner_auth_crypto.py               # TOTP, recovery, encryption, and replay cryptographic tests
│   │   ├── test_owner_auth_playwright.py            # real-browser owner enrollment/login/step-up E2E
│   │   ├── test_startup_guards.py                  # loopback, production, and auth-origin startup guards
│   │   └── test_webauthn_virtual_authenticator.py   # protocol-level WebAuthn, recovery, and rotation flow tests
│   ├── test_cache.py                               # planned M1 bounded cache correctness and isolation tests
│   ├── test_gateway.py                             # HTTP, tenant, quota, ledger, audit, and storage lifecycle tests
│   ├── test_m0_verifier.py                         # disposable verifier harness and output/isolation tests
│   ├── test_provider_security.py                   # loopback endpoint and redirect refusal tests
│   ├── test_routing.py                              # planned M1 deterministic routing and fallback tests
│   ├── test_test_output_summary.py                  # Windows annotation formatting, deduplication, and redaction tests
│   └── test_clean_clone.py                         # planned M2 clean-clone launch/readiness acceptance test
├── .gitignore                                      # excludes local state, virtualenv, secrets, and Python artifacts
├── Makefile                                        # Unix install, test, init, and start convenience targets
└── README.md                                       # project status and current development quickstart
```

## Directory inventory

| Directory | Purpose | Status |
|---|---|---|
| `/` | Git repository root and Python project entry point | Present |
| `.gateway/` | Gate tracking, owner evidence checklist, risk/evaluation notes | Present |
| `.github/workflows/` | Active GitHub Actions workflow definitions | Present |
| `apps/` | Deployable application packages | Present |
| `apps/admin/` | Static, same-origin localhost owner UI | Present |
| `apps/api/` | Python API packages | Present |
| `apps/api/gateway/` | Single-host GATEWAY server, auth, provider, storage, and planned cache/routing modules | Present; cache/router planned for M1 |
| `docs/` | Operator, developer, API, architecture, and gate documentation | Present |
| `docs/adr/` | Accepted architectural decisions and planned M1 decision | Present; ADR-0005 planned |
| `docs/ci/` | Human-readable CI workflow reference, not executable configuration | Present |
| `scripts/` | Executable test, scan, and verification entry points | Present |
| `state/` | Runtime database directory produced by initialization; git-ignored | Runtime-created, absent from a clean checkout |
| `tests/` | Unit, integration, security, browser, and future acceptance tests | Present; M1/M2 test files planned |
| `tests/security/` | Authentication and security-specific test cases | Present |

## Inventory rules

- Existing tracked paths are source-of-truth code/docs as of this commit; this inventory does not claim every historical gate is complete.
- `state/gateway.sqlite3*` are generated runtime artifacts. `make init` or the CLI creates the database; do not create or commit a sample production database.
- `docs/ci/github-actions.yml` is informational. Only `.github/workflows/ci.yml` is active CI configuration.
- Planned M1/M2 paths are not files in the checkout yet. They may be added only in their approved milestone, with functional implementation and tests in the same change.
- Files not listed here are not part of the agreed project structure; update this document in the same commit if a later approved milestone adds one.
