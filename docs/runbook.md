# Runbook (development M0)

## Requirements and start
Python 3.11+. Ollama is optional for startup and required to answer inference requests. For development only, set a strong `ADMIN_DEV_BEARER`; never put it in Git or chat. `GATEWAY_MODE=production` is refused by both the CLI server entry point and server factory until owner WebAuthn + TOTP auth is implemented. This slice is not a production deployment.

1. `python3 -m apps.api.gateway.cli init --db ./state/gateway.sqlite3`
2. Copy the one-time owner and free-tenant API keys into the intended local secret store; bootstrap writes them to stdout once.
3. Start local inference with Ollama and pull a model appropriate for the host; set `GATEWAY_OLLAMA_MODEL` to its exact local name.
4. `python3 -m apps.api.gateway.server`
5. `make test`

The HTTP server binds to loopback by default. Do not expose it to a network. Admin endpoints are not production-safe until WebAuthn/passkey and TOTP are implemented.

## State, backup, restore
State is the SQLite DB under `./state`, not the application payload. Stop the process and copy the DB plus SQLite WAL/SHM files (or use SQLite's online backup API before it is added). Restrict state directory permissions to the service owner. Restore by placing the backup at the configured DB path and running tests/chain verification before serving.

## Credential rotation
API keys are only returned at creation and stored as SHA-256 digests. Current M0 has no rotation/revocation endpoint; recreate a tenant only after a planned database backup and migration. Do not revoke an owner key until the next secure owner credential path exists.

## Incident response
Stop the process, preserve a copy of the database, verify audit/ledger chains, rotate owner environment token out-of-band, and investigate host/provider logs without collecting prompts. For any chain mismatch, do not continue writes.

## Limitations
No streaming, billing, remote providers, paid egress, passkey/TOTP, or USB image exists in M0. Do not treat this development runbook as production approval.
