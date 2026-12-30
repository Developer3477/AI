"""Synthetic-only tests for the owner-run M0 verifier harness.

These tests validate verifier mechanics and output hygiene. The synthetic local
Ollama endpoint is never evidence of target-host inference.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class M0VerifierHarnessTests(unittest.TestCase):
    def test_verifier_uses_disposable_state_and_redacts_output(self):
        model = "synthetic-verifier-model:test-only"

        class OllamaStub(BaseHTTPRequestHandler):
            def do_GET(self):
                body = json.dumps({"models": [{"name": model, "model": model}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                body = json.dumps({
                    "model": model,
                    "message": {"content": "synthetic response"},
                    "prompt_eval_count": 4,
                    "eval_count": 5,
                }).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        with tempfile.TemporaryDirectory() as temp_dir:
            protected_db = Path(temp_dir) / "must-not-change.sqlite3"
            protected_marker = b"operator-db-marker"
            protected_db.write_bytes(protected_marker)
            test_master = "never-print-test-master-7c2d"
            test_bearer = "never-print-test-bearer-4a91"
            server = ThreadingHTTPServer(("127.0.0.1", 0), OllamaStub)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            environment = os.environ.copy()
            environment.update({
                "GATEWAY_DB": str(protected_db),
                "GATEWAY_MASTER_KEY": test_master,
                "ADMIN_DEV_BEARER": test_bearer,
                "GATEWAY_OLLAMA_URL": f"http://127.0.0.1:{server.server_port}",
                "GATEWAY_OLLAMA_MODEL": model,
            })
            repo_root = Path(__file__).resolve().parents[1]
            try:
                completed = subprocess.run(
                    [sys.executable, str(repo_root / "scripts" / "verify_m0_automatable.py")],
                    cwd=repo_root, env=environment, capture_output=True, text=True, timeout=45,
                )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=3)

            lines = completed.stdout.splitlines()
            self.assertEqual(completed.returncode, 0, "synthetic verifier harness should pass")
            self.assertEqual(len(lines), 7)
            self.assertTrue(all(line.startswith("PASS:") for line in lines))
            self.assertEqual(completed.stderr, "")
            self.assertNotIn(test_master, completed.stdout + completed.stderr)
            self.assertNotIn(test_bearer, completed.stdout + completed.stderr)
            self.assertEqual(protected_db.read_bytes(), protected_marker)
            self.assertIn("provider/model/cache provenance", completed.stdout)
            self.assertIn("usage and ledger/audit chains", completed.stdout)
            self.assertIn("disposable master-key rotation", completed.stdout)


if __name__ == "__main__":
    unittest.main()
