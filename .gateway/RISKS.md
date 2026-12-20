# Risks

| Severity | Risk | Mitigation / status |
|---|---|---|
| Critical until gate evidence | Live Ollama and real owner enrollment not verified on target hardware | The owner reports admin access checked, but its exact scope is unspecified and does not establish passkey/TOTP enrollment or login, action step-up, recovery, or offline recovery-code storage. Run the disposable verifier on target hardware; keep PR draft and do not count fake providers. |
| Resolved for CI execution | Dedicated no-skip browser step and current-head required `test` passed on run `50623790622` / PR check `50623796557`; exact `PASS: ... (1 collected, 1 run, 0 skipped)` retrieved from the GitHub check annotation. Raw log endpoint returned EOF, but is not needed for exact proof. | Preserve the run/check evidence. Required-check rules remain owner-managed. |
| High | Master-key rotation can desynchronize DB ciphertext from service-manager key on restart | Rewrap is transactional and in-memory key switches only after commit; operator must update external secret store before restart. Do not restart until updated. |
| High | Localhost services can be attacked by hostile local processes | Loopback, exact Host/Origin, WebAuthn challenge checks; multi-user host hardening remains open. |
| High | Host/DB compromise permits tenant and audit/ledger rewrite | Restrict DB and key permissions; AES-GCM TOTP seed encryption; hash chain is tamper-evident but not externally anchored. |
| Medium | Audit disable/pause request | Permanently prohibited; action-bound request refusal is audited and fail-closed on chain error. |
| Medium | Tenant deletion semantics | Soft deactivate only; credentials revoked and reservations released; ledger/audit history retained. No data-erasure workflow. |
| Medium | Concurrency governance is not production-grade | SQLite atomic quota holds test; no measured per-tenant semaphore, global backpressure, or soak test. |
| Medium | Reservation crash recovery and provider generation crash window | Expiring reservations release stale capacity; no paid provider in this gate. |
| Medium | Bootstrap/recovery codes and TOTP are sensitive bearer factors | Show once, hash bootstrap/recovery, TOTP encrypted, localhost Origin/Host/peer; never log bodies. |
| Open | Live target-host Ollama and owner authenticator verification | Pending; must be performed by owner/target hardware before M0 close. |
