import os
import unittest
from unittest.mock import patch

from apps.api.gateway import server as gateway


class StartupGuardTests(unittest.TestCase):
    def test_production_mode_refuses_dev_bearer_server(self):
        env = {"GATEWAY_MODE": "production", "ADMIN_DEV_BEARER": "not-a-production-credential"}
        with patch.dict(os.environ, env, clear=False):
            with self.assertRaisesRegex(RuntimeError, "Production startup refused"):
                gateway.create_server()
            with self.assertRaisesRegex(SystemExit, "Production startup refused"):
                gateway.main()

    def test_dev_mode_requires_explicit_dev_bearer(self):
        with patch.dict(os.environ, {"GATEWAY_MODE": "development"}, clear=False), patch.object(gateway, "ADMIN_DEV_BEARER", ""):
            with self.assertRaisesRegex(RuntimeError, "ADMIN_DEV_BEARER is required"):
                gateway.create_server()

    def test_server_refuses_non_loopback_bind(self):
        with patch.dict(os.environ, {"GATEWAY_MODE": "development"}, clear=False), patch.object(gateway, "ADMIN_DEV_BEARER", "test-dev-bearer"):
            with self.assertRaisesRegex(ValueError, "must bind to loopback"):
                gateway.create_server(host="0.0.0.0")

    def test_default_bind_is_loopback(self):
        with patch.dict(os.environ, {"GATEWAY_MODE": "development"}, clear=False), patch.object(gateway, "ADMIN_DEV_BEARER", "test-dev-bearer"):
            instance = gateway.create_server(port=0)
            try:
                self.assertEqual(instance.server_address[0], "127.0.0.1")
            finally:
                instance.server_close()


if __name__ == "__main__":
    unittest.main()
