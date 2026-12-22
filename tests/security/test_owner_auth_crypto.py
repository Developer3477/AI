import base64
import unittest
from unittest.mock import patch

from apps.api.gateway.owner_auth import (
    OwnerAuthError, decrypt_owner_secret, encrypt_owner_secret,
    hotp, recovery_digest, new_recovery_code, totp, verify_totp,
)


class OwnerAuthCryptoTests(unittest.TestCase):
    def test_rfc6238_sha1_vectors(self):
        key = b"12345678901234567890"
        vectors = [(59, "94287082"), (1111111109, "07081804"),
                   (1111111111, "14050471"), (1234567890, "89005924"),
                   (2000000000, "69279037"), (20000000000, "65353130")]
        for timestamp, expected in vectors:
            with self.subTest(timestamp=timestamp):
                self.assertEqual(totp(key, timestamp, digits=8), expected)

    def test_totp_replay_rejected(self):
        key = b"12345678901234567890"
        now = 1_700_000_000
        counter = now // 30
        code = hotp(key, counter)
        self.assertEqual(verify_totp(key, code, now=now, last_counter=counter - 1, window=0), counter)
        self.assertIsNone(verify_totp(key, code, now=now, last_counter=counter, window=0))
        self.assertIsNone(verify_totp(key, "12x456", now=now, window=0))

    def test_totp_secret_authenticated_encryption(self):
        key = base64.urlsafe_b64encode(b"K" * 32).decode().rstrip("=")
        encrypted = encrypt_owner_secret("JBSWY3DPEHPK3PXP", aad=b"root", master_key=key)
        self.assertNotIn("JBSWY3DPEHPK3PXP", encrypted)
        self.assertEqual(decrypt_owner_secret(encrypted, aad=b"root", master_key=key), "JBSWY3DPEHPK3PXP")
        with self.assertRaises(OwnerAuthError):
            decrypt_owner_secret(encrypted, aad=b"other", master_key=key)

    def test_recovery_code_entropy_and_digest(self):
        code = new_recovery_code()
        self.assertGreaterEqual(len(code), 40)
        self.assertEqual(len(recovery_digest(code)), 64)
        self.assertNotEqual(code, recovery_digest(code))


if __name__ == "__main__":
    unittest.main()
