# API (M0 development slice)

Base inference URL defaults to `http://127.0.0.1:8080`; the owner browser UI uses `http://localhost:8080/admin` for WebAuthn. All server binds are loopback-only. There is no CORS allowance. Tenant endpoints require `Authorization: Bearer <tenant-api-key>`; API keys use `gw_<key-id>.<secret>` format, are returned once, hashed at rest, and revocable by the owner.

## Inference
- `POST /v1/chat/completions`: supported fields are `model`, text `messages`, `max_tokens`, and `temperature`; streaming, tools, and multimodal inputs are rejected. Returns completion, model-reported/fallback usage, and `gateway` provenance (`provider`, `model`, `cache_hit`, `request_id`, `estimated_cost_usd`).
- `GET /v1/models`: returns the configured local Ollama model.
- `GET /v1/usage`: reads only the authenticated tenant's last 100 ledger entries.
- `GET /healthz`, `GET /readyz`: liveness and storage/hash-chain readiness.

Response headers include `X-Request-Id`, `X-Gateway-Provider`, `X-Gateway-Model`, and `X-Gateway-Cache`. Local owner cost is zero. Request bodies are not logged or stored.

## Owner WebAuthn/TOTP API
Browser-facing auth endpoints require a loopback peer, exact configured `Origin`, and matching `Host`; default origin is `http://localhost:<port>`. Credential JSON uses the WebAuthn JSON/base64url format handled by py_webauthn.

- `POST /admin/api/auth/register/options` with `{bootstrap_code, owner_name}` or a recovery enrollment ticket in `bootstrap_code` returns a one-use WebAuthn registration challenge.
- `POST /admin/api/auth/register/verify` with `{challenge_id, credential}` verifies origin/RP/challenge/user-verification and returns `totp_secret` and `otpauth_uri` once.
- `POST /admin/api/auth/totp/confirm` with `{totp_enrollment_token,code}` confirms TOTP and returns one single-use recovery code once. The enrollment token is short-lived, bound to the pending setup, and stored only as a hash.
- `POST /admin/api/auth/login/options`, `/login/verify` `{challenge_id,credential}`, then `/login/totp` `{pending_totp,code}` implement passkey then TOTP. Successful login returns a 15-minute bearer session.
- `POST /admin/api/auth/recover` `{recovery_code}` invalidates prior passkeys/sessions and returns a 10-minute one-time re-enrollment ticket.
- `POST /admin/api/auth/step-up/options` `{action}` and `/step-up/verify` `{challenge_id,credential}` require an owner session and issue an action-bound single-use step-up token valid for 90 seconds.
- `POST /admin/api/auth/logout` revokes the current owner session.

TOTP secrets are AES-GCM encrypted at rest using the owner-held `GATEWAY_MASTER_KEY`. Recovery code hashes are stored; raw codes are not. The localhost UI stores the session only in tab memory.

## Destructive key operations
- `POST /admin/api/keys/{key_id}/revoke` requires an owner session plus `X-Owner-Step-Up` token bound to `key.revoke`.
- `POST /admin/api/keys/revoke-all` requires step-up bound to `key.revoke_all`.

Both actions audit and take effect immediately. The development-only `ADMIN_DEV_BEARER` cannot call destructive endpoints.

- `POST /admin/api/tenants/{tenant_id}/delete` requires `tenant.delete` step-up. This deactivates the tenant, revokes its keys, releases outstanding reservations, and preserves ledger/audit history. The OWNER tenant cannot be deleted.
- `POST /admin/api/tenants/{tenant_id}/spend-cap` with `{daily_token_limit}` requires `spend_cap.change` step-up. Limits are integer token counts from 1 to 10,000,000; OWNER is protected.
- `POST /admin/api/security/master-secret/rotate` with `{new_master_key}` requires `master_secret.rotate` step-up. Generate and store a distinct 32-byte base64url key in the operator's external secret manager *before* submitting it. The endpoint transactionally rewraps TOTP ciphertext and updates only the running process; update the service manager's secret before restart and verify readiness afterward. The submitted key is never returned or logged.
- `POST /admin/api/security/audit/disable` requires `audit.disable` step-up but is always prohibited. It records a denial and returns 403; audit pause/disable is intentionally unsupported.

Each successful tenant mutation is audited. A matching step-up token is single-use and bound to that exact route action; invalid parameters are rejected before the token is consumed.

## Development bootstrap and production
`python -m apps.api.gateway.cli init` is local CLI-only, creates exactly one OWNER and one FREE tenant, prints their keys and one owner-enrollment code once. Older dev databases can use local CLI `owner-bootstrap` once. `ADMIN_DEV_BEARER` is accepted only in development. `GATEWAY_MODE=production` refuses the dev bearer and requires active passkey/TOTP state plus working master-key decryption.

## Errors
OpenAI-style errors use `{"error":{"message":"...","type":"...","code":"..."}}`. Authentication failures are 401, quota exhaustion is 429, invalid input is 400, local provider unavailability is 503. Auth ceremony responses do not reveal credentials or stored secrets.
