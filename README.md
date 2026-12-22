# GATEWAY

PR #1 is an **M0 development slice** and remains gated. It must not start M1, enable paid providers, or be marked complete until owner WebAuthn/passkey + TOTP + recovery + destructive-action step-up, live Ollama, CI, and all gate checks pass. The only inference adapter is local Ollama.

## Development quickstart

Unix (Linux/macOS):

```sh
make install
export ADMIN_DEV_BEARER="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"  # dev only
export GATEWAY_MASTER_KEY="$(python3 -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))')"
make init  # prints tenant keys and one-time owner enrollment code; save securely
make start # binds loopback; open http://localhost:8080/admin
```

Windows PowerShell (no `make` required):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r apps/api/gateway/requirements.txt
$env:ADMIN_DEV_BEARER = (& .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))")  # dev only
$env:GATEWAY_MASTER_KEY = (& .\.venv\Scripts\python.exe -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='))")
.\.venv\Scripts\python.exe -m apps.api.gateway.cli init --db .\state\gateway.sqlite3  # save printed credentials securely
.\.venv\Scripts\python.exe -m apps.api.gateway.server
```

Never set `ADMIN_DEV_BEARER` in production. `GATEWAY_MODE=production` refuses it and requires an enrolled owner credential plus `GATEWAY_MASTER_KEY`. Do not put credentials or recovery codes in Git or chat.

Run the full suite with no skips using `.venv/bin/python scripts/run_tests.py` on Linux/macOS or `.venv\Scripts\python.exe scripts\run_tests.py` in PowerShell on Windows. This entrypoint requires the explicit Playwright browser E2E to collect and pass; install test dependencies and Chromium first (see [runbook](docs/runbook.md)). `make test` remains available for unit-only local runs but is not gate evidence if it skips the browser test.

See [API](docs/api.md), [runbook](docs/runbook.md), [threat model](docs/threat-model.md), [invariant matrix](docs/invariant-matrix.md), and [.gateway/STATE.md](.gateway/STATE.md).
