# Owner inputs

No auth secret or code has been requested in chat.

## Required for M0 verification after CI/browser flow is green
- Owner reports admin access checked; exact scope is unspecified. This does not establish passkey/TOTP enrollment or login, action-bound step-up, recovery, or offline recovery-code storage; clarify only the scope, never provide secrets.
- Owner personally opens the loopback UI and registers a real passkey/hardware key and TOTP authenticator.
- Owner stores the one-time recovery code offline, off the gateway host, and confirms only that it is stored (never provide the code).
- Owner tests passkey + TOTP login, step-up, and recovery locally.
- Provide a target host with Ollama/model installed or run the documented live smoke there and report redacted evidence (do not include prompts or credentials).

## Safe locations
Bootstrap/API credentials and `GATEWAY_MASTER_KEY` belong in an owner-controlled local secret store. Passkey private material stays in the platform authenticator/security key. TOTP code and recovery code stay with the owner's authenticator/offline record. Nothing secret should be pasted into chat or committed.
