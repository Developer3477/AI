# Risks

| Severity | Risk | Mitigation / status |
|---|---|---|
| Critical until gate evidence | Live Ollama and real owner enrollment not verified on target hardware | Keep PR draft; fake providers do not close this. Owner performs localhost registration; live smoke remains mandatory. |
| High until CI run | Playwright browser E2E is configured but not run in this sandbox | CI installs Chromium and runs with virtual authenticator; require green status. |
| High | `ADMIN_DEV_BEARER` is weaker than real root auth | Production refuses it; only use in local development. Owner sessions require passkey + TOTP. |
| High | Localhost services may be attacked by hostile local processes | Loopback, exact Host/Origin, WebAuthn challenge checks; no multi-user host hardening yet. |
| High | Host/DB compromise permits tenant and audit/ledger rewrite | Restrict DB and secret permissions; AES-GCM TOTP seed encryption; hash chain is tamper-evident but not externally anchored. |
| High | `GATEWAY_MASTER_KEY` loss prevents TOTP recovery/decryption | Back up separately in owner secret store; never colocate with DB or commit. Rotation workflow not implemented. |
| Medium | API keys are high-entropy and hashed but not peppered | Immediate individual/all revoke requires step-up; future master-key/pepper migration needed. |
| Medium | Inference admission uses conservative UTF-8 byte bound plus output reservation | Settle uses provider token counts and denies if actual exceeds reservation; only local inference now. |
| Medium | Concurrency governance is not production-grade | SQLite atomic quota holds pass 24-call test; no measured per-tenant semaphore, global backpressure, or soak test. |
| Medium | Reservation crash recovery and provider generation crash window | Expiring reservations release stale capacity; no paid provider in this gate. Add crash/reconcile drills later. |
| Medium | Bootstrap/recovery codes and TOTP are sensitive bearer factors | Show once, hash bootstrap/recovery, TOTP encrypted, localhost Origin/Host/peer; never log request bodies. |
| Open | Other destructive operations (tenant delete, master rotation, audit disable, spend-cap changes) have no routes | If introduced, require fresh action-bound step-up; audit disable should remain prohibited. |
