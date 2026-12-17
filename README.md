# GATEWAY

Local-first, single-host AI gateway foundation. PR #1 is an **M0 development slice**, not a completed gate. It supports local Ollama, tenant API keys, daily token reservations, hash-chained usage/audit records, and a loopback-only bootstrap admin API. It does **not** yet implement passkey + TOTP + recovery + destructive-action step-up. The `ADMIN_DEV_BEARER` is development-only; startup refuses `GATEWAY_MODE=production`. Never expose this slice or treat it as production-ready.

## Quickstart

```sh
export ADMIN_DEV_BEARER="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
python3 -m apps.api.gateway.cli init --db ./state/gateway.sqlite3
python3 -m apps.api.gateway.server
```

Then call `make test`. See [API](docs/api.md), [runbook](docs/runbook.md), [threat model](docs/threat-model.md), and [.gateway/STATE.md](.gateway/STATE.md).
