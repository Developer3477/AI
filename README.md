# GATEWAY

Local-first, single-host AI gateway foundation. M0 is development-only: it supports a local Ollama connector, tenant API keys, daily token reservations, hash-chained usage/audit records, and a loopback-only bootstrap admin API. It does **not** yet implement passkey + TOTP and is not production-ready.

## Quickstart

```sh
export GATEWAY_OWNER_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
python3 -m apps.api.gateway.cli init --db ./state/gateway.sqlite3
python3 -m apps.api.gateway.server
```

Then call `make test`. See [API](docs/api.md), [runbook](docs/runbook.md), [threat model](docs/threat-model.md), and [.gateway/STATE.md](.gateway/STATE.md).
