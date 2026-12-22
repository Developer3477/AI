# ADR-0003: Owner authentication uses WebAuthn, encrypted TOTP, and recovery

- **Status:** Accepted for M0 implementation; production approval remains gated
- **Date:** 2026-12-17

## Research
- py_webauthn upstream documentation describes server-side `generate_registration_options`, `verify_registration_response`, `generate_authentication_options`, and `verify_authentication_response`, and documents JSON/base64url browser exchange: https://github.com/duo-labs/py_webauthn (reviewed 2026-12-17).
- PyPI metadata confirms `webauthn` 3.0.1 supports Python >=3.10 and lists its runtime dependency set: https://pypi.org/project/webauthn/ (queried 2026-12-17).

## Decision
Use the maintained py_webauthn server verifier rather than handwritten WebAuthn parsing or signatures. Pin `webauthn` and its complete runtime dependency set in `apps/api/gateway/requirements.txt`. Require localhost origin, `localhost` RP ID, user verification, a one-use challenge, and short expirations. TOTP uses RFC 6238 HMAC-SHA1 with replay-counter rejection; its seed is encrypted with AES-GCM under an operator-held 32-byte `GATEWAY_MASTER_KEY`. Recovery codes have 256 bits of entropy and only SHA-256 digests are stored.

Owner sessions are 15 minutes. Destructive passkey step-up challenges bind one allowed action to the active session; resulting tokens expire in 90 seconds and are consumed once. The development bearer cannot use destructive routes. The server remains loopback-only.

## Consequences and gaps
- No password-only path is introduced. Bootstrap and recovery credentials are single-use and local-origin only.
- The browser UI is local and has no third-party script or network dependency. Tests use a protocol-level virtual authenticator that generates valid COSE/CBOR attestation and signs real WebAuthn assertions. The dedicated Playwright browser virtual-authenticator job passed in required Linux PR run `51156218208`: annotation reports `1 collected, 1 run, 0 skipped`. This closes the Linux CI browser-test item, but does not by itself complete the M0 gate; Windows portability also passed in PR run `51156218208`; the no-skip Windows entrypoint confirms the browser E2E ran with no skips.
- Master-key backup/rotation, WebAuthn multi-device recovery policy, API session revocation, and owner-enrollment audit review remain operational hardening tasks. Never use a development bearer in production.
