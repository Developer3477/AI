# Invariant-to-test matrix

## Implemented and tested in the M0 development slice

| Invariant | Test / evidence | Status |
|---|---|---|
| Tenant inference needs a valid credential; own-usage scope only | `test_auth_and_tenant_scope` | Pass |
| Tenant credentials cannot administer; owner bootstrap credential required | `test_admin_requires_owner_secret` | Pass (dev auth only) |
| Admin rejects non-loopback peer and default server bind is loopback | `test_admin_rejects_remote_peer`; `test_server_refuses_non_loopback_bind`; `test_default_bind_is_loopback` | Pass |
| Quota reservation is atomic before provider call and aggregate stays under the daily cap in a concurrent HTTP burst | `test_quota_reservation_is_atomic`; `test_parallel_http_requests_cannot_exceed_daily_cap` | Pass (fake local provider) |
| Provider failures release reservation and return safe error | `test_provider_failure_releases_reservation` | Pass |
| Ledger chain tampering is detected | `test_ledger_chain_detects_tampering` | Pass |
| Audit chain tampering is detected and further append blocked | `test_audit_chain_detects_tampering` | Pass |
| API keys are never persisted as plaintext | `test_api_key_is_not_persisted` | Pass |
| Prompt text is neither persisted nor emitted in the captured HTTP log output | `test_prompt_not_persisted` | Pass |
| Admin mutations and authentication attempts are audited | `test_admin_create_audited`; audit chain checks | Pass |
| Provider URL rejects non-loopback and redirects | `test_remote_provider_endpoint_is_rejected`; `test_provider_redirect_is_not_followed` | Pass |
| Local provider outage cannot fabricate a completion | `test_provider_failure_releases_reservation` | Pass |
| Provenance and cost metadata returned for local requests | `test_local_chat_settles_provenance_and_usage` | Pass (fake provider; live Ollama unverified) |
| Production mode refuses development bearer; no wildcard CORS | `test_production_mode_refuses_dev_bearer_server`; `test_no_wildcard_cors_headers` | Pass |

## Not yet implemented (not production-safe)

| Invariant | Required verification | Status |
|---|---|---|
| Passkey/WebAuthn + TOTP for the sole owner; recovery path | Enrollment, signature/origin/RP validation, TOTP replay defense, recovery and step-up integration tests | Blocked |
| Fresh passkey step-up for destructive actions | Re-auth/nonce expiry/replay and destructive-route denial tests | Blocked |
| API-key revocation; short-lived scoped tenant/admin capabilities | No revoke endpoint or capability-token implementation; destructive key changes must wait for passkey step-up | Not implemented |
| External paid call has reservation and hard spend cap | No paid connectors in M0; M1/M3 gated tests required | Not applicable in M0 |
| BYOK encryption, free global cap, wallet and owner/user cost separation | M3 tests required | Not applicable in M0 |
| Cross-tenant cache/vector isolation and poison resistance | No cache/RAG in M0; M1/M2 tests required | Not applicable in M0 |
| Kill switches, bounded concurrency, cancellation, idempotency | M2 implementation and abuse tests | Not implemented |
| Encrypted-at-rest tenant isolation, externally anchored audit exports | Later security hardening | Not implemented |
