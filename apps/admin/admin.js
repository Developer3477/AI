"use strict";
(() => {
  const byId = (id) => document.getElementById(id);
  const status = byId("status");
  let sessionToken = "";
  let registerChallenge = "";
  let pendingTotp = "";
  let totpEnrollmentToken = "";

  function say(message, secret = false) {
    status.textContent = message;
    status.className = secret ? "secret" : "";
  }
  function decodeB64url(value) {
    const padded = value.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((value.length + 3) % 4);
    const raw = atob(padded);
    return Uint8Array.from(raw, (char) => char.charCodeAt(0)).buffer;
  }
  function encodeB64url(value) {
    const bytes = new Uint8Array(value);
    let raw = "";
    for (const b of bytes) raw += String.fromCharCode(b);
    return btoa(raw).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
  }
  function publicKeyOptions(options) {
    const copy = structuredClone(options);
    copy.challenge = decodeB64url(copy.challenge);
    if (copy.user) copy.user.id = decodeB64url(copy.user.id);
    for (const item of [...(copy.allowCredentials || []), ...(copy.excludeCredentials || [])]) {
      item.id = decodeB64url(item.id);
    }
    return copy;
  }
  function serializeCredential(credential) {
    const response = credential.response;
    const serialized = {
      id: credential.id,
      rawId: encodeB64url(credential.rawId),
      type: credential.type,
      clientExtensionResults: credential.getClientExtensionResults(),
    };
    if (response.attestationObject) {
      serialized.response = {
        attestationObject: encodeB64url(response.attestationObject),
        clientDataJSON: encodeB64url(response.clientDataJSON),
        transports: response.getTransports ? response.getTransports() : [],
      };
    } else {
      serialized.response = {
        authenticatorData: encodeB64url(response.authenticatorData),
        clientDataJSON: encodeB64url(response.clientDataJSON),
        signature: encodeB64url(response.signature),
        userHandle: response.userHandle ? encodeB64url(response.userHandle) : null,
      };
    }
    return serialized;
  }
  async function api(path, body, token = "", extra = {}) {
    const headers = { "Content-Type": "application/json", ...extra };
    if (token) headers.Authorization = `Bearer ${token}`;
    const response = await fetch(path, { method: "POST", headers, body: JSON.stringify(body || {}) });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error?.message || `Request failed (${response.status})`);
    return payload;
  }
  async function stepup(action) {
    if (!sessionToken) throw new Error("Sign in first.");
    const data = await api("/admin/api/auth/step-up/options", { action }, sessionToken);
    const credential = await navigator.credentials.get({ publicKey: publicKeyOptions(data.options) });
    const verified = await api("/admin/api/auth/step-up/verify", {
      challenge_id: data.challenge_id, credential: serializeCredential(credential),
    }, sessionToken);
    return verified.step_up_token;
  }

  byId("register").addEventListener("click", async () => {
    try {
      const data = await api("/admin/api/auth/register/options", {
        bootstrap_code: byId("enroll-code").value,
        owner_name: byId("owner-name").value,
      });
      registerChallenge = data.challenge_id;
      const credential = await navigator.credentials.create({ publicKey: publicKeyOptions(data.options) });
      const result = await api("/admin/api/auth/register/verify", {
        challenge_id: registerChallenge, credential: serializeCredential(credential),
      });
      byId("enroll-code").value = "";
      totpEnrollmentToken = result.totp_enrollment_token;
      say(`TOTP secret (shown once): ${result.totp_secret}\nAdd it to your authenticator, then enter a current six-digit code below.\n${result.otpauth_uri}`, true);
    } catch (error) { say(error.message); }
  });

  byId("confirm-totp").addEventListener("click", async () => {
    try {
      const result = await api("/admin/api/auth/totp/confirm", { totp_enrollment_token: totpEnrollmentToken, code: byId("enroll-totp").value });
      byId("enroll-totp").value = "";
      totpEnrollmentToken = "";
      say(`Recovery code (shown once; store offline, off this host):\n${result.recovery_code}`, true);
    } catch (error) { say(error.message); }
  });

  byId("login").addEventListener("click", async () => {
    try {
      const data = await api("/admin/api/auth/login/options", {});
      const credential = await navigator.credentials.get({ publicKey: publicKeyOptions(data.options) });
      const result = await api("/admin/api/auth/login/verify", {
        challenge_id: data.challenge_id, credential: serializeCredential(credential),
      });
      pendingTotp = result.pending_totp;
      say("Passkey accepted. Enter the current TOTP code to complete login.");
    } catch (error) { say(error.message); }
  });

  byId("finish-login").addEventListener("click", async () => {
    try {
      if (!pendingTotp) throw new Error("Complete passkey login first.");
      const result = await api("/admin/api/auth/login/totp", {
        pending_totp: pendingTotp, code: byId("login-totp").value,
      });
      pendingTotp = "";
      byId("login-totp").value = "";
      sessionToken = result.session_token;
      say("Owner session active in this tab; it expires in 15 minutes.");
    } catch (error) { say(error.message); }
  });

  byId("recover").addEventListener("click", async () => {
    try {
      const result = await api("/admin/api/auth/recover", { recovery_code: byId("recovery-code").value });
      sessionToken = "";
      pendingTotp = "";
      byId("recovery-code").value = "";
      byId("enroll-code").value = result.reenrollment_ticket;
      say("Recovery accepted. Old passkeys and sessions were revoked. Re-enroll passkey and TOTP now.");
    } catch (error) { say(error.message); }
  });

  byId("logout").addEventListener("click", async () => {
    try {
      if (!sessionToken) throw new Error("No active session in this tab.");
      await api("/admin/api/auth/logout", {}, sessionToken);
      sessionToken = "";
      say("Logged out.");
    } catch (error) { say(error.message); }
  });

  byId("revoke-key").addEventListener("click", async () => {
    try {
      const id = byId("key-id").value.trim();
      if (!id) throw new Error("Enter the public key ID.");
      const token = await stepup("key.revoke");
      const result = await api(`/admin/api/keys/${encodeURIComponent(id)}/revoke`, {}, sessionToken,
                               { "X-Owner-Step-Up": token });
      say(`Key ${result.key_id} revoked.`);
    } catch (error) { say(error.message); }
  });

  byId("revoke-all").addEventListener("click", async () => {
    try {
      const token = await stepup("key.revoke_all");
      const result = await api("/admin/api/keys/revoke-all", {}, sessionToken,
                               { "X-Owner-Step-Up": token });
      say(`Revoked ${result.revoked} keys.`);
    } catch (error) { say(error.message); }
  });

  byId("rotate-master-key").addEventListener("click", async () => {
    const input = byId("new-master-key");
    const newMasterKey = input.value.trim();
    try {
      if (!newMasterKey) throw new Error("Stage and enter the new key from the external secret store.");
      const token = await stepup("master_secret.rotate");
      const result = await api("/admin/api/security/master-secret/rotate", { new_master_key: newMasterKey },
                               sessionToken, { "X-Owner-Step-Up": token });
      say(result.rotated
        ? "Master key rotated in this process. Update the external service environment to this same key before restart."
        : "Master-key rotation did not complete.");
    } catch (error) { say(error.message); }
    finally { input.value = ""; }
  });
})();
