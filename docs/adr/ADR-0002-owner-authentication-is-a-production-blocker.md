# ADR-0002: Keep bootstrap admin auth explicitly development-only

- **Status:** Accepted
- **Date:** 2026-12-17

## Context
The required owner control plane needs passkey/WebAuthn plus TOTP and step-up for destructive actions. The repository has no owner identity, enrollment device, recovery-code arrangement, or auth stack. Faking passkey assurance with a password or bearer token would violate the security intent.

## Decision
The development slice accepts an explicitly named `ADMIN_DEV_BEARER` only for loopback development. The server factory and CLI refuse `GATEWAY_MODE=production`; the production refusal is executable-tested. No remote bind is permitted, and tenant inference keys do not authorize administration. This is still not real owner authentication. Defer production enrollment and all destructive controls until WebAuthn/passkey + TOTP, recovery, and action-bound passkey step-up are implemented and verified.

## Consequences
- M0 can test owner/tenant authorization boundaries and proceed with local inference without storing owner personal data or inventing an identity.
- The M0 gate is not fully satisfied; production admin auth is blocked. No public deployment or remote administration is allowed.
- Environment token management is the host operator's responsibility. Never commit it or include it in chat.
