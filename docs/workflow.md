# GATEWAY end-to-end workflow (M0)

This describes the behavior implemented by the current M0 single-host slice. It is not a claim that the remaining owner/target-host gates are complete. Only loopback service access and the local Ollama adapter are in scope; no paid provider, remote provider routing, cache, or public bind is part of M0.

## 1. Request path: client → gateway → local provider → response

```text
OpenAI-compatible client
  │ Authorization: Bearer <tenant API key>
  ▼
Loopback HTTP gateway
  ├─ validate request size, JSON shape, supported model/options, and text messages
  ├─ hash/check tenant key; require active tenant and non-revoked key
  ├─ append authentication attempt to audit chain (fail closed if audit is unavailable)
  ├─ estimate input + requested output tokens and atomically reserve daily quota
  ├─ send only validated chat messages to configured loopback Ollama endpoint
  ├─ settle reservation using provider token counts or documented fallbacks
  ├─ append usage/provenance to ledger and operation evidence to audit chain
  ▼
OpenAI-shaped completion + usage + gateway provenance headers/fields
```

1. The client sends `POST /v1/chat/completions` with an `Authorization: Bearer gw_<key-id>.<secret>` credential and supported JSON fields: `model`, text-only `messages`, optional `max_tokens`, and optional `temperature`.
2. The HTTP handler parses the route and body, enforces the configured request-byte limit, validates supported roles/content/model/ranges, and rejects streaming, tools, multimodal input, and unknown fields. Bodies, prompts, credentials, and model outputs are not included in request logs or persisted as chat history.
3. The gateway hashes the presented API key, checks that its key is not revoked and its tenant is active, then appends an accepted/denied inference-auth event. If it cannot safely record that audit event, the request is denied.
4. The gateway computes a conservative reservation from UTF-8 message bytes plus fixed chat overhead and requested output allowance. SQLite `BEGIN IMMEDIATE`-style updates serialize the daily-cap check/reservation so concurrent calls cannot all spend the same remaining allowance. If the cap would be exceeded, the gateway audits the denial and returns HTTP 429 before provider invocation.
5. Only after admission, the gateway calls the configured `OllamaProvider` at a root HTTP loopback URL. Redirects are refused. A tenant cannot select an arbitrary provider URL. M0 accepts only the configured local model or the local alias.
6. On a valid provider response, GATEWAY uses model-reported token counts when nonzero; otherwise it applies the documented fallback estimates. It settles the reservation and writes a hash-chained usage/provenance ledger entry. Local provider and billed costs are represented as zero, not as a claim about general model cost.
7. A provider or settlement failure releases the reservation, records a reason-only audit event, and returns HTTP 503. It does not return success without settlement.
8. A success response includes an OpenAI-compatible `choices` and `usage`, a `gateway` provenance object, and `X-Request-Id`, `X-Gateway-Provider`, `X-Gateway-Model`, and `X-Gateway-Cache` headers. M0 reports Ollama and cache miss; caching is not implemented.

`GET /v1/models` exposes the single configured local model; `GET /v1/usage` returns only the authenticated tenant's recent usage; `/healthz` is liveness and `/readyz` checks storage plus audit/ledger chain integrity. Owner-only UI/API routes do not authorize inference, and tenant inference keys do not authorize owner administration.

## 2. Owner enrollment, login, and step-up

### First enrollment

1. A local operator runs the CLI initialization once. It creates one OWNER tenant, one demo FREE tenant, their API keys, a one-use owner bootstrap code, initial SQLite schema, and bootstrap audit history. The CLI displays credentials once; the operator stores them outside the repository and does not send them to chat.
2. In development only, the gateway requires `ADMIN_DEV_BEARER` to enable owner-console administrative API access; the operator also configures a random `GATEWAY_MASTER_KEY` so owner TOTP material can be encrypted. The development bearer is not an owner identity and cannot invoke destructive actions.
3. The owner visits `http://localhost:<port>/admin` locally. Browser ceremony posts require a loopback peer, the exact configured `Origin`, and matching `Host`.
4. The bootstrap code starts WebAuthn registration. The server issues a one-use, expiring challenge; verifies the browser credential against challenge, RP ID, origin, signature, and user verification; and stores the public credential, never private authenticator material.
5. After successful passkey registration, the server generates a TOTP seed and returns it/its `otpauth` URI once. The seed is AES-GCM encrypted at rest under the operator-held 32-byte master key. Confirmation requires the current valid code and a short-lived, one-use enrollment token. TOTP replay counters are enforced.
6. Successful TOTP confirmation issues one recovery code once. Only its digest is stored. The owner records it offline and off the gateway host; recovery values are never sent to chat or committed.

### Routine login

1. The browser requests a WebAuthn login challenge and completes a passkey assertion with required user verification.
2. The server consumes the challenge and issues a short-lived pending-TOTP token, not an authenticated session.
3. The owner enters the current TOTP code. A valid, non-replayed code consumes the pending login and creates a 15-minute owner session. The UI keeps the session token in the current browser tab's memory.
4. Logout revokes that session. Recovery with the one-time code invalidates prior passkeys/sessions and grants a short-lived re-enrollment ticket; a full passkey/TOTP setup must then be completed.

### Destructive action step-up

Before key revocation, revoke-all, tenant deactivation, spend-cap change, master-key rotation, or the prohibited audit-disable attempt, the browser requests a step-up challenge naming the exact operation. The owner completes a fresh passkey assertion tied to the active session and requested action. The server returns a one-use token valid for 90 seconds. The mutation endpoint checks the same session, exact action, expiry, and unused status before consuming the token. A dev bearer alone cannot satisfy this step-up. Invalid input is rejected before consuming the step-up token; the audit-disable operation is always denied and the denial is audited.

## 3. Key issue, authentication, and revocation

- Initialization creates one owner and one FREE demo tenant; the raw API credentials are printed once. API secrets are high-entropy and formatted `gw_<key-id>.<secret>`. Only a digest is persisted, and subsequent API reads do not reveal raw keys.
- The owner creates additional tenants using the authenticated owner console/API; a new tenant key is returned once. Current creation and spend-cap limits are bounded integer token counts.
- Each inference request checks both the digest/key revocation flag and active tenant status. Revocation is enforced on the next request, not delayed until a periodic cleanup.
- Individual key revoke requires `key.revoke` step-up; revoke-all requires `key.revoke_all` step-up. Both operations audit their action and immediately mark keys unusable. The development bearer cannot perform them.

## 4. Spend caps, reservations, and usage ledger

- Every tenant (except protected OWNER-tier control) has a daily token cap. Cap values must be integers from 1 through 10,000,000.
- Before inference, the gateway estimates requested consumption and atomically reserves it. A quota rejection is audited and returns 429 without contacting Ollama.
- On provider success, actual reported input/output tokens replace the reservation in a ledger settlement, with fallback counts only when the provider omits counts. The ledger stores provider/model, usage, request id, costs, cache status, timestamp, and hash-chain links; it does not store request text.
- On provider or settlement failure, the open reservation is released and an audit reason is recorded. Reservations also have expiry so stale work can be reclaimed. History is retained when a tenant is deactivated.
- A spend-cap update requires fresh `spend_cap.change` step-up and is audited. The new bound is applied to later admissions; already admitted requests are represented by their reservations and settlements.
- These controls are usage safeguards for the local M0 implementation, not billing guarantees. No paid provider is configured.

## 5. Tenant creation and deactivation

1. An authenticated owner creates a tenant with a name and bounded daily cap. The server creates a new API key and displays its secret once.
2. The owner may change the cap only after a matching step-up; the change is validated and audited.
3. Tenant delete is intentionally a soft deactivation, not erasure. A fresh `tenant.delete` step-up is required. The operation marks the tenant inactive, revokes all its keys, releases outstanding reservations, and preserves ledger/audit history. The sole OWNER-tier tenant cannot be deleted.
4. Inactive tenants and revoked keys cannot authenticate new inference requests. History remains available for audit/usage integrity; no claim of data erasure is made.

## 6. Master-secret rotation

The rotation endpoint changes encryption of the owner TOTP seed; it does not change API keys or update the operating system/service-manager environment. Use the full [rotation runbook](runbook.md#master-secret-rotation-runbook) with a maintenance window and protected backups.

1. Confirm the current external key is recoverable; verify ledger/audit chains and active owner state; create and verify an online SQLite backup.
2. Generate a distinct random 32-byte key encoded as unpadded base64url, stage it securely in the external secret manager, and do not print or commit it.
3. While the server still uses the old configured key, owner signs in and performs fresh `master_secret.rotate` passkey step-up. The endpoint transactionally rewraps the encrypted TOTP seed and switches the running process's in-memory key after commit. It does not return or log the submitted key.
4. Immediately update the service manager's `GATEWAY_MASTER_KEY` to that same staged key. Do not restart before that external update is confirmed.
5. Restart and check `/readyz`, production startup readiness, chain integrity, and a fresh passkey + TOTP login.
6. A crash before DB commit leaves the old key/database pairing; a crash after commit requires the new key. If the new value is lost or database is damaged, recover only as a coordinated pair: restore the pre-rotation database backup and its matching old key, after assessing data loss. Never pair the old key with the rotated database.

The disposable rotation test proves database/key behavior across a subprocess restart; it does not prove an installed service's secret-manager update procedure. That operational check remains an M0 gate.

## 7. Configuration and launch

1. Install Python 3.11 and the pinned runtime requirements; install Ollama and the configured local model for inference.
2. Clone the repository or the currently reviewed PR branch. From the root, use `make install` on Unix or create `.venv` and pip-install the runtime requirements on Windows PowerShell.
3. Configure loopback bind, database location, provider URL/model, master key, and development-only bearer as appropriate. Environment variables are read directly by the process; the app does not parse `.env` files.
4. Run `make init` (Unix) or `python -m apps.api.gateway.cli init --db ...` to generate fresh local state and one-time keys. Protect the terminal output.
5. Run `make start` or `python -m apps.api.gateway.server`, then use the localhost owner UI and local API. The server refuses non-loopback binds.
6. Run tests with test dependencies and Chromium installed. `scripts/run_tests.py` is the full no-skip command; CI runs it on Linux and Windows, with explicit Linux browser E2E and Windows browser E2E inside the full entrypoint.
7. Current CI checks an Actions checkout, dependencies, browser, tests, compilation, whitespace, secret patterns, and dependency audit. It does **not yet** run the planned fresh-independent-clone startup smoke; that proof is assigned to M2. See [launch guide](launch.md) for exact commands and limitations.

## 8. Explicit M0 exclusions

No remote or paid-provider adapters, public/remote admin bind, cache, multi-node deployment, streaming, tools, multimodal input, real billing, external audit anchoring, production approval, or automatic external secret-manager mutation is implemented in M0. M1 routing/cache and M2 clone-launch work remain separate approval-gated milestones.
