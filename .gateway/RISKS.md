# Risks

| Severity | Risk | Mitigation / status |
|---|---|---|
| Critical before production | Bootstrap bearer is not passkey + TOTP | Loopback-only; explicitly dev-only; implement WebAuthn/TOTP before production. |
| High | Local inference may be unavailable or misconfigured | Fail closed and release reserved quota; document Ollama setup. |
| High | SQLite/host compromise permits data and ledger rewrite | Restrict filesystem permissions; hash-chain verification; future external signed exports and encryption. |
| Medium | Character-based input token estimate may be inaccurate | Add conservative margin and use model-reported actual usage; no paid calls in M0. |
| Medium | Process crash after provider generation and before settlement | Expiring reservations reconciled on startup; ensure idempotency and crash tests. |
| Medium | Ollama endpoint could be misconfigured to remote/private destination | Bind default to loopback and disallow tenant-supplied endpoints; validate operator configuration before production. |
| High | Unknown physical target hardware and owner identity | Request only when relevant to passkey/USB gates. |
