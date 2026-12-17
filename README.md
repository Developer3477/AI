# GATEWAY

PR #1 is an **M0 development slice** and remains gated. It must not start M1, enable paid providers, or be marked complete until owner WebAuthn/passkey + TOTP + recovery + destructive-action step-up, live Ollama, CI, and all gate checks pass. The only inference adapter is local Ollama.

## Development quickstart

```sh
make install
export ADMIN_DEV_BEARER="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"  # dev only
export GATEWAY_MASTER_KEY="$(python3 -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))')"
make init  # prints tenant keys and one-time owner enrollment code; save securely
make start # binds loopback; open http://localhost:8080/admin
```

Never set `ADMIN_DEV_BEARER` in production. `GATEWAY_MODE=production` refuses it and requires an enrolled owner credential plus `GATEWAY_MASTER_KEY`. Do not put credentials or recovery codes in Git or chat.

Run `make test`. See [API](docs/api.md), [runbook](docs/runbook.md), [threat model](docs/threat-model.md), [invariant matrix](docs/invariant-matrix.md), and [.gateway/STATE.md](.gateway/STATE.md).
