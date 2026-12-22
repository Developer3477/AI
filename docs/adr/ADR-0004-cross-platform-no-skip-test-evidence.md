# ADR-0004: Cross-platform no-skip test entrypoint and failure summaries

- **Status:** Accepted for M0 verification; production approval remains gated
- **Date:** 2026-12-17

## Context
The test suite includes a browser-based owner-authentication E2E. Plain unittest discovery can skip it when its opt-in environment variable is unset, and Windows users must not require Unix `make` commands. Windows CI artifacts and logs may also be inaccessible from restricted environments, which must not result in invented failure classifications.

## Decision
Use `scripts/run_tests.py` as the cross-platform full-suite entrypoint. It enables the browser test, verifies the exact E2E test is collected, and fails on skips, errors, failures, or missing test collection. Keep an explicit Linux Playwright browser E2E step in the required `test` job before the complete suite. The existing Windows job runs the exact Windows unittest discovery command and then the cross-platform entrypoint, uploading both complete outputs. On Windows GitHub Actions, `run_tests.py` reads the completed exact-command log, combines it with the entrypoint result, and emits compact GitHub annotations containing failure/skip names, final summaries, and up to five distinct traceback excerpts. Labeled credentials are redacted. This uses the existing workflow step and does not require changing the workflow file; uploaded logs remain the complete record.

## Consequences and verification
- README and runbook provide PowerShell commands without `make`.
- Latest Linux required PR run `51153576388` passed job `test`. The exact browser annotation confirms `tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke` ran once with zero skips; the no-skip suite and other checks passed.
- The Windows `windows-portability` job failed in the combined test step on run `51153576388` (job `157980188485`). Dependency and Chromium setup passed; artifact `17586828206` uploaded but could not be retrieved because the download redirects to a blocked blob-storage host. No Windows failure names or tracebacks are claimed yet. The parser path in the entrypoint is newly added and awaits the next CI run for verification.
- Nine focused parser/integration tests cover failing and skipped names, summaries, deduplication, the five-traceback cap, missing summaries, credential redaction, and combining both Windows logs. Local Chromium is unavailable, so local browser E2E is not claimed; required Linux CI is authoritative. Windows is not passing until its CI job passes or exact evidence proves a platform-only limitation and documents the workaround.
- This decision does not change application behavior, authentication requirements, or M0 exit gates.
