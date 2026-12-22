# ADR-0001: Portable local-first modular monolith

- **Status:** Accepted for the initial single-host slice
- **Date:** 2026-12-17

## Context
The repository was effectively empty. The first gate needs offline-friendly local inference, usage controls, append-only records, and one-command operation, with minimal supply-chain and installation burden.

## Decision
Use Python 3.11 and SQLite WAL for the first modular monolith. The inference/storage core uses the standard library; owner authentication adds pinned `py_webauthn` and cryptography dependencies as recorded in ADR-0003. Keep boundaries explicit (HTTP/API, auth, storage, ledger, provider adapter). Local inference connects only to Ollama at a configurable loopback URL. Do not add remote providers or paid egress in M0. Store tenant key hashes; do not persist request bodies.

## Consequences
- Minimal dependency footprint and an immediately runnable test suite; portable to host installs.
- This differs from the suggested TypeScript default because a clean repository and offline/single-host goal make a pinned external runtime/dependency graph unnecessary for the first gate. Revisit only with measured interoperability or scaling needs.
- Token counts from the local adapter are model-reported when available; admission uses conservative request estimates and reservations. Estimates are not billing facts.
- A static owner bearer secret is development/bootstrap authentication only. It is not an acceptable production substitute for passkey + TOTP; remote administration remains disabled.

## Research
No external API or pricing claims are relied upon. Ollama's API use is isolated behind the local connector; exact compatibility is covered with a fake HTTP server in tests. Re-verify official documentation before adding external providers.
