# GATEWAY build state

**Gate:** M0 — implementation in progress; gate remains OPEN.
**Branch/PR:** `arena/9f209aff-ai`, PR #1 OPEN + DRAFT.
**Freeze:** Do not start M1, enable paid providers, merge, or mark M0 complete until all M0 controls, live Ollama, and CI evidence pass.

## Implemented in this M0 continuation
- Localhost-only WebAuthn/passkey registration and passkey → TOTP login using py_webauthn. Registration challenge, expected RP/origin, UV, session expiry, pending-login lifetime and bounded TOTP attempts are enforced.
- Server-generated TOTP secret encrypted with AES-GCM under operator-held `GATEWAY_MASTER_KEY`; one-time reveal plus enrollment token and valid-code confirmation; RFC 6238 TOTP with replay counter rejection.
- High-entropy recovery code returned once, stored only as SHA-256; consume is one-time, revokes sessions/passkeys/challenges, and requires passkey/TOTP re-enrollment.
- Fifteen-minute owner session; 90-second action-bound, session-bound, one-time WebAuthn step-up; action implemented for revoke-one and revoke-all tenant API keys.
- Tenant keys now contain public key IDs, are SHA-256 hashed, revocable immediately, and audited. Dev bearer alone cannot invoke destructive routes.
- Local-only CLI bootstrap for fresh databases and one-time upgrade bootstrap for eligible old dev DBs. Local owner UI is same-origin/no third-party scripts.
- Production startup refuses `ADMIN_DEV_BEARER`; only an enrolled owner with a decryptable TOTP seed and master key may start in production mode. Server binds loopback only.
- CI workflow added: pinned GitHub actions, `make install-test`, tests, Chromium install, compile, diff check, secret scan, and pip-audit.

## Exact evidence from this checkout
- `make test`: **36 pass, 1 browser E2E skipped locally** (Playwright installed; Chromium browser unavailable in this sandbox).
- Protocol-level virtual authenticator test creates WebAuthn COSE/CBOR registration data and ECDSA-signed assertions; includes wrong-origin, passkey+TOTP login, recovery re-enrollment, step-up action/session/expiry/replay, and production-ready startup checks.
- `python3 -m compileall -q apps tests scripts`: pass.
- `git diff --check`: pass.
- `python scripts/secret_scan.py`: pass (high-confidence patterns; synthetic tests only).
- `.venv/bin/pip-audit -r apps/api/gateway/requirements.txt -r apps/api/gateway/requirements-test.txt`: no known vulnerabilities.
- Parallel HTTP quota test: 24 fake-provider calls; usage ledger stayed within tenant cap; over-cap calls were denied. This is not Ollama evidence.
- Production mode refuses dev bearer and refuses un-enrolled auth; it starts with test-enrolled auth and no dev bearer.
- Live Ollama remains unverified: binary absent and port 11434 is unavailable. Fake provider tests are not accepted as proof.
- GitHub CI has not yet reported a check for the new workflow. Branch protection is an owner action.

## Remaining M0 blockers
1. Run the Playwright Chromium virtual-authenticator E2E (CI workflow now does this); fix any failure and require a green GitHub check.
2. Run Ollama against a real model on target hardware; verify returned model/provider, ledger, audit, usage, cap denial and prompt redaction.
3. Owner performs actual local passkey/TOTP enrollment, stores recovery code offline/off-host, and tests recovery and step-up. Never send codes/secrets in chat.
4. Tenant delete, master-secret rotation, audit disable, and spend-cap-change operations are not implemented. If added, each must consume a fresh action-bound passkey step-up. Audit export/anchoring and measured resource governance remain later security work.
5. Keep PR #1 draft; no merge and no M1 until these checks and docs pass.
