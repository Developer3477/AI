# API (M0)

Base URL defaults to `http://127.0.0.1:8080`. Tenant endpoints require `Authorization: Bearer <tenant-api-key>`. Keys are emitted once by bootstrap and cannot be read back.

## `POST /v1/chat/completions`
OpenAI-compatible subset: `model` (optional; defaults to `local`), `messages` (required), `max_tokens` (optional, default 256, bounded by configured request limit), and `temperature` (optional). Returns a non-streaming completion with `usage` and `gateway` provenance (`provider`, `model`, `cache_hit`, `request_id`, `estimated_cost_usd`). Local owner cost is zero. Prompt bodies are not logged or stored. Unsupported options are rejected rather than silently ignored.

Response headers include `X-Request-Id`, `X-Gateway-Provider`, `X-Gateway-Model`, and `X-Gateway-Cache`.

## `GET /v1/models`
Lists the single configured local model, if configured.

## Health
`GET /healthz` is process liveness; `GET /readyz` verifies storage availability and both hash chains. Neither reveals secrets.

## Admin
`GET /admin/api/tenants` and `POST /admin/api/tenants` require `Authorization: Bearer $ADMIN_DEV_BEARER` and a loopback peer. This bearer is development-only; production mode is refused. Create payload accepts a display name and daily token limit. The response returns a new API key once. The bootstrapped owner is seeded as the sole owner tenant; one FREE tenant is seeded at initialization. Admin auth is not passkey + TOTP. Tenant API-key revoke/rotation is not implemented in this slice; do not rely on these credentials for production.

## Errors
Errors use `{"error":{"message":"...","type":"...","code":"..."}}`. Authentication failures are 401, quota exhaustion is 429, invalid input is 400, and local provider unavailability is 503. Request IDs are returned on all API responses.
