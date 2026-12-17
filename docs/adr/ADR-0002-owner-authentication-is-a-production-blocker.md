# ADR-0002: Keep bootstrap admin auth explicitly development-only

- **Status:** Accepted
- **Date:** 2026-12-17

## Context
The required owner control plane needs passkey/WebAuthn plus TOTP and step-up for destructive actions. The repository has no owner identity, enrollment device, recovery-code arrangement, or auth stack. Faking passkey assurance with a password or bearer token would violate the security intent.

## Decision
M0 implements an environment-provided owner bootstrap bearer only for a loopback development instance, audits every admin auth attempt, and does not label it production-ready. No remote bind is permitted. Tenant inference keys do not authorize administration. Defer production owner enrollment until an owner-facing WebAuthn + TOTP flow and recovery process can be implemented and verified.

## Consequences
- M0 can test owner/tenant authorization boundaries and proceed with local inference without storing owner personal data or inventing an identity.
- The M0 gate is not fully satisfied; production admin auth is blocked. No public deployment or remote administration is allowed.
- Environment token management is the host operator's responsibility. Never commit it or include it in chat.
