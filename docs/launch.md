# GATEWAY launch guide (M0, development-only)

This guide launches the current single-host GATEWAY from a GitHub clone. It does not grant production approval. Keep PR #1 OPEN + DRAFT, keep M0 open until target-host and owner-only evidence passes, and do not enable paid providers or begin M1 without owner approval.

## Prerequisites

- Python 3.11.
- Git; GNU Make on Linux/macOS (not needed on Windows PowerShell).
- A local Ollama service and the configured model for actual inference. The default model is `qwen2.5:0.5b`; ensure it is installed locally, for example with `ollama pull qwen2.5:0.5b`.
- For full browser tests: test dependencies and Playwright Chromium. Runtime-only users do not need test dependencies.
- A private local terminal for one-time bootstrap output and an owner-controlled secret store for `GATEWAY_MASTER_KEY`. Never commit or send keys, enrollment/recovery codes, TOTP values, database contents, or real prompts.

The gateway listens only on loopback. The model provider also must be configured to a loopback HTTP root endpoint. This M0 guide is for a local development host, not a public service.

## Clone the GitHub repository

PR #1 is intentionally unmerged. To run the reviewed application version while it remains a draft, clone its current branch:

```sh
git clone --branch arena/9f209aff-ai https://github.com/Developer3477/AI.git
cd AI
```

After an owner-approved merge, use the repository's default branch instead:

```sh
git clone https://github.com/Developer3477/AI.git
cd AI
```

The commands below start from the repository root. The M2 clean-clone CI smoke is planned but is not yet part of the workflow; this guide does not claim that a clean-clone startup has already been proven by CI.

## Configuration reference

The server reads process environment variables directly; it does not load `.env` files. Current names and defaults:

| Variable | Default | Purpose / constraints |
|---|---|---|
| `GATEWAY_MODE` | `development` | `development` allows the explicitly configured development bearer; `production`/`prod` refuses it and requires enrolled WebAuthn/TOTP plus usable master-key decryption. |
| `ADMIN_DEV_BEARER` | empty | Required for development startup. Generate a fresh high-entropy value; development-only and cannot authorize destructive actions. Must be unset in production. |
| `GATEWAY_MASTER_KEY` | empty | Operator-held base64url key representing 32 random bytes; needed to encrypt/decrypt TOTP seed and required for production readiness. Never log or commit it. |
| `GATEWAY_DB` | `./state/gateway.sqlite3` | SQLite database path; initialization creates parent directories. Keep state out of Git and restrict host permissions. |
| `GATEWAY_HOST` | `127.0.0.1` | Bind address; only loopback values are accepted. |
| `GATEWAY_PORT` | `8080` | HTTP listen port. |
| `GATEWAY_ORIGIN` | `http://localhost:<actual-port>` | Exact browser auth Origin; must agree with localhost Host and loopback peer. |
| `GATEWAY_RP_ID` | `localhost` | WebAuthn relying-party ID for the local UI. |
| `GATEWAY_OLLAMA_URL` | `http://127.0.0.1:11434` | Root HTTP loopback endpoint only; credentials, path, query, fragment, HTTPS, remote host, and redirects are rejected. |
| `GATEWAY_OLLAMA_MODEL` | `qwen2.5:0.5b` | One configured local model used by the adapter and `/v1/models`. |
| `GATEWAY_MAX_REQUEST_BYTES` | `1048576` | Maximum accepted JSON request size (1 MiB). |
| `GATEWAY_MAX_OUTPUT_TOKENS` | `2048` | Maximum requested output tokens per inference request. |

Use the project's pinned requirements files; do not install floating versions as a substitute for the pins.

## Linux/macOS: install, initialize, and run

From the cloned repository root:

```sh
make install
export GATEWAY_MASTER_KEY="$(python3 -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))')"
export ADMIN_DEV_BEARER="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"  # development only
make init
make start
```

`make init` initializes `./state/gateway.sqlite3` and prints the OWNER/FREE tenant API keys and one-time owner enrollment code. Keep the output in a protected local/offline location; the application will not display those raw credentials again. Do not paste terminal output in chat or a pull request. `make start` serves the loopback application at `http://127.0.0.1:8080`; open `http://localhost:8080/admin` in the local browser.

Before a real completion, ensure Ollama is running and the configured model exists. If using a different installed model, set `GATEWAY_OLLAMA_MODEL` before starting GATEWAY. Set `GATEWAY_OLLAMA_URL` only to the Ollama loopback root.

Check liveness and readiness in another terminal:

```sh
curl --fail http://127.0.0.1:8080/healthz
curl --fail http://127.0.0.1:8080/readyz
```

Readiness checks local storage and the audit/ledger hash chains; it does not prove that Ollama can complete inference. Owner enrollment is performed through the localhost UI using the one-time code. Recovery code must be stored offline and off the gateway host.

## Windows PowerShell: install, initialize, and run

From the cloned repository root (no `make` required):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r apps/api/gateway/requirements.txt
$env:GATEWAY_MASTER_KEY = (& .\.venv\Scripts\python.exe -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='))")
$env:ADMIN_DEV_BEARER = (& .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))")  # development only
.\.venv\Scripts\python.exe -m apps.api.gateway.cli init --db .\state\gateway.sqlite3
.\.venv\Scripts\python.exe -m apps.api.gateway.server
```

Protect the one-time CLI output exactly as on Unix. Open `http://localhost:8080/admin`. In a second PowerShell window, with the same host/port:

```powershell
Invoke-RestMethod http://127.0.0.1:8080/healthz
Invoke-RestMethod http://127.0.0.1:8080/readyz
```

Stop the foreground server with Ctrl+C. Do not expose the development bearer or database outside the local machine.

## Inference request example

After initialization, set `TENANT_API_KEY` from the protected one-time credential storage in the client environment; do not paste the raw value into shell history or source control. With Ollama available, the client can send a supported text-only request:

```sh
curl --fail-with-body http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer ${TENANT_API_KEY}" \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen2.5:0.5b","messages":[{"role":"user","content":"Reply with a short greeting."}],"max_tokens":64,"temperature":0.2}'
```

The endpoint returns completion text, usage, and provider/model/request provenance. Prompt bodies are not stored or logged. `stream`, tools, multimodal messages, unsupported model names, and unknown request fields are rejected in M0.

## Tests

### Linux/macOS

```sh
make install-test
.venv/bin/python -m playwright install chromium
.venv/bin/python scripts/run_browser_e2e.py tests/security/test_owner_auth_playwright.py::OwnerAuthBrowserE2E::test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke
.venv/bin/python scripts/run_tests.py
python3 -m compileall -q apps tests scripts
git diff --check
python3 scripts/secret_scan.py
.venv/bin/python -m pip install --disable-pip-version-check pip-audit==2.9.0
.venv/bin/pip-audit -r apps/api/gateway/requirements.txt -r apps/api/gateway/requirements-test.txt
```

The full entry point enables the browser E2E, verifies exactly one target test is collected, and returns failure on a skip, missing test, failure, or error. `make test` is unit discovery only and may skip the opt-in browser case; it is not the no-skip gate.

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r apps/api/gateway/requirements.txt -r apps/api/gateway/requirements-test.txt
.\.venv\Scripts\python.exe -m playwright install chromium
$env:GATEWAY_E2E = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\run_tests.py
```

The Windows CI job runs the exact discovery command and the no-skip entrypoint, captures both complete outputs, and emits redacted failure annotations. Do not declare Windows browser pass from Linux results; use the Windows job's successful no-skip entrypoint and annotation.

## CI and launch-proof status

The active workflow is `.github/workflows/ci.yml`; `docs/ci/github-actions.yml` is documentation only. On Linux the active CI installs pinned test dependencies and Chromium, runs the explicit browser test, runs the full no-skip entrypoint, compiles Python, checks whitespace, scans high-confidence secret patterns, and audits pinned dependencies. Its separate Windows job installs dependencies and Chromium, runs unittest discovery plus the no-skip entrypoint, and uploads both outputs. The workflow does not require live Ollama or production credentials; tests use local/fake provider fixtures where applicable.

The latest recorded successful PR CI evidence before this documentation-only milestone is run `51158086008` on commit `9ccff33`: both Linux `test` and Windows `windows-portability` passed; Linux browser annotation was 1 collected / 1 run / 0 skipped, and both Windows invocations reported 53 tests and `OK`. The Windows log artifact uploaded, but GitHub's blob redirect returned EOF; the test summaries were available from check annotations. These earlier results verify the app/test workflow at that commit, not these newly authored documents or a clean independent clone.

**Not yet proven:** CI does not yet create an independent fresh clone, run the launch guide's initialization/startup sequence, and query readiness. The M2 plan adds a disposable clean-clone smoke command and CI acceptance step. The owner/target-host live Ollama verifier, real owner passkey/TOTP/recovery procedure, external secret-store rotation/restart, and branch protection remain separate M0 gate items. A successful CI run is not production approval.
