"""Owner-only WebAuthn + TOTP ceremonies and cryptographic primitives."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import time
import uuid
from datetime import datetime, timedelta, timezone
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from webauthn import (generate_registration_options, verify_registration_response,
                      generate_authentication_options, verify_authentication_response, options_to_json)
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, ResidentKeyRequirement,
                                      UserVerificationRequirement, PublicKeyCredentialDescriptor)


class OwnerAuthError(ValueError):
    pass


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(value: datetime | None = None) -> str:
    return (value or _now()).isoformat(timespec="milliseconds")


def base32_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _master_key(raw: str | None = None) -> bytes:
    value = raw if raw is not None else os.environ.get("GATEWAY_MASTER_KEY", "")
    if not value:
        raise OwnerAuthError("GATEWAY_MASTER_KEY is required for owner-secret encryption")
    try:
        key = _b64decode(value)
    except Exception as exc:
        raise OwnerAuthError("GATEWAY_MASTER_KEY must be base64url-encoded 32-byte material") from exc
    if len(key) != 32:
        raise OwnerAuthError("GATEWAY_MASTER_KEY must decode to exactly 32 bytes")
    return key


def encrypt_owner_secret(secret: str, *, aad: bytes = b"gateway-owner-totp", master_key: str | None = None) -> str:
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(_master_key(master_key)).encrypt(nonce, secret.encode(), aad)
    return _b64encode(nonce + ciphertext)


def decrypt_owner_secret(ciphertext: str, *, aad: bytes = b"gateway-owner-totp", master_key: str | None = None) -> str:
    try:
        blob = _b64decode(ciphertext)
        if len(blob) < 12 + 16:
            raise ValueError("ciphertext too short")
        return AESGCM(_master_key(master_key)).decrypt(blob[:12], blob[12:], aad).decode()
    except OwnerAuthError:
        raise
    except Exception as exc:
        raise OwnerAuthError("owner secret decryption failed") from exc


def hotp(secret: bytes, counter: int, digits: int = 6, algorithm: str = "sha1") -> str:
    if counter < 0 or digits < 6 or digits > 8:
        raise ValueError("invalid HOTP parameters")
    mac = hmac.new(secret, struct.pack(">Q", counter), getattr(hashlib, algorithm)).digest()
    offset = mac[-1] & 0x0F
    code = (struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def totp(secret: bytes, at_time: int | float, *, period: int = 30, digits: int = 6, algorithm: str = "sha1") -> str:
    if period <= 0:
        raise ValueError("period must be positive")
    return hotp(secret, int(at_time) // period, digits, algorithm)


def verify_totp(secret: bytes, code: str, *, now: int | float | None = None,
                last_counter: int = -1, window: int = 1, period: int = 30,
                digits: int = 6, algorithm: str = "sha1") -> int | None:
    """Return matching counter; reject stale/replayed counters and malformed codes."""
    if not code.isascii() or not code.isdigit() or len(code) != digits or window < 0:
        return None
    base = int(time.time() if now is None else now) // period
    for counter in range(base - window, base + window + 1):
        if counter > last_counter and hmac.compare_digest(hotp(secret, counter, digits, algorithm), code):
            return counter
    return None


def new_recovery_code() -> str:
    return secrets.token_urlsafe(32)


def recovery_digest(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


class OwnerAuthenticator:
    """Stateful ceremonies. Callers must separately enforce loopback and Origin."""
    def __init__(self, storage, *, rp_id: str = "localhost", origin: str = "http://localhost:8080",
                 master_key: str | None = None, clock=None):
        self.storage = storage
        self.rp_id = rp_id
        self.origin = origin
        self.master_key = master_key
        self.clock = clock or time.time

    def _audit(self, db, action: str, detail: dict):
        self.storage._audit(db, "owner", action, detail)

    def rotate_master_key(self, new_master_key: str) -> None:
        """Re-wrap the stored TOTP secret; caller must persist the new key in its secret manager."""
        _master_key(new_master_key)
        if hmac.compare_digest(_master_key(self.master_key), _master_key(new_master_key)):
            raise OwnerAuthError("new master key must differ from current key")
        with self.storage.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            state = db.execute("SELECT totp_secret_enc,setup_state FROM owner_auth_state WHERE id='root'").fetchone()
            if not state or state["setup_state"] != "active" or not state["totp_secret_enc"]:
                db.rollback()
                raise OwnerAuthError("active owner TOTP secret is required for key rotation")
            plaintext = decrypt_owner_secret(state["totp_secret_enc"], aad=b"gateway-owner-root-totp",
                                             master_key=self.master_key)
            ciphertext = encrypt_owner_secret(plaintext, aad=b"gateway-owner-root-totp",
                                              master_key=new_master_key)
            db.execute("UPDATE owner_auth_state SET totp_secret_enc=? WHERE id='root'", (ciphertext,))
            self.storage._audit(db, "owner", "owner.master_secret.rotate", {})
            db.commit()
        # Keep this process live with the new wrapping key. The operator must update the
        # configured secret store before restarting, as application code cannot do that safely.
        self.master_key = new_master_key

    def production_ready(self) -> bool:
        with self.storage.connect() as db:
            state = db.execute("SELECT * FROM owner_auth_state WHERE id='root' AND setup_state='active'").fetchone()
            if not state or not state["totp_secret_enc"]:
                return False
            decrypt_owner_secret(state["totp_secret_enc"], aad=b"gateway-owner-root-totp", master_key=self.master_key)
            return db.execute("SELECT COUNT(*) FROM webauthn_credentials WHERE revoked=0").fetchone()[0] > 0

    def registration_options(self, bootstrap_or_recovery: str, owner_name: str) -> dict:
        if not isinstance(owner_name, str) or not owner_name.strip() or len(owner_name) > 100:
            raise OwnerAuthError("valid owner display name required")
        db = self.storage.connect()
        try:
            state = db.execute("SELECT * FROM owner_auth_state WHERE id='root'").fetchone()
            if not state or state["setup_state"] not in {"unconfigured", "recovery_pending"}:
                raise OwnerAuthError("owner registration is not available")
            supplied_hash = recovery_digest(bootstrap_or_recovery)
            if state["setup_state"] == "unconfigured":
                if not state["bootstrap_hash"] or not hmac.compare_digest(supplied_hash, state["bootstrap_hash"]):
                    raise OwnerAuthError("bootstrap credential invalid")
                source = "bootstrap"
            else:
                expires = state["recovery_ticket_expires_at"] or ""
                if (not state["recovery_ticket_hash"] or expires <= _stamp()
                        or not hmac.compare_digest(supplied_hash, state["recovery_ticket_hash"])):
                    raise OwnerAuthError("recovery enrollment ticket invalid")
                source = "recovery"
            options = generate_registration_options(
                rp_id=self.rp_id, rp_name="GATEWAY Owner", user_id=b"gateway-owner-root",
                user_name=owner_name.strip(), user_display_name=owner_name.strip(), timeout=60000,
                authenticator_selection=AuthenticatorSelectionCriteria(
                    resident_key=ResidentKeyRequirement.REQUIRED, require_resident_key=True,
                    user_verification=UserVerificationRequirement.REQUIRED))
            cid = "wch_" + uuid.uuid4().hex
            now = _now()
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO auth_challenges(id,challenge,purpose,owner_name,action,created_at,expires_at) VALUES(?,?,?,?,?,?,?)",
                       (cid, _b64encode(options.challenge), "register", owner_name.strip(), source,
                        _stamp(now), _stamp(now + timedelta(minutes=5))))
            db.commit()
            return {"challenge_id": cid, "options": json.loads(options_to_json(options))}
        finally:
            db.close()

    def verify_registration(self, challenge_id: str, credential: dict) -> dict:
        db = self.storage.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM auth_challenges WHERE id=? AND purpose='register' AND consumed=0", (challenge_id,)).fetchone()
            if not row or row["expires_at"] <= _stamp():
                raise OwnerAuthError("registration challenge expired or already used")
            db.execute("UPDATE auth_challenges SET consumed=1 WHERE id=?", (challenge_id,))
            db.commit()
            verified = verify_registration_response(
                credential=credential, expected_challenge=_b64decode(row["challenge"]),
                expected_rp_id=self.rp_id, expected_origin=self.origin, require_user_verification=True)
            secret = base32_secret()
            encrypted = encrypt_owner_secret(secret, aad=b"gateway-owner-root-totp", master_key=self.master_key)
            totp_enrollment_token = secrets.token_urlsafe(32)
            credential_id = _b64encode(verified.credential_id)
            db.execute("BEGIN IMMEDIATE")
            state = db.execute("SELECT * FROM owner_auth_state WHERE id='root'").fetchone()
            if not state or state["setup_state"] not in {"unconfigured", "recovery_pending"}:
                raise OwnerAuthError("owner setup state changed")
            if row["action"] == "bootstrap":
                db.execute("UPDATE owner_auth_state SET owner_name=?,bootstrap_hash=NULL,setup_state='totp_pending',totp_secret_enc=?,totp_last_counter=-1,totp_pending_hash=?,totp_pending_expires_at=? WHERE id='root'",
                           (row["owner_name"], encrypted, recovery_digest(totp_enrollment_token), _stamp(_now() + timedelta(minutes=10))))
            elif row["action"] == "recovery":
                db.execute("UPDATE owner_auth_state SET owner_name=?,recovery_ticket_hash=NULL,recovery_ticket_expires_at=NULL,setup_state='totp_pending',totp_secret_enc=?,totp_last_counter=-1,totp_pending_hash=?,totp_pending_expires_at=? WHERE id='root'",
                           (row["owner_name"], encrypted, recovery_digest(totp_enrollment_token), _stamp(_now() + timedelta(minutes=10))))
            else:
                raise OwnerAuthError("invalid registration source")
            db.execute("INSERT INTO webauthn_credentials(credential_id,public_key,sign_count,created_at) VALUES(?,?,?,?)",
                       (credential_id, verified.credential_public_key, verified.sign_count, _stamp()))
            self._audit(db, "owner.enrollment.passkey", {"credential_id": credential_id})
            db.commit()
            uri = f"otpauth://totp/GATEWAY:{row['owner_name']}?secret={secret}&issuer=GATEWAY&algorithm=SHA1&digits=6&period=30"
            return {"totp_secret": secret, "otpauth_uri": uri, "totp_enrollment_token": totp_enrollment_token, "shown_once": True}
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def confirm_totp(self, enrollment_token: str, code: str) -> str:
        db = self.storage.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            state = db.execute("SELECT * FROM owner_auth_state WHERE id='root' AND setup_state='totp_pending'").fetchone()
            if (not state or not state["totp_secret_enc"] or not state["totp_pending_hash"]
                    or state["totp_pending_expires_at"] <= _stamp()
                    or not hmac.compare_digest(recovery_digest(enrollment_token), state["totp_pending_hash"])):
                raise OwnerAuthError("TOTP confirmation token invalid or expired")
            secret = base64.b32decode(self._decrypt_for_confirmation(state))
            counter = verify_totp(secret, code, now=self.clock(), last_counter=state["totp_last_counter"])
            if counter is None:
                self._audit(db, "owner.enrollment.totp_denied", {})
                db.commit()
                raise OwnerAuthError("invalid or replayed TOTP code")
            recovery = new_recovery_code()
            db.execute("UPDATE owner_auth_state SET setup_state='active',totp_last_counter=?,totp_pending_hash=NULL,totp_pending_expires_at=NULL WHERE id='root'", (counter,))
            db.execute("INSERT INTO recovery_codes(code_hash,created_at) VALUES(?,?)", (recovery_digest(recovery), _stamp()))
            self._audit(db, "owner.enrollment.totp_confirmed", {})
            db.commit()
            return recovery
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def _decrypt_for_confirmation(self, state) -> str:
        return decrypt_owner_secret(state["totp_secret_enc"], aad=b"gateway-owner-root-totp", master_key=self.master_key)

    def login_options(self) -> dict:
        db = self.storage.connect()
        try:
            state = db.execute("SELECT setup_state FROM owner_auth_state WHERE id='root'").fetchone()
            if not state or state["setup_state"] != "active":
                raise OwnerAuthError("owner authentication is not enrolled")
            creds = db.execute("SELECT credential_id FROM webauthn_credentials WHERE revoked=0").fetchall()
            if not creds:
                raise OwnerAuthError("no owner passkey is enrolled")
            allow = [PublicKeyCredentialDescriptor(id=_b64decode(row["credential_id"])) for row in creds]
            options = generate_authentication_options(rp_id=self.rp_id, allow_credentials=allow,
                    timeout=60000, user_verification=UserVerificationRequirement.REQUIRED)
            cid = "wch_" + uuid.uuid4().hex
            now = _now()
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO auth_challenges(id,challenge,purpose,created_at,expires_at) VALUES(?,?,?,?,?)",
                       (cid, _b64encode(options.challenge), "login", _stamp(now), _stamp(now + timedelta(minutes=3))))
            db.commit()
            return {"challenge_id": cid, "options": json.loads(options_to_json(options))}
        finally:
            db.close()

    def verify_passkey_login(self, challenge_id: str, credential: dict) -> str:
        db = self.storage.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            challenge = db.execute("SELECT * FROM auth_challenges WHERE id=? AND purpose='login' AND consumed=0", (challenge_id,)).fetchone()
            if not challenge or challenge["expires_at"] <= _stamp():
                raise OwnerAuthError("login challenge expired or already used")
            db.execute("UPDATE auth_challenges SET consumed=1 WHERE id=?", (challenge_id,))
            db.commit()
            cred_id = credential.get("rawId") or credential.get("id")
            credential_id = _b64encode(_b64decode(cred_id))
            stored = db.execute("SELECT * FROM webauthn_credentials WHERE credential_id=? AND revoked=0", (credential_id,)).fetchone()
            if not stored:
                raise OwnerAuthError("unknown passkey")
            verified = verify_authentication_response(
                credential=credential, expected_challenge=_b64decode(challenge["challenge"]),
                expected_rp_id=self.rp_id, expected_origin=self.origin,
                credential_public_key=bytes(stored["public_key"]),
                credential_current_sign_count=stored["sign_count"], require_user_verification=True)
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE webauthn_credentials SET sign_count=? WHERE credential_id=?",
                       (verified.new_sign_count, credential_id))
            pending = secrets.token_urlsafe(32)
            now = _now()
            db.execute("INSERT INTO pending_logins(token_hash,created_at,expires_at) VALUES(?,?,?)",
                       (recovery_digest(pending), _stamp(now), _stamp(now + timedelta(minutes=2))))
            self._audit(db, "owner.login.passkey", {"credential_id": credential_id})
            db.commit()
            return pending
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def verify_login_totp(self, pending_token: str, code: str) -> str:
        db = self.storage.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM pending_logins WHERE token_hash=? AND used=0", (recovery_digest(pending_token),)).fetchone()
            if not row or row["expires_at"] <= _stamp() or row["attempts"] >= 5:
                self._audit(db, "owner.login.totp_denied", {"reason": "pending_expired_or_limited"})
                db.commit()
                raise OwnerAuthError("pending login expired or blocked")
            state = db.execute("SELECT * FROM owner_auth_state WHERE id='root' AND setup_state='active'").fetchone()
            if not state:
                raise OwnerAuthError("owner authentication is not active")
            secret = base64.b32decode(self._decrypt_for_confirmation(state))
            counter = verify_totp(secret, code, now=self.clock(), last_counter=state["totp_last_counter"])
            if counter is None:
                db.execute("UPDATE pending_logins SET attempts=attempts+1 WHERE token_hash=?", (recovery_digest(pending_token),))
                self._audit(db, "owner.login.totp_denied", {"reason": "invalid_or_replayed"})
                db.commit()
                raise OwnerAuthError("invalid or replayed TOTP code")
            session = secrets.token_urlsafe(32)
            now = _now()
            db.execute("UPDATE pending_logins SET used=1 WHERE token_hash=?", (recovery_digest(pending_token),))
            db.execute("UPDATE owner_auth_state SET totp_last_counter=? WHERE id='root'", (counter,))
            db.execute("INSERT INTO owner_sessions(session_hash,created_at,expires_at) VALUES(?,?,?)",
                       (recovery_digest(session), _stamp(now), _stamp(now + timedelta(minutes=15))))
            self._audit(db, "owner.login.complete", {})
            db.commit()
            return session
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def session_hash(self, token: str) -> str | None:
        token_hash = recovery_digest(token)
        with self.storage.connect() as db:
            row = db.execute("SELECT 1 FROM owner_sessions WHERE session_hash=? AND revoked=0 AND expires_at>?",
                             (token_hash, _stamp())).fetchone()
            return token_hash if row else None

    def stepup_options(self, session_token: str, action: str) -> dict:
        allowed = {"key.revoke", "key.revoke_all", "tenant.delete", "master_secret.rotate", "audit.disable", "spend_cap.change"}
        session_hash = self.session_hash(session_token)
        if not session_hash or action not in allowed:
            raise OwnerAuthError("active owner session and allowed destructive action required")
        db = self.storage.connect()
        try:
            creds = db.execute("SELECT credential_id FROM webauthn_credentials WHERE revoked=0").fetchall()
            allow = [PublicKeyCredentialDescriptor(id=_b64decode(row["credential_id"])) for row in creds]
            options = generate_authentication_options(rp_id=self.rp_id, allow_credentials=allow,
                    timeout=60000, user_verification=UserVerificationRequirement.REQUIRED)
            cid = "wch_" + uuid.uuid4().hex
            now = _now()
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO auth_challenges(id,challenge,purpose,session_hash,action,created_at,expires_at) VALUES(?,?,?,?,?,?,?)",
                       (cid, _b64encode(options.challenge), "stepup", session_hash, action,
                        _stamp(now), _stamp(now + timedelta(minutes=2))))
            db.commit()
            return {"challenge_id": cid, "options": json.loads(options_to_json(options))}
        finally:
            db.close()

    def verify_stepup(self, session_token: str, challenge_id: str, credential: dict) -> str:
        session_hash = self.session_hash(session_token)
        if not session_hash:
            raise OwnerAuthError("owner session expired")
        db = self.storage.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            challenge = db.execute("SELECT * FROM auth_challenges WHERE id=? AND purpose='stepup' AND consumed=0", (challenge_id,)).fetchone()
            if not challenge or challenge["expires_at"] <= _stamp() or challenge["session_hash"] != session_hash:
                self._audit(db, "owner.stepup.denied", {"reason": "challenge_expired_or_wrong_session"})
                db.commit()
                raise OwnerAuthError("step-up challenge expired or belongs to another session")
            db.execute("UPDATE auth_challenges SET consumed=1 WHERE id=?", (challenge_id,))
            db.commit()
            cred_id = _b64encode(_b64decode(credential.get("rawId") or credential.get("id")))
            stored = db.execute("SELECT * FROM webauthn_credentials WHERE credential_id=? AND revoked=0", (cred_id,)).fetchone()
            if not stored:
                raise OwnerAuthError("unknown passkey")
            verified = verify_authentication_response(credential=credential,
                expected_challenge=_b64decode(challenge["challenge"]), expected_rp_id=self.rp_id,
                expected_origin=self.origin, credential_public_key=bytes(stored["public_key"]),
                credential_current_sign_count=stored["sign_count"], require_user_verification=True)
            token = secrets.token_urlsafe(32)
            now = _now()
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE webauthn_credentials SET sign_count=? WHERE credential_id=?", (verified.new_sign_count, cred_id))
            db.execute("INSERT INTO step_up_tokens(token_hash,session_hash,action,created_at,expires_at) VALUES(?,?,?,?,?)",
                       (recovery_digest(token), session_hash, challenge["action"], _stamp(now), _stamp(now + timedelta(seconds=90))))
            self._audit(db, "owner.stepup.issued", {"action": challenge["action"]})
            db.commit()
            return token
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def consume_stepup(self, token: str, session_token: str, action: str) -> bool:
        session_hash = self.session_hash(session_token)
        token_hash = recovery_digest(token)
        db = self.storage.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM step_up_tokens WHERE token_hash=?", (token_hash,)).fetchone()
            valid = bool(row and session_hash and row["session_hash"] == session_hash
                         and row["action"] == action and row["consumed"] == 0 and row["expires_at"] > _stamp())
            if valid:
                db.execute("UPDATE step_up_tokens SET consumed=1 WHERE token_hash=? AND consumed=0", (token_hash,))
                valid = db.execute("SELECT changes()").fetchone()[0] == 1
            self._audit(db, "owner.stepup.consumed" if valid else "owner.stepup.denied",
                        {"action": action, "reason": "accepted" if valid else "invalid_replayed_expired_or_mismatched"})
            db.commit()
            return valid
        except Exception:
            if db.in_transaction:
                db.rollback()
            return False
        finally:
            db.close()

    def recover(self, recovery_code: str) -> str:
        db = self.storage.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            code_hash = recovery_digest(recovery_code)
            row = db.execute("SELECT * FROM recovery_codes WHERE code_hash=? AND used_at IS NULL", (code_hash,)).fetchone()
            if not row:
                self._audit(db, "owner.recovery.denied", {})
                db.commit()
                raise OwnerAuthError("recovery code invalid or already used")
            now = _now()
            db.execute("UPDATE recovery_codes SET used_at=? WHERE code_hash=? AND used_at IS NULL", (_stamp(now), code_hash))
            if db.execute("SELECT changes()").fetchone()[0] != 1:
                raise OwnerAuthError("recovery code already used")
            ticket = secrets.token_urlsafe(32)
            db.execute("DELETE FROM webauthn_credentials")
            db.execute("UPDATE owner_sessions SET revoked=1")
            db.execute("UPDATE pending_logins SET used=1")
            db.execute("UPDATE auth_challenges SET consumed=1")
            db.execute("DELETE FROM recovery_codes")
            db.execute("UPDATE owner_auth_state SET setup_state='recovery_pending',totp_secret_enc=NULL,totp_last_counter=-1,recovery_ticket_hash=?,recovery_ticket_expires_at=? WHERE id='root'",
                       (recovery_digest(ticket), _stamp(now + timedelta(minutes=10))))
            self._audit(db, "owner.recovery.used", {})
            db.commit()
            return ticket
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()
