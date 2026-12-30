from __future__ import annotations
import json
import os
import sqlite3
import tempfile
import threading
import unittest
import io
from datetime import datetime, timedelta, timezone
from contextlib import redirect_stdout
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from apps.api.gateway.provider import Completion, ProviderError
from apps.api.gateway.server import create_server, GatewayHandler
import apps.api.gateway.server as gateway_server
from apps.api.gateway.storage import Storage, digest


class FakeProvider:
    def __init__(self, fail=False):
        self.fail = fail

    def complete(self, messages, max_tokens, temperature):
        if self.fail:
            raise ProviderError("offline")
        return Completion("local answer", "test-local", 5, 3)


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp.name, "state.sqlite")
        self.store = Storage(self.db_path)
        self.keys = self.store.bootstrap(free_limit=100)
        self.owner_key = self.keys[0]["api_key"]
        self.free = self.keys[1]
        self.owner_token = "local-test-only-token"
        self.patcher = patch.object(gateway_server, "ADMIN_DEV_BEARER", self.owner_token)
        self.patcher.start()
        self.server = create_server("127.0.0.1", 0, self.store, FakeProvider())
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.patcher.stop()
        self.temp.cleanup()

    def request(self, path, *, key=None, body=None, method=None, extra_headers=None):
        data = None if body is None else json.dumps(body).encode()
        headers = dict(extra_headers or {})
        if key:
            headers["Authorization"] = "Bearer " + key
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=3) as response:
                return response.status, response.headers, json.loads(response.read())
        except HTTPError as exc:
            return exc.code, exc.headers, json.loads(exc.read())

    def test_connect_context_closes_database_handle(self):
        connection = self.store.connect()
        with connection as db:
            self.assertEqual(db.execute("SELECT 1").fetchone()[0], 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")

    def issue_stepup(self, action, session, token):
        now = datetime.now(timezone.utc)
        with self.store.connect() as db:
            db.execute("INSERT INTO owner_sessions(session_hash,created_at,expires_at) VALUES(?,?,?)",
                       (digest(session), now.isoformat(), (now + timedelta(minutes=10)).isoformat()))
            db.execute("INSERT INTO step_up_tokens(token_hash,session_hash,action,created_at,expires_at) VALUES(?,?,?,?,?)",
                       (digest(token), digest(session), action, now.isoformat(), (now + timedelta(seconds=60)).isoformat()))

    def test_no_wildcard_cors_headers(self):
        status, headers, _ = self.request("/healthz")
        self.assertEqual(status, 200)
        self.assertIsNone(headers.get("Access-Control-Allow-Origin"))

    def test_auth_and_tenant_scope(self):
        status, _, result = self.request("/v1/models")
        self.assertEqual(status, 401)
        self.assertEqual(result["error"]["code"], "invalid_api_key")
        status, _, result = self.request("/v1/models", key=self.free["api_key"])
        self.assertEqual(status, 200)
        status, _, result = self.request("/v1/usage", key=self.free["api_key"])
        self.assertEqual(result["tenant_id"], self.free["tenant_id"])

    def test_owner_enrollment_options_are_origin_bound(self):
        port = self.server.server_port
        url_origin = f"http://localhost:{port}"
        payload = {"bootstrap_code": self.keys[2]["bootstrap_code"], "owner_name": "Owner Test"}
        status, _, result = self.request("/admin/api/auth/register/options", body=payload, method="POST",
                                         extra_headers={"Origin": "http://attacker.example", "Host": f"localhost:{port}"})
        self.assertEqual(status, 403)
        status, _, result = self.request("/admin/api/auth/register/options", body=payload, method="POST",
                                         extra_headers={"Origin": url_origin, "Host": f"localhost:{port}"})
        self.assertEqual(status, 200, result)
        self.assertIn("challenge", result["options"])

    def test_admin_requires_owner_secret(self):
        status, _, _ = self.request("/admin/api/tenants", key=self.free["api_key"])
        self.assertEqual(status, 401)
        status, _, result = self.request("/admin/api/tenants", key=self.owner_token)
        self.assertEqual(status, 200)
        self.assertEqual(len(result["data"]), 2)

    def test_tenant_delete_requires_action_stepup_and_preserves_history(self):
        tenant_id = self.free["tenant_id"]
        settled = self.store.reserve(tenant_id, "delete-history", 1)
        self.store.settle(settled, tenant_id=tenant_id, request_id="delete-history", provider="ollama",
                          model="test-model", input_tokens=0, output_tokens=1)
        pending = self.store.reserve(tenant_id, "delete-pending", 1)
        path = f"/admin/api/tenants/{tenant_id}/delete"
        status, _, _ = self.request(path, key=self.owner_token, body={}, method="POST")
        self.assertEqual(status, 403)
        session, token = "tenant-delete-session", "tenant-delete-stepup"
        self.issue_stepup("tenant.delete", session, token)
        status, _, result = self.request(path, key=session, body={}, method="POST",
                                         extra_headers={"X-Owner-Step-Up": token})
        self.assertEqual(status, 200, result)
        self.assertTrue(result["deleted"])
        self.assertIsNone(self.store.authenticate(self.free["api_key"]))
        with self.store.connect() as db:
            tenant = db.execute("SELECT active FROM tenants WHERE id=?", (tenant_id,)).fetchone()
            key = db.execute("SELECT revoked FROM api_keys WHERE tenant_id=?", (tenant_id,)).fetchone()
            reservation = db.execute("SELECT state FROM reservations WHERE id=?", (pending,)).fetchone()
            retained_ledger = db.execute("SELECT COUNT(*) FROM ledger WHERE tenant_id=? AND request_id='delete-history'", (tenant_id,)).fetchone()[0]
            self.assertEqual((tenant[0], key[0], reservation[0], retained_ledger), (0, 1, "released", 1))
        owner_path = f"/admin/api/tenants/{self.keys[0]['tenant_id']}/delete"
        session2, token2 = "protected-delete-session", "protected-delete-stepup"
        self.issue_stepup("tenant.delete", session2, token2)
        status, _, _ = self.request(owner_path, key=session2, body={}, method="POST",
                                    extra_headers={"X-Owner-Step-Up": token2})
        self.assertEqual(status, 404)
        self.assertIsNotNone(self.store.authenticate(self.owner_key))
        self.assertTrue(self.store.verify_chain("audit"))

    def test_spend_cap_change_requires_action_stepup_and_audits(self):
        tenant_id = self.free["tenant_id"]
        path = f"/admin/api/tenants/{tenant_id}/spend-cap"
        status, _, _ = self.request(path, key=self.owner_token, body={"daily_token_limit": 20}, method="POST")
        self.assertEqual(status, 403)
        session, token = "cap-change-session", "cap-change-stepup"
        self.issue_stepup("spend_cap.change", session, token)
        status, _, result = self.request(path, key=session, body={"daily_token_limit": 20}, method="POST",
                                         extra_headers={"X-Owner-Step-Up": token})
        self.assertEqual(status, 200, result)
        tenant = next(row for row in self.store.tenants() if row["id"] == tenant_id)
        self.assertEqual(tenant["daily_token_limit"], 20)
        quota_status, _, _ = self.request("/v1/chat/completions", key=self.free["api_key"], body={
            "messages": [{"role": "user", "content": "small"}], "max_tokens": 50
        })
        self.assertEqual(quota_status, 429, "updated cap must take effect before provider inference")
        with self.store.connect() as db:
            self.assertIn("spend_cap.change", [r[0] for r in db.execute("SELECT action FROM audit")])
        invalid_session, invalid_token = "invalid-cap-session", "invalid-cap-stepup"
        self.issue_stepup("spend_cap.change", invalid_session, invalid_token)
        status, _, _ = self.request(path, key=invalid_session, body={"daily_token_limit": True}, method="POST",
                                    extra_headers={"X-Owner-Step-Up": invalid_token})
        self.assertEqual(status, 400)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT consumed FROM step_up_tokens WHERE token_hash=?", (digest(invalid_token),)).fetchone()[0], 0)

    def test_audit_disable_is_forbidden_even_with_matching_stepup(self):
        session, token = "audit-disable-session", "audit-disable-stepup"
        status, _, _ = self.request("/admin/api/security/audit/disable", key=self.owner_token, body={}, method="POST")
        self.assertEqual(status, 403)
        self.issue_stepup("audit.disable", session, token)
        status, _, result = self.request("/admin/api/security/audit/disable", key=session, body={}, method="POST",
                                         extra_headers={"X-Owner-Step-Up": token})
        self.assertEqual(status, 403)
        self.assertEqual(result["error"]["code"], "audit_disable_prohibited")
        self.assertTrue(self.store.verify_chain("audit"))
        with self.store.connect() as db:
            self.assertIn("owner.audit_disable.prohibited", [r[0] for r in db.execute("SELECT action FROM audit")])

    def test_master_rotation_route_requires_matching_stepup(self):
        path = "/admin/api/security/master-secret/rotate"
        session, token = "master-rotation-session", "master-rotation-stepup"
        new_key = __import__("base64").urlsafe_b64encode(b"N" * 32).decode().rstrip("=")
        status, _, _ = self.request(path, key=self.owner_token, body={"new_master_key": new_key}, method="POST")
        self.assertEqual(status, 403)
        self.issue_stepup("master_secret.rotate", session, token)
        output = io.StringIO()
        with redirect_stdout(output):
            status, _, result = self.request(path, key=session, body={"new_master_key": new_key}, method="POST",
                                             extra_headers={"X-Owner-Step-Up": token})
        # This fixture has no enrolled TOTP seed, so the protected operation must fail closed.
        self.assertEqual(status, 409, result)
        self.assertNotIn(new_key, output.getvalue(), "request logs must never contain the submitted secret")
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT consumed FROM step_up_tokens WHERE token_hash=?", (digest(token),)).fetchone()[0], 1)
            self.assertNotIn(new_key, repr([tuple(row) for row in db.execute("SELECT detail_json FROM audit")]))

    def test_admin_create_audited(self):
        status, _, result = self.request("/admin/api/tenants", key=self.owner_token,
                                         body={"name": "New free", "daily_token_limit": 50}, method="POST")
        self.assertEqual(status, 201)
        self.assertTrue(result["api_key"].startswith("gw_"))
        self.assertTrue(self.store.verify_chain("audit"))
        with self.store.connect() as db:
            rows = db.execute("SELECT action FROM audit").fetchall()
            self.assertIn("tenant.create", [r[0] for r in rows])

    def test_key_revoke_requires_stepup_and_blocks_key_immediately(self):
        key_id = self.free["key_id"]
        path = f"/admin/api/keys/{key_id}/revoke"
        status, _, _ = self.request(path, key=self.owner_token, body={}, method="POST")
        self.assertEqual(status, 403, "dev bearer alone cannot perform destructive admin action")
        session = "owner-session-for-test"
        stepup = "step-up-for-test"
        now = datetime.now(timezone.utc)
        with self.store.connect() as db:
            db.execute("INSERT INTO owner_sessions(session_hash,created_at,expires_at) VALUES(?,?,?)",
                       (digest(session), now.isoformat(), (now + timedelta(minutes=10)).isoformat()))
            db.execute("INSERT INTO step_up_tokens(token_hash,session_hash,action,created_at,expires_at) VALUES(?,?,?,?,?)",
                       (digest(stepup), digest(session), "key.revoke", now.isoformat(), (now + timedelta(seconds=60)).isoformat()))
        status, _, result = self.request(path, key=session, body={}, method="POST",
                                         extra_headers={"X-Owner-Step-Up": stepup})
        self.assertEqual(status, 200, result)
        self.assertIsNone(self.store.authenticate(self.free["api_key"]))
        status, _, _ = self.request("/v1/models", key=self.free["api_key"])
        self.assertEqual(status, 401)
        with self.store.connect() as db:
            actions = [row[0] for row in db.execute("SELECT action FROM audit")]
        self.assertIn("key.revoke", actions)

    def test_revoke_all_requires_fresh_stepup_and_disables_every_key(self):
        session, stepup = "session-all-test", "stepup-all-test"
        now = datetime.now(timezone.utc)
        with self.store.connect() as db:
            db.execute("INSERT INTO owner_sessions(session_hash,created_at,expires_at) VALUES(?,?,?)",
                       (digest(session), now.isoformat(), (now + timedelta(minutes=10)).isoformat()))
            db.execute("INSERT INTO step_up_tokens(token_hash,session_hash,action,created_at,expires_at) VALUES(?,?,?,?,?)",
                       (digest(stepup), digest(session), "key.revoke_all", now.isoformat(), (now + timedelta(seconds=60)).isoformat()))
        status, _, denied = self.request("/admin/api/keys/revoke-all", key=session, body={}, method="POST")
        self.assertEqual(status, 403)
        self.assertEqual(denied["error"]["code"], "step_up_denied")
        status, _, result = self.request("/admin/api/keys/revoke-all", key=session, body={}, method="POST",
                                         extra_headers={"X-Owner-Step-Up": stepup})
        self.assertEqual(status, 200, result)
        self.assertEqual(result["revoked"], 2)
        self.assertIsNone(self.store.authenticate(self.owner_key))
        self.assertIsNone(self.store.authenticate(self.free["api_key"]))
        with self.store.connect() as db:
            actions = [row[0] for row in db.execute("SELECT action FROM audit")]
        self.assertIn("key.revoke_all", actions)

    def test_admin_rejects_remote_peer(self):
        handler = object.__new__(GatewayHandler)
        handler.client_address = ("10.2.3.4", 1234)
        self.assertFalse(handler._peer_is_loopback())
        handler.client_address = ("127.0.0.1", 1234)
        self.assertTrue(handler._peer_is_loopback())

    def test_local_chat_settles_provenance_and_usage(self):
        status, headers, result = self.request("/v1/chat/completions", key=self.free["api_key"], body={
            "messages": [{"role": "user", "content": "hello"}], "max_tokens": 20
        }, method="POST")
        self.assertEqual(status, 200)
        self.assertEqual(result["choices"][0]["message"]["content"], "local answer")
        self.assertEqual(result["gateway"]["provider"], "ollama")
        self.assertEqual(headers["X-Gateway-Cache"], "miss")
        self.assertTrue(self.store.verify_chain("ledger"))
        status, _, usage = self.request("/v1/usage", key=self.free["api_key"])
        self.assertEqual(len(usage["records"]), 1)
        self.assertEqual(usage["records"][0]["provider_cost_usd"], "0")

    def test_quota_denial_is_audited_before_provider(self):
        limited = self.store.create_tenant("tiny", 5)
        status, _, result = self.request("/v1/chat/completions", key=limited["api_key"], body={
            "messages": [{"role": "user", "content": "hello"}], "max_tokens": 20
        }, method="POST")
        self.assertEqual(status, 429)
        self.assertEqual(result["error"]["code"], "daily_quota_exceeded")
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ledger WHERE tenant_id=?", (limited["tenant_id"],)).fetchone()[0], 0)
            self.assertIn("quota.denied", [row[0] for row in db.execute("SELECT action FROM audit")])

    def test_provider_failure_releases_reservation(self):
        self.server.RequestHandlerClass.provider = FakeProvider(fail=True)
        status, _, _ = self.request("/v1/chat/completions", key=self.free["api_key"], body={
            "messages": [{"role": "user", "content": "hello"}], "max_tokens": 10
        }, method="POST")
        self.assertEqual(status, 503)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT state FROM reservations").fetchone()[0], "released")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ledger").fetchone()[0], 0)

    def test_expired_reservation_is_reclaimed_and_audited(self):
        with self.store.connect() as db:
            db.execute("INSERT INTO reservations(id,tenant_id,request_id,amount_tokens,created_at,expires_at,state) VALUES(?,?,?,?,?,?,?)",
                       ("old", self.free["tenant_id"], "old-request", 90, "2020-01-01T00:00:00+00:00", "2020-01-01T00:15:00+00:00", "reserved"))
        self.store.reserve(self.free["tenant_id"], "new-request", 90)
        with self.store.connect() as db:
            states = dict(db.execute("SELECT id,state FROM reservations"))
            actions = [row[0] for row in db.execute("SELECT action FROM audit")]
        self.assertEqual(states["old"], "expired")
        self.assertIn("reservation.expired", actions)

    def test_quota_reservation_is_atomic(self):
        tiny = self.store.create_tenant("race", 10)
        barrier = threading.Barrier(8)
        outcomes = []
        lock = threading.Lock()
        def reserve(i):
            barrier.wait()
            try:
                self.store.reserve(tiny["tenant_id"], f"race-{i}", 7)
                value = "ok"
            except OverflowError:
                value = "blocked"
            with lock:
                outcomes.append(value)
        threads = [threading.Thread(target=reserve, args=(i,)) for i in range(8)]
        for thread in threads: thread.start()
        for thread in threads: thread.join()
        self.assertEqual(outcomes.count("ok"), 1)
        self.assertEqual(outcomes.count("blocked"), 7)

    def test_parallel_http_requests_cannot_exceed_daily_cap(self):
        limited = self.store.create_tenant("parallel", 120)
        count = 24
        barrier = threading.Barrier(count)
        def invoke(_):
            barrier.wait()
            return self.request("/v1/chat/completions", key=limited["api_key"], body={
                "messages": [{"role": "user", "content": "race"}], "max_tokens": 20
            }, method="POST")[0]
        with ThreadPoolExecutor(max_workers=count) as pool:
            statuses = list(pool.map(invoke, range(count)))
        self.assertIn(429, statuses)
        with self.store.connect() as db:
            total = db.execute("SELECT COALESCE(SUM(input_tokens+output_tokens),0) FROM ledger WHERE tenant_id=?", (limited["tenant_id"],)).fetchone()[0]
        self.assertLessEqual(total, 120)

    def test_ledger_chain_detects_tampering(self):
        rid = self.store.reserve(self.free["tenant_id"], "tamper", 10)
        self.store.settle(rid, tenant_id=self.free["tenant_id"], request_id="tamper", provider="local", model="m", input_tokens=2, output_tokens=1)
        self.assertTrue(self.store.verify_chain("ledger"))
        with self.store.connect() as db:
            db.execute("UPDATE ledger SET model='forged'")
        self.assertFalse(self.store.verify_chain("ledger"))

    def test_audit_chain_detects_tampering(self):
        self.store.audit("owner", "test", {"ok": True})
        self.assertTrue(self.store.verify_chain("audit"))
        with self.store.connect() as db:
            db.execute("UPDATE audit SET action='forged' WHERE seq=1")
        self.assertFalse(self.store.verify_chain("audit"))
        with self.assertRaises(RuntimeError):
            self.store.audit("owner", "must-not-append", {})

    def test_api_key_is_not_persisted(self):
        with self.store.connect() as db:
            persisted = db.execute("SELECT key_hash FROM api_keys").fetchall()
        self.assertNotIn(self.free["api_key"], [r[0] for r in persisted])
        self.assertTrue(all(len(r[0]) == 64 for r in persisted))

    def test_prompt_not_persisted(self):
        secret_prompt = "distinctive confidential prompt 981247"
        output = io.StringIO()
        with redirect_stdout(output):
            self.request("/v1/chat/completions", key=self.free["api_key"], body={
                "messages": [{"role": "user", "content": secret_prompt}], "max_tokens": 10
            }, method="POST")
        self.assertNotIn(secret_prompt, output.getvalue())
        with self.store.connect() as db:
            for table in ("audit", "ledger", "reservations", "tenants", "api_keys"):
                for row in db.execute(f"SELECT * FROM {table}"):
                    self.assertNotIn(secret_prompt, repr(tuple(row)))

    def test_unsupported_streaming_and_model_rejected(self):
        status, _, _ = self.request("/v1/chat/completions", key=self.free["api_key"], body={
            "messages": [{"role": "user", "content": "x"}], "stream": True
        }, method="POST")
        self.assertEqual(status, 400)
        status, _, _ = self.request("/v1/chat/completions", key=self.free["api_key"], body={
            "model": "remote-paid", "messages": [{"role": "user", "content": "x"}]
        }, method="POST")
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
