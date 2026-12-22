# ADR-0004: Cross-platform no-skip test entrypoint and failure summaries

- **Status:** Accepted for M0 verification; production approval remains gated
- **Date:** 2026-12-17

## Context
The test suite includes a browser-based owner-authentication E2E. Plain unittest discovery can skip it when its opt-in environment variable is unset, and Windows owners must not require Unix `make` commands. Windows CI artifacts and logs may also be inaccessible from restricted environments, which must not result in invented failure classifications.

## Decision
Use `scripts/run_tests.py` as the cross-platform full-suite entrypoint. It enables the browser test, verifies the exact E2E test is collected, and fails on skips, errors, failures, or missing test collection. Keep an explicit Linux Playwright browser E2E step in the required `test` job before the complete suite. Add a Windows CI job that runs the exact Windows unittest discovery command and the cross-platform entrypoint, uploads both complete outputs, and emits compact annotations containing test names, final summaries, and up to five distinct traceback excerpts even when artifact downloads are unavailable. Preserve complete artifacts for later diagnosis; annotations are diagnostic evidence, not a substitute for complete logs.

## Consequences and verification
- README and runbook provide PowerShell commands without `make`.
- Latest Linux required PR run `51152984167` passed job `test`. The exact browser annotation confirms `tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke` ran once with zero skips; the no-skip suite and other checks passed.
- The Windows `windows-portability` job failed in the combined test step on run `51152984167`. Dependency and Chromium setup passed; artifact `17586912045` uploaded but could not be retrieved from this sandbox because the download redirects to an unavailable blob-storage host. No Windows failure names or tracebacks are claimed. The summary workflow step and parser tests are in the docs copy `docs/ci/github-actions.yml`; the GitHub App rejected updating the real workflow for lack of `workflows` permission. After owner application, verify the summary annotations in the next CI cycle.
- Do not weaken or skip the browser test to accommodate local browser-install restrictions. Required CI with installed Chromium is authoritative for Linux E2E; Windows is not considered passing until its CI job passes or exact evidence establishes a platform-only limitation and documented workaround.
- This decision does not change application behavior, authentication requirements, or the M0 exit gates.
