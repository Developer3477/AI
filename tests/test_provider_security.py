import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from apps.api.gateway.provider import OllamaProvider, ProviderError


class RedirectHandler(BaseHTTPRequestHandler):
    target_url = "http://127.0.0.1/should-not-be-reached"

    def do_POST(self):
        self.send_response(302)
        self.send_header("Location", self.target_url)
        self.end_headers()

    def log_message(self, *args):
        pass


class CaptureHandler(BaseHTTPRequestHandler):
    hits = 0

    def do_POST(self):
        type(self).hits += 1
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


class ProviderSecurityTests(unittest.TestCase):
    def test_remote_provider_endpoint_is_rejected(self):
        for url in ("https://api.example.com", "http://169.254.169.254", "http://192.168.1.8", "file:///etc/passwd", "http://127.0.0.1/proxy"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                OllamaProvider(url)

    def test_provider_redirect_is_not_followed(self):
        target = HTTPServer(("127.0.0.1", 0), CaptureHandler)
        RedirectHandler.target_url = f"http://127.0.0.1:{target.server_port}/steal"
        CaptureHandler.hits = 0
        redirect = HTTPServer(("127.0.0.1", 0), RedirectHandler)
        threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in (target, redirect)]
        for thread in threads: thread.start()
        try:
            provider = OllamaProvider(f"http://127.0.0.1:{redirect.server_port}", timeout=2)
            with self.assertRaises(ProviderError):
                provider.complete([{"role": "user", "content": "private"}], 10, 0.0)
            self.assertEqual(CaptureHandler.hits, 0)
        finally:
            for server in (redirect, target):
                server.shutdown()
                server.server_close()
            for thread in threads: thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
