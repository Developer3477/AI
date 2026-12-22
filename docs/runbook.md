# Runbook (M0 development; production remains gated)

## Requirements and startup
Python 3.11+. `make install` creates a local virtual environment and installs pinned WebAuthn dependencies. Ollama is needed for live local inference. Use the exact model tag available on the target host.

For a fresh local host, set an operator-held master key and a development-only bearer (do not persist these in this repository). On Unix:

```sh
make install
export GATEWAY_MASTER_KEY="$(python3 -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))')"
export ADMIN_DEV_BEARER="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"  # development only
make init
make start
```

On Windows PowerShell (no `make` needed):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r apps/api/gateway/requirements.txt
$env:GATEWAY_MASTER_KEY = (& .\.venv\Scripts\python.exe -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='))")
$env:ADMIN_DEV_BEARER = (& .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))")  # development only
.\.venv\Scripts\python.exe -m apps.api.gateway.cli init --db .\state\gateway.sqlite3
.\.venv\Scripts\python.exe -m apps.api.gateway.server
```

`make init` is local CLI-only and one-time. Save owner/free tenant API keys and the owner enrollment code out of band; they are printed once. For a previously initialized early-development database, `python -m apps.api.gateway.cli owner-bootstrap --db ./state/gateway.sqlite3` issues one local enrollment code only if exactly one owner exists and no auth bootstrap was issued.

Open `http://localhost:8080/admin` (not a remote host) and enter the one-time code to register the owner passkey. The flow requires user verification, then reveals the generated TOTP seed/URI once. Confirm a current six-digit authenticator code; store the returned recovery code offline and off the gateway host. Recovery invalidates old passkeys/sessions and forces passkey/TOTP re-enrollment. Recovery and TOTP values are never written to logs.

Owner login is passkey assertion followed by TOTP. The session token is held in the current browser tab and expires after 15 minutes. A destructive key revoke/revoke-all operation requires a fresh passkey assertion bound to that action and session; its single-use step-up token expires in 90 seconds. Dev bearer auth cannot invoke destructive routes.

`GATEWAY_MODE=production` refuses `ADMIN_DEV_BEARER` and starts only if WebAuthn/TOTP is enrolled and the master key decrypts the stored TOTP seed. Keep the service loopback-only. The production guard and auth flow are not a go-live approval; explicit browser E2E passed in required CI run `50119575391` (job `test`), while live Ollama evidence remains required.

## Inference and tests
- Ollama is configured only through `GATEWAY_OLLAMA_URL`, which must be HTTP loopback; redirects are refused.
- `make test` runs unittest discovery but may skip the browser test when `GATEWAY_E2E` is unset; that is not a full-suite pass.
- `make install-test` installs pinned browser-test dependencies on Unix. On Windows PowerShell, use `py -3.11 -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -r apps/api/gateway/requirements.txt -r apps/api/gateway/requirements-test.txt`, followed by `.\.venv\Scripts\python.exe -m playwright install chromium`.
- The cross-platform no-skip full-suite entrypoint is `.venv/bin/python scripts/run_tests.py` on Unix or `.\.venv\Scripts\python.exe scripts\run_tests.py` in PowerShell. It enables the explicit browser test and exits nonzero if that test is missing, skipped, or fails. Chromium must already be installed.
- Exact local command after `make install-test` and `GATEWAY_E2E=1` (requires Chromium installed):
  `.venv/bin/python scripts/run_browser_e2e.py tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke`
- The explicit Linux CI E2E step `Run explicit Playwright browser E2E (no skips allowed)` runs before the no-skip full-suite entrypoint in the required `test` job. Windows CI also runs the browser test through `scripts/run_tests.py` after installing Chromium; only its completed Windows result can establish Windows E2E evidence.
- Latest required Linux PR check `test` passed in run `51155280250`: explicit browser E2E annotation verified one collected/run with zero skips, followed by the no-skip full-suite entrypoint, compile, whitespace, secret scan, and dependency audit. The separate Windows `windows-portability` job failed in its combined test step after dependency and Chromium installation succeeded. Its output artifact uploaded; the blob-storage redirect may be inaccessible, but in-step annotations exposed repeated `PermissionError: [WinError 32]` during temporary-directory cleanup, consistent with open SQLite handles. Only five traceback excerpts were annotated, so the remaining failures are not independently classified. `Storage.connect()` now returns a connection that closes on context exit, with a regression test. The Windows fix remains unverified until the next CI cycle; do not treat the annotated failure as a pass.
- CI also compiles, checks whitespace, scans secrets, and audits pinned dependencies. Branch protection is owner-managed.
- One owner-run target-host verification command is `.venv/bin/python scripts/verify_m0_automatable.py`. It starts GATEWAY against a newly generated disposable SQLite DB, uses ephemeral generated API/admin/master test keys, verifies the configured loopback Ollama model, inference provenance/usage/chains/quota denial/prompt redaction, and runs the disposable master-key rotation/restart test. It prints only PASS/FAIL with redacted evidence and exits nonzero if any check fails. It never reads the installed service DB or uses its credentials. Set `GATEWAY_OLLAMA_MODEL` before running only if the target's installed model differs from the default; the configured model must exist locally in Ollama.
- Owner-reported admin evidence is recorded as: “Owner reports admin access checked; exact scope and remaining owner-only checks must be listed.” The scope is unspecified. This does not establish real passkey/TOTP enrollment or login, action-bound step-up, recovery, or offline/off-host recovery-code storage; those still require the owner.

## State, backup, restore
State is the SQLite DB under `./state` (or `GATEWAY_DB`), not the application payload. Restrict the state directory to the service account. Back up the owner-held `GATEWAY_MASTER_KEY` separately in the external secret manager; never place it beside the database backup. Use SQLite's online backup API so WAL state is included. Verify the ledger and audit chains before serving a restored database.

## Master-secret rotation runbook
This is a maintenance procedure. The old key remains the service's configured key until the database rewrap succeeds. The admin page's `Master-secret rotation` control submits the new key over the loopback-only owner session after a matching passkey step-up; request bodies are not logged. Never paste either key or a TOTP/recovery code into chat, a ticket, shell history, or a repository.

### 1. Backup and pre-check
Set `GATEWAY_DB` to the exact production database path (default `./state/gateway.sqlite3`). Schedule a brief maintenance window and prevent concurrent owner changes. Confirm current key is recoverable from the external secret manager without printing it, owner login works, and owner-auth state is active. Then verify chains and take an online SQLite backup:

```sh
export GATEWAY_DB="${GATEWAY_DB:-./state/gateway.sqlite3}"
.venv/bin/python - <<'PY'
import os, sqlite3
from pathlib import Path
from apps.api.gateway.storage import Storage
path = Path(os.environ["GATEWAY_DB"]).resolve()
store = Storage(str(path))
assert store.verify_chain("ledger"), "ledger chain invalid; abort rotation"
assert store.verify_chain("audit"), "audit chain invalid; abort rotation"
with store.connect() as db:
    state = db.execute("SELECT setup_state,totp_secret_enc FROM owner_auth_state WHERE id='root'").fetchone()
assert state and state["setup_state"] == "active" and state["totp_secret_enc"], "owner TOTP is not active; abort"
backup = path.with_name(path.name + ".pre-master-rotation.sqlite3")
if backup.exists():
    raise SystemExit(f"Refusing to overwrite existing backup: {backup}")
src = sqlite3.connect(str(path))
dst = sqlite3.connect(str(backup))
try:
    src.backup(dst)
    result = dst.execute("PRAGMA integrity_check").fetchone()[0]
    assert result == "ok", result
finally:
    dst.close(); src.close()
os.chmod(backup, 0o600)
print(f"Verified chains and SQLite backup: {backup}")
PY
```

Keep this database backup and the old key in separate protected storage. Do not proceed if checks fail.

### 2. Generate and stage the new key
Generate 32 random bytes and encode base64url without padding, using a trusted local terminal:

```sh
NEW_GATEWAY_MASTER_KEY="$(python3 -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))')"
```

Immediately add the value as a **staged version** in the external secret manager, verify it was stored, and keep it retrievable in the trusted operator session. Do not yet switch the running service's configured `GATEWAY_MASTER_KEY` from old to new. Never echo the variable, put it in a command argument, or save it in a file in the repository.

### 3. Rotate, update external environment, restart—in this order
1. While the service still runs with the old key configured, sign into `http://localhost:8080/admin`, paste the staged new value into **Master-secret rotation**, and confirm the passkey step-up. A success response means the SQLite TOTP seed has been rewrapped and the running process now holds the new key. If the response is ambiguous, stop and follow the crash/rollback guidance below; do not blindly repeat.
2. Immediately change the service manager's `GATEWAY_MASTER_KEY` reference to that exact staged new version. Do not restart until this external update is confirmed.
3. Restart the service. Check `/readyz`, confirm production readiness and both chains, then perform a fresh passkey + TOTP login. Do not return to service until all checks pass.

### Crash window and rollback
The database rewrap is transactional: a crash before commit leaves the old ciphertext/key; a crash after commit leaves new ciphertext and requires the new key. The environment is not changed by the app. Thus, after a crash between successful rotate and external-environment update, restarting with the old configured key will fail production readiness and owner TOTP decryption; inference remains unavailable. Set the service environment to the already-staged new key, restart, and verify readiness/login. Do not try the old key against the rotated database or run production with readiness failing.

If the new key cannot start the service, stop it and preserve the current database before attempting recovery. First verify the staged key/version was copied correctly. If it is irretrievable or the DB is damaged, restore the pre-rotation SQLite backup **and** the old external key as a coordinated restore; this discards all DB changes made after the backup, so explicitly assess/audit that loss and keep the failed post-rotation DB copy. Re-verify both chains and owner login. Never restore only the old key against the rotated database or only the database without its matching key.

### Disposable-instance rotation test evidence
Run the focused protocol test suite on a disposable temporary SQLite database:

```sh
.venv/bin/python -m unittest discover -s tests/security -p test_webauthn_virtual_authenticator.py -v
```

`test_master_secret_rotation_rewraps_and_new_key_totp_login_after_restart` enrolls a virtual passkey/TOTP in a temporary DB, rotates from a disposable old key to a distinct new key, opens the DB in a separate Python process to prove new-key readiness succeeds and old-key readiness fails, then creates a fresh authenticator with the new key and completes WebAuthn + TOTP login. This exercises the persisted key/DB boundary without touching production state. Keep the test result with the change evidence.

## Credential revocation and recovery
Individual and all tenant API keys can be revoked from the owner UI/API only with fresh action-bound passkey step-up. Revocation is audited and takes effect immediately for new inference requests. Tenant deletion soft-deactivates and preserves historical ledger/audit. Audit disable/pause is prohibited. Recovery codes are single-use hashes at rest; recovery clears old passkeys/sessions and requires full re-enrollment.

## Incident response
Stop the process, preserve a copy of the database, verify audit/ledger chains, and investigate host/provider logs without collecting prompts. Do not disable audit. If the owner recovery flow is used, all old sessions and passkeys are revoked. If a chain mismatch occurs, fail closed and do not continue writes.

## Limitations
Live Ollama has not yet been verified on target hardware. The explicit CI browser E2E step passed in run `50124905898` (job `test`); its GitHub check annotation confirms `PASS: tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke (1 collected, 1 run, 0 skipped)`. The raw log archive API returned EOF, but the exact pass proof is retrievable in the annotation. Chromium installation or unittest discovery alone is not evidence. No paid providers, streaming, wallet billing, USB image, audit export/signing, or multi-node mode. Audit disable/pause is deliberately prohibited. Do not treat this M0 development slice as production approved.
