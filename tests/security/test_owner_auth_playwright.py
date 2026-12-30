"""Real-browser WebAuthn E2E. CI installs Chromium and sets GATEWAY_E2E=1."""
import base64
import importlib.util
import os
import re
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from apps.api.gateway.owner_auth import hotp, totp
from apps.api.gateway.provider import Completion
from apps.api.gateway.storage import Storage
from apps.api.gateway import server as gateway

PLAYWRIGHT_AVAILABLE = importlib.util.find_spec("playwright") is not None


@unittest.skipUnless(os.environ.get("GATEWAY_E2E") == "1" and PLAYWRIGHT_AVAILABLE,
                     "enable browser E2E with GATEWAY_E2E=1 and Playwright Chromium installed")
class OwnerAuthBrowserE2E(unittest.TestCase):
    def test_virtual_authenticator_enrolls_logs_in_and_steps_up_for_revoke(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as tmp:
            store = Storage(os.path.join(tmp, "e2e.sqlite3"))
            issued = store.bootstrap(free_limit=1000)
            free_key = issued[1]
            bootstrap = issued[2]["bootstrap_code"]
            master = base64.urlsafe_b64encode(b"E" * 32).decode().rstrip("=")
            with patch.dict(os.environ, {"GATEWAY_MASTER_KEY": master, "GATEWAY_MODE": "development"}, clear=False), \
                 patch.object(gateway, "ADMIN_DEV_BEARER", "e2e-development-only"):
                server = gateway.create_server(host="127.0.0.1", port=0, storage=store,
                                               provider=type("LocalFake", (), {"complete": lambda *_: Completion("ok", "test", 1, 1)})())
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    with sync_playwright() as p:
                        browser = p.chromium.launch(headless=True)
                        context = browser.new_context()
                        page = context.new_page()
                        cdp = context.new_cdp_session(page)
                        cdp.send("WebAuthn.enable")
                        cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {
                            "protocol": "ctap2", "transport": "internal", "hasResidentKey": True,
                            "hasUserVerification": True, "isUserVerified": True,
                            "automaticPresenceSimulation": True,
                        }})
                        page.goto(f"http://localhost:{server.server_port}/admin")
                        page.locator("#enroll-code").fill(bootstrap)
                        page.get_by_role("button", name="Register passkey").click()
                        page.get_by_text(re.compile("TOTP secret \(shown once\)" )).wait_for(timeout=15000)
                        text = page.locator("#status").inner_text()
                        secret_match = re.search(r"TOTP secret \(shown once\): ([A-Z2-7]+)", text)
                        self.assertIsNotNone(secret_match, text)
                        secret_text = secret_match.group(1)
                        secret = base64.b32decode(secret_text + "=" * (-len(secret_text) % 8))
                        page.locator("#enroll-totp").fill(totp(secret, time.time()))
                        page.get_by_role("button", name="Confirm TOTP and issue recovery code").click()
                        page.get_by_text(re.compile("Recovery code \(shown once" )).wait_for(timeout=5000)
                        self.assertIn("owner.enrollment.totp_confirmed", self._audit_actions(store))

                        page.reload()
                        page.get_by_role("button", name="Sign in with passkey").click()
                        page.get_by_text("Passkey accepted. Enter the current TOTP code to complete login.").wait_for(timeout=15000)
                        next_counter = int(time.time()) // 30 + 1
                        page.locator("#login-totp").fill(hotp(secret, next_counter))
                        page.get_by_role("button", name="Finish login with TOTP").click()
                        page.get_by_text("Owner session active in this tab").wait_for(timeout=5000)

                        new_tenant = store.create_tenant("browser revoke target", 100)
                        page.locator("#key-id").fill(new_tenant["key_id"])
                        page.get_by_role("button", name="Passkey step-up and revoke key").click()
                        page.get_by_text(f"Key {new_tenant['key_id']} revoked.").wait_for(timeout=15000)
                        self.assertIsNone(store.authenticate(new_tenant["api_key"]))
                        actions = self._audit_actions(store)
                        self.assertIn("owner.login.complete", actions)
                        self.assertIn("owner.stepup.issued", actions)
                        self.assertIn("owner.stepup.consumed", actions)
                        self.assertIn("key.revoke", actions)
                        browser.close()
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)

    @staticmethod
    def _audit_actions(store):
        with store.connect() as db:
            return [row[0] for row in db.execute("SELECT action FROM audit")]


if __name__ == "__main__":
    unittest.main()
