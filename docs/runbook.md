# Runbook (M0 development; production remains gated)

## Requirements and startup
Python 3.11+. `make install` creates a local virtual environment and installs pinned WebAuthn dependencies. Ollama is needed for live local inference. Use the exact model tag available on the target host.

For a fresh local host, set an operator-held master key and a development-only bearer (do not persist these in this repository):

```sh
make install
export GATEWAY_MASTER_KEY="$(python3 -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))')"
export ADMIN_DEV_BEARER="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"  # development only
make init
make start
```

`make init` is local CLI-only and one-time. Save owner/free tenant API keys and the owner enrollment code out of band; they are printed once. For a previously initialized early-development database, `python -m apps.api.gateway.cli owner-bootstrap --db ./state/gateway.sqlite3` issues one local enrollment code only if exactly one owner exists and no auth bootstrap was issued.

Open `http://localhost:8080/admin` (not a remote host) and enter the one-time code to register the owner passkey. The flow requires user verification, then reveals the generated TOTP seed/URI once. Confirm a current six-digit authenticator code; store the returned recovery code offline and off the gateway host. Recovery invalidates old passkeys/sessions and forces passkey/TOTP re-enrollment. Recovery and TOTP values are never written to logs.

Owner login is passkey assertion followed by TOTP. The session token is held in the current browser tab and expires after 15 minutes. A destructive key revoke/revoke-all operation requires a fresh passkey assertion bound to that action and session; its single-use step-up token expires in 90 seconds. Dev bearer auth cannot invoke destructive routes.

`GATEWAY_MODE=production` refuses `ADMIN_DEV_BEARER` and starts only if WebAuthn/TOTP is enrolled and the master key decrypts the stored TOTP seed. Keep the service loopback-only. The production guard and auth flow are not a go-live approval; live Ollama and browser E2E evidence remain required.

## Inference and tests
- Ollama is configured only through `GATEWAY_OLLAMA_URL`, which must be HTTP loopback; redirects are refused.
- `make test` installs pinned runtime requirements if needed and runs unit, contract, security, and protocol-level virtual-authenticator tests. The local Playwright test skips unless Chromium is installed and `GATEWAY_E2E=1` is set.
- `make install-test` installs pinned browser-test dependencies. CI additionally installs Chromium and runs the Playwright virtual authenticator E2E with `GATEWAY_E2E=1`.
- CI runs compile, whitespace, secret, dependency audit, and tests. Branch protection must be enabled by the repository owner.

## State, backup, restore
State is the SQLite DB under `./state`, not the application payload. Stop the process and copy the DB plus SQLite WAL/SHM files (or use SQLite's online backup API before it is added). Restrict state directory permissions to the service owner. Back up the owner-held `GATEWAY_MASTER_KEY` separately and securely; without it the encrypted TOTP seed is unrecoverable. Never store that key with the DB backup. Restore the DB and key only on the trusted host; verify both chains before serving.

## Credential revocation and recovery
Individual and all tenant API keys can be revoked from the owner UI/API only with a fresh action-bound passkey step-up. Revocation is audited and takes effect for new inference requests. Recovery codes are single-use hashes at rest; recovery clears old passkeys/sessions and requires full re-enrollment. If master-key rotation is required, it is not yet implemented as an API workflow; use a documented offline recovery procedure only after owner review.

## Incident response
Stop the process, preserve a copy of the database, verify audit/ledger chains, and investigate host/provider logs without collecting prompts. Do not disable audit. If the owner recovery flow is used, all old sessions and passkeys are revoked. If a chain mismatch occurs, fail closed and do not continue writes.

## Limitations
Live Ollama has not yet been verified in the build environment. Browser virtual-authenticator E2E is not yet configured (tests exercise protocol-level WebAuthn with real signatures). No paid providers, streaming, wallet billing, USB image, audit export/signing, or multi-node mode. No master-secret-rotation, tenant-delete, spend-cap-change, or audit-disable route exists. Do not treat this M0 development slice as production approved.
