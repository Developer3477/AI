"""Protocol-level virtual authenticator using real WebAuthn registration/assertion crypto."""
import base64
import cbor2
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes

from apps.api.gateway.owner_auth import OwnerAuthenticator, OwnerAuthError, decrypt_owner_secret, hotp, recovery_digest, totp
from apps.api.gateway.storage import Storage
from apps.api.gateway import server as gateway


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


class VirtualAuthenticator:
    def __init__(self, rp_id="localhost", origin="http://localhost:8080"):
        self.rp_id, self.origin = rp_id, origin
        self.private = ec.generate_private_key(ec.SECP256R1())
        self.credential_id = os.urandom(32)
        self.counter = 0

    def registration_response(self, options: dict) -> dict:
        nums = self.private.public_key().public_numbers()
        cose = {1: 2, 3: -7, -1: 1, -2: nums.x.to_bytes(32, "big"), -3: nums.y.to_bytes(32, "big")}
        auth_data = (hashlib.sha256(self.rp_id.encode()).digest() + bytes([0x45]) + bytes(4)
                     + bytes(16) + len(self.credential_id).to_bytes(2, "big")
                     + self.credential_id + cbor2.dumps(cose))
        attestation = cbor2.dumps({"fmt": "none", "authData": auth_data, "attStmt": {}})
        client_data = json.dumps({"type": "webauthn.create", "challenge": options["challenge"],
                                  "origin": self.origin}).encode()
        encoded_id = b64(self.credential_id)
        return {"id": encoded_id, "rawId": encoded_id, "type": "public-key",
                "response": {"attestationObject": b64(attestation), "clientDataJSON": b64(client_data)},
                "clientExtensionResults": {}}

    def assertion_response(self, options: dict) -> dict:
        self.counter += 1
        auth_data = (hashlib.sha256(self.rp_id.encode()).digest() + bytes([0x05])
                     + self.counter.to_bytes(4, "big"))
        client_data = json.dumps({"type": "webauthn.get", "challenge": options["challenge"],
                                  "origin": self.origin}).encode()
        signature = self.private.sign(auth_data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256()))
        encoded_id = b64(self.credential_id)
        return {"id": encoded_id, "rawId": encoded_id, "type": "public-key",
                "response": {"authenticatorData": b64(auth_data), "clientDataJSON": b64(client_data),
                             "signature": b64(signature), "userHandle": None},
                "clientExtensionResults": {}}


class WebAuthnFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Storage(os.path.join(self.temp.name, "gateway.sqlite3"))
        self.bootstrap = self.store.bootstrap(free_limit=1000)[2]["bootstrap_code"]
        self.now = [1_700_000_010]
        self.master = b64(os.urandom(32))
        self.auth = OwnerAuthenticator(self.store, origin="http://localhost:8080", master_key=self.master,
                                       clock=lambda: self.now[0])
        self.virtual = VirtualAuthenticator()

    def tearDown(self):
        self.temp.cleanup()

    def enroll(self):
        options = self.auth.registration_options(self.bootstrap, "Gateway Owner")
        credential = self.virtual.registration_response(options["options"])
        totp_data = self.auth.verify_registration(options["challenge_id"], credential)
        secret = base64.b32decode(totp_data["totp_secret"] + "=" * (-len(totp_data["totp_secret"]) % 8))
        recovery = self.auth.confirm_totp(totp_data["totp_enrollment_token"], totp(secret, self.now[0]))
        with self.store.connect() as db:
            state = db.execute("SELECT totp_secret_enc FROM owner_auth_state WHERE id='root'").fetchone()[0]
            self.assertNotIn(totp_data["totp_secret"], state)
            self.assertEqual(db.execute("SELECT code_hash FROM recovery_codes").fetchone()[0], recovery_digest(recovery))
        return secret, recovery

    def test_passkey_totp_stepup_and_replay_guards(self):
        secret, _ = self.enroll()
        options = self.auth.login_options()
        pending = self.auth.verify_passkey_login(options["challenge_id"], self.virtual.assertion_response(options["options"]))
        self.now[0] += 30
        session = self.auth.verify_login_totp(pending, totp(secret, self.now[0]))
        self.assertTrue(self.auth.session_hash(session))

        step = self.auth.stepup_options(session, "key.revoke")
        step_token = self.auth.verify_stepup(session, step["challenge_id"], self.virtual.assertion_response(step["options"]))
        self.assertFalse(self.auth.consume_stepup(step_token, session, "key.revoke_all"))
        self.assertFalse(self.auth.consume_stepup(step_token, "wrong-session", "key.revoke"))
        self.assertTrue(self.auth.consume_stepup(step_token, session, "key.revoke"))
        self.assertFalse(self.auth.consume_stepup(step_token, session, "key.revoke"))

        next_step = self.auth.stepup_options(session, "key.revoke_all")
        next_token = self.auth.verify_stepup(session, next_step["challenge_id"], self.virtual.assertion_response(next_step["options"]))
        with self.store.connect() as db:
            db.execute("UPDATE step_up_tokens SET expires_at='2000-01-01T00:00:00+00:00' WHERE token_hash=?", (recovery_digest(next_token),))
        self.assertFalse(self.auth.consume_stepup(next_token, session, "key.revoke_all"))
        with self.store.connect() as db:
            actions = [row[0] for row in db.execute("SELECT action FROM audit")]
        for action in ("owner.enrollment.passkey", "owner.enrollment.totp_confirmed", "owner.login.passkey", "owner.login.complete", "owner.stepup.issued", "owner.stepup.consumed", "owner.stepup.denied"):
            self.assertIn(action, actions)

    def test_recovery_code_is_single_use_and_forces_reenrollment(self):
        secret, recovery = self.enroll()
        login = self.auth.login_options()
        pending = self.auth.verify_passkey_login(login["challenge_id"], self.virtual.assertion_response(login["options"]))
        self.now[0] += 30
        session = self.auth.verify_login_totp(pending, totp(secret, self.now[0]))
        self.assertTrue(self.auth.session_hash(session))
        ticket = self.auth.recover(recovery)
        self.assertIsNone(self.auth.session_hash(session), "recovery must revoke existing sessions")
        with self.assertRaises(OwnerAuthError):
            self.auth.recover(recovery)
        options = self.auth.registration_options(ticket, "Recovered Owner")
        result = self.auth.verify_registration(options["challenge_id"], self.virtual.registration_response(options["options"]))
        secret = base64.b32decode(result["totp_secret"] + "=" * (-len(result["totp_secret"]) % 8))
        new_recovery = self.auth.confirm_totp(result["totp_enrollment_token"], totp(secret, self.now[0]))
        with self.store.connect() as db:
            state = db.execute("SELECT setup_state FROM owner_auth_state WHERE id='root'").fetchone()[0]
            self.assertEqual(state, "active")
            self.assertEqual(db.execute("SELECT code_hash FROM recovery_codes").fetchone()[0], recovery_digest(new_recovery))
            actions = [row[0] for row in db.execute("SELECT action FROM audit")]
        self.assertIn("owner.recovery.used", actions)
        self.assertIn("owner.enrollment.passkey", actions)

    def test_production_mode_starts_with_enrolled_owner_without_dev_bearer(self):
        self.enroll()
        with patch.dict(os.environ, {"GATEWAY_MODE": "production", "GATEWAY_MASTER_KEY": self.master,
                                    "ADMIN_DEV_BEARER": ""}, clear=False), \
             patch.object(gateway, "ADMIN_DEV_BEARER", ""):
            instance = gateway.create_server(host="127.0.0.1", port=0, storage=self.store,
                                             provider=type("Provider", (), {"complete": lambda *_: None})())
            try:
                self.assertEqual(instance.server_address[0], "127.0.0.1")
            finally:
                instance.server_close()

    def test_master_secret_rotation_rewraps_and_new_key_totp_login_after_restart(self):
        secret, _ = self.enroll()
        with self.store.connect() as db:
            encrypted_before = db.execute("SELECT totp_secret_enc FROM owner_auth_state WHERE id='root'").fetchone()[0]
        new_master = b64(os.urandom(32))
        self.auth.rotate_master_key(new_master)
        with self.store.connect() as db:
            encrypted_after = db.execute("SELECT totp_secret_enc FROM owner_auth_state WHERE id='root'").fetchone()[0]
        self.assertNotEqual(encrypted_before, encrypted_after)
        self.assertTrue(decrypt_owner_secret(encrypted_after, aad=b"gateway-owner-root-totp", master_key=new_master))
        with self.assertRaises(OwnerAuthError):
            decrypt_owner_secret(encrypted_after, aad=b"gateway-owner-root-totp", master_key=self.master)

        readiness_check = """import os, sys
from apps.api.gateway.owner_auth import OwnerAuthenticator
from apps.api.gateway.storage import Storage
auth = OwnerAuthenticator(Storage(sys.argv[1]), master_key=os.environ['GATEWAY_MASTER_KEY'])
print('READY' if auth.production_ready() else 'NOT_READY')
"""
        def check_subprocess(master_key):
            inherited = os.environ
            environment = {key: inherited[key] for key in ("PATH", "SYSTEMROOT", "WINDIR", "TMP", "TEMP", "HOME", "PYTHONPATH") if key in inherited}
            environment["GATEWAY_MASTER_KEY"] = master_key
            return subprocess.run([sys.executable, "-c", readiness_check, self.store.path],
                                  env=environment, capture_output=True, text=True, timeout=10)
        new_process = check_subprocess(new_master)
        self.assertEqual((new_process.returncode, new_process.stdout.strip()), (0, "READY"), new_process.stderr)
        old_process = check_subprocess(self.master)
        self.assertNotEqual(old_process.returncode, 0, "old key must fail after process restart")

        # A fresh authenticator simulates the restarted service for passkey + TOTP login.
        restarted = OwnerAuthenticator(self.store, origin="http://localhost:8080", master_key=new_master,
                                       clock=lambda: self.now[0])
        self.assertTrue(restarted.production_ready())
        options = restarted.login_options()
        pending = restarted.verify_passkey_login(options["challenge_id"],
                                                  self.virtual.assertion_response(options["options"]))
        self.now[0] += 30
        session = restarted.verify_login_totp(pending, totp(secret, self.now[0]))
        self.assertTrue(restarted.session_hash(session))
        with self.assertRaises(OwnerAuthError):
            OwnerAuthenticator(self.store, origin="http://localhost:8080", master_key=self.master,
                               clock=lambda: self.now[0]).production_ready()
        with self.store.connect() as db:
            self.assertIn("owner.master_secret.rotate", [r[0] for r in db.execute("SELECT action FROM audit")])

    def test_totp_confirmation_requires_single_pending_enrollment_token(self):
        options = self.auth.registration_options(self.bootstrap, "Owner")
        registration = self.auth.verify_registration(options["challenge_id"], self.virtual.registration_response(options["options"]))
        secret = base64.b32decode(registration["totp_secret"] + "=" * (-len(registration["totp_secret"]) % 8))
        code = totp(secret, self.now[0])
        with self.assertRaises(OwnerAuthError):
            self.auth.confirm_totp("wrong-enrollment-token", code)
        recovery = self.auth.confirm_totp(registration["totp_enrollment_token"], code)
        self.assertTrue(recovery)
        with self.assertRaises(OwnerAuthError):
            self.auth.confirm_totp(registration["totp_enrollment_token"], code)

    def test_webauthn_wrong_origin_fails(self):
        self.auth.origin = "https://attacker.example"
        options = self.auth.registration_options(self.bootstrap, "Owner")
        with self.assertRaises(Exception):
            self.auth.verify_registration(options["challenge_id"], self.virtual.registration_response(options["options"]))


if __name__ == "__main__":
    unittest.main()
