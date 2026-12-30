"""Small OpenAI-compatible HTTP surface; loopback bind is a security boundary."""
from __future__ import annotations

import hmac
import json
import os
import secrets
import uuid
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .provider import OllamaProvider, ProviderError
from .storage import Storage, digest
from .owner_auth import OwnerAuthenticator, OwnerAuthError

DB_PATH = os.environ.get("GATEWAY_DB", "./state/gateway.sqlite3")
ADMIN_DEV_BEARER = os.environ.get("ADMIN_DEV_BEARER", "")
MODEL = os.environ.get("GATEWAY_OLLAMA_MODEL", "qwen2.5:0.5b")
MAX_REQUEST_BYTES = int(os.environ.get("GATEWAY_MAX_REQUEST_BYTES", "1048576"))
MAX_OUTPUT_TOKENS = int(os.environ.get("GATEWAY_MAX_OUTPUT_TOKENS", "2048"))


def estimate_tokens(messages: list[dict]) -> int:
    # Admission upper bound rather than a tokenizer estimate: UTF-8 bytes plus
    # fixed chat-template headroom. Actual model counts are recorded on settlement.
    return max(1, sum(len(message["content"].encode("utf-8")) + 32 for message in messages))


class GatewayHTTPServer(ThreadingHTTPServer):
    # Absorb the bounded local burst used by concurrent quota reservations.
    # This is not a substitute for production queue/concurrency governance.
    request_queue_size = 128


class GatewayHandler(BaseHTTPRequestHandler):
    server_version = "Gateway/0.1"
    storage: Storage
    provider: object

    def log_message(self, fmt, *args):
        # Do not log URL query strings, request bodies, credentials, or model output.
        print("gateway_http", self.address_string(), self.command, self.path.split("?", 1)[0], args[1] if len(args) > 1 else "")

    def _send(self, status: int, payload: dict, request_id: str | None = None, headers: dict | None = None):
        body = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        if request_id:
            self.send_header("X-Request-Id", request_id)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status: int, message: str, kind: str, code: str, request_id: str):
        self._send(status, {"error": {"message": message, "type": kind, "code": code}}, request_id)

    def _json_body(self, request_id: str) -> dict | None:
        raw_length = self.headers.get("Content-Length", "")
        try:
            length = int(raw_length)
        except ValueError:
            self._error(400, "Content-Length is required", "invalid_request_error", "invalid_length", request_id)
            return None
        if length < 0 or length > MAX_REQUEST_BYTES:
            self._error(413, "Request body exceeds configured limit", "invalid_request_error", "request_too_large", request_id)
            return None
        try:
            data = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._error(400, "Malformed JSON", "invalid_request_error", "invalid_json", request_id)
            return None
        if not isinstance(data, dict):
            self._error(400, "JSON object required", "invalid_request_error", "invalid_body", request_id)
            return None
        return data

    def _peer_is_loopback(self) -> bool:
        import ipaddress
        try:
            return ipaddress.ip_address(self.client_address[0]).is_loopback
        except ValueError:
            return False

    def _tenant(self, request_id: str):
        auth = self.headers.get("Authorization", "")
        raw = auth[7:] if auth.startswith("Bearer ") else ""
        tenant = self.storage.authenticate(raw) if raw else None
        # Auth is audited; if audit storage fails, deny the request.
        try:
            self.storage.audit(tenant["id"] if tenant else "unknown", "auth.inference", {"accepted": bool(tenant), "request_id": request_id})
        except Exception:
            return None
        return tenant

    def do_GET(self):
        request_id = "req_" + uuid.uuid4().hex
        path = urlparse(self.path).path
        if path in {"/admin", "/admin/", "/admin.js"}:
            if not self._peer_is_loopback():
                return self._error(403, "Local owner UI only", "authentication_error", "loopback_required", request_id)
            name = "index.html" if path in {"/admin", "/admin/"} else "admin.js"
            content_type = "text/html; charset=utf-8" if name.endswith(".html") else "text/javascript; charset=utf-8"
            file_path = Path(__file__).resolve().parents[2] / "admin" / name
            try:
                body = file_path.read_bytes()
            except OSError:
                return self._error(404, "Owner UI not installed", "invalid_request_error", "not_found", request_id)
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/healthz":
            return self._send(200, {"status": "ok"}, request_id)
        if path == "/readyz":
            try:
                if not self.storage.verify_chain("audit") or not self.storage.verify_chain("ledger"):
                    raise RuntimeError("integrity check failed")
                return self._send(200, {"status": "ready"}, request_id)
            except Exception:
                return self._error(503, "Storage unavailable", "server_error", "not_ready", request_id)
        if path == "/v1/models":
            tenant = self._tenant(request_id)
            if not tenant:
                return self._error(401, "Invalid API key", "authentication_error", "invalid_api_key", request_id)
            return self._send(200, {"object": "list", "data": [{"id": MODEL, "object": "model", "owned_by": "local"}]}, request_id)
        if path == "/v1/usage":
            tenant = self._tenant(request_id)
            if not tenant:
                return self._error(401, "Invalid API key", "authentication_error", "invalid_api_key", request_id)
            return self._send(200, self.storage.usage(tenant["id"]), request_id)
        if path.startswith("/admin/api/"):
            if not self._admin_authorized(request_id):
                return
            if path == "/admin/api/tenants":
                return self._send(200, {"data": self.storage.tenants()}, request_id)
        return self._error(404, "Not found", "invalid_request_error", "not_found", request_id)

    def _bearer(self) -> str:
        auth = self.headers.get("Authorization", "")
        return auth[7:] if auth.startswith("Bearer ") else ""

    def _auth_origin_ok(self) -> bool:
        origin = self.headers.get("Origin", "")
        host = self.headers.get("Host", "").lower()
        expected = self.owner_auth.origin
        return self._peer_is_loopback() and origin == expected and host == urlparse(expected).netloc.lower()

    def _admin_authorized(self, request_id: str) -> bool:
        peer_ok = self._peer_is_loopback()
        supplied = self._bearer()
        mode = os.environ.get("GATEWAY_MODE", "development").strip().lower()
        session_hash = self.owner_auth.session_hash(supplied) if supplied else None
        dev_ok = mode not in {"prod", "production"} and bool(ADMIN_DEV_BEARER) and hmac.compare_digest(digest(supplied), digest(ADMIN_DEV_BEARER))
        accepted = bool(peer_ok and (session_hash or dev_ok))
        self.admin_session_token = supplied if session_hash else None
        try:
            self.storage.audit("owner" if accepted else "unknown", "auth.admin", {"accepted": accepted, "loopback_peer": peer_ok, "request_id": request_id})
        except Exception:
            self._error(503, "Audit unavailable; action denied", "server_error", "audit_unavailable", request_id)
            return False
        if not accepted:
            self._error(401, "Owner authentication required", "authentication_error", "admin_auth_required", request_id)
            return False
        return True

    def _owner_auth_post(self, path: str, request_id: str) -> bool:
        if not self._auth_origin_ok():
            try:
                self.storage.audit("unknown", "owner.auth.origin_denied", {"route": path, "request_id": request_id})
            except Exception:
                self._error(503, "Audit unavailable; authentication denied", "server_error", "audit_unavailable", request_id)
                return True
            self._error(403, "Owner authentication is localhost-origin only", "authentication_error", "origin_denied", request_id)
            return True
        data = self._json_body(request_id)
        if data is None:
            return True
        try:
            if path == "/admin/api/auth/register/options":
                result = self.owner_auth.registration_options(data.get("bootstrap_code", ""), data.get("owner_name", ""))
                return self._send(200, result, request_id)
            if path == "/admin/api/auth/register/verify":
                result = self.owner_auth.verify_registration(data.get("challenge_id", ""), data.get("credential", {}))
                return self._send(200, result, request_id)
            if path == "/admin/api/auth/totp/confirm":
                recovery = self.owner_auth.confirm_totp(data.get("totp_enrollment_token", ""), data.get("code", ""))
                return self._send(200, {"recovery_code": recovery, "shown_once": True}, request_id)
            if path == "/admin/api/auth/login/options":
                return self._send(200, self.owner_auth.login_options(), request_id)
            if path == "/admin/api/auth/login/verify":
                token = self.owner_auth.verify_passkey_login(data.get("challenge_id", ""), data.get("credential", {}))
                return self._send(200, {"pending_totp": token}, request_id)
            if path == "/admin/api/auth/login/totp":
                token = self.owner_auth.verify_login_totp(data.get("pending_totp", ""), data.get("code", ""))
                return self._send(200, {"session_token": token, "expires_in": 900}, request_id)
            if path == "/admin/api/auth/recover":
                ticket = self.owner_auth.recover(data.get("recovery_code", ""))
                return self._send(200, {"reenrollment_ticket": ticket, "expires_in": 600}, request_id)
            if path == "/admin/api/auth/step-up/options":
                result = self.owner_auth.stepup_options(self._bearer(), data.get("action", ""))
                return self._send(200, result, request_id)
            if path == "/admin/api/auth/step-up/verify":
                token = self.owner_auth.verify_stepup(self._bearer(), data.get("challenge_id", ""), data.get("credential", {}))
                return self._send(200, {"step_up_token": token, "expires_in": 90}, request_id)
            if path == "/admin/api/auth/logout":
                session_hash = self.owner_auth.session_hash(self._bearer())
                if not session_hash:
                    raise OwnerAuthError("session expired")
                with self.storage.connect() as db:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute("UPDATE owner_sessions SET revoked=1 WHERE session_hash=?", (session_hash,))
                    self.storage._audit(db, "owner", "owner.logout", {})
                    db.commit()
                return self._send(200, {"logged_out": True}, request_id)
            return self._error(404, "Not found", "invalid_request_error", "not_found", request_id)
        except OwnerAuthError:
            try:
                self.storage.audit("unknown", "owner.auth.denied", {"route": path, "request_id": request_id})
            except Exception:
                return self._error(503, "Audit unavailable; authentication denied", "server_error", "audit_unavailable", request_id)
            return self._error(401, "Owner authentication ceremony denied", "authentication_error", "owner_auth_denied", request_id)
        except Exception:
            try:
                self.storage.audit("unknown", "owner.auth.error", {"route": path, "request_id": request_id})
            except Exception:
                return self._error(503, "Audit unavailable; authentication denied", "server_error", "audit_unavailable", request_id)
            return self._error(503, "Owner authentication unavailable", "server_error", "owner_auth_unavailable", request_id)

    def _owner_destructive_post(self, path: str, request_id: str) -> bool:
        if not self._admin_authorized(request_id):
            return True
        session_token = self.admin_session_token
        if not session_token:
            self._error(403, "Development bearer cannot authorize destructive actions", "authentication_error", "step_up_required", request_id)
            return True
        operation = None
        target_id = None
        body = None
        if path == "/admin/api/keys/revoke-all":
            operation = "key.revoke_all"
        elif path.startswith("/admin/api/keys/") and path.endswith("/revoke"):
            operation = "key.revoke"
            target_id = path.removeprefix("/admin/api/keys/").removesuffix("/revoke").strip("/")
            if not target_id.startswith("key_") or "/" in target_id:
                self._error(404, "Key not found", "invalid_request_error", "key_not_found", request_id)
                return True
        elif path.startswith("/admin/api/tenants/") and path.endswith("/delete"):
            operation = "tenant.delete"
            target_id = path.removeprefix("/admin/api/tenants/").removesuffix("/delete").strip("/")
        elif path.startswith("/admin/api/tenants/") and path.endswith("/spend-cap"):
            operation = "spend_cap.change"
            target_id = path.removeprefix("/admin/api/tenants/").removesuffix("/spend-cap").strip("/")
            body = self._json_body(request_id)
            if body is None:
                return True
        elif path == "/admin/api/security/master-secret/rotate":
            operation = "master_secret.rotate"
            body = self._json_body(request_id)
            if body is None:
                return True
            from .owner_auth import OwnerAuthError, _master_key
            try:
                _master_key(body.get("new_master_key", ""))
            except OwnerAuthError:
                self._error(400, "A valid new 32-byte master key is required", "invalid_request_error", "invalid_master_key", request_id)
                return True
        elif path == "/admin/api/security/audit/disable":
            operation = "audit.disable"
        else:
            return False
        if target_id is not None:
            is_tenant_action = operation in {"tenant.delete", "spend_cap.change"}
            expected_prefix = "ten_" if is_tenant_action else "key_"
            if not target_id.startswith(expected_prefix) or "/" in target_id:
                self._error(404, "Target not found", "invalid_request_error", "not_found", request_id)
                return True
        if operation == "spend_cap.change":
            limit = body.get("daily_token_limit")
            if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 10_000_000:
                self._error(400, "daily_token_limit must be an integer between 1 and 10000000", "invalid_request_error", "invalid_spend_cap", request_id)
                return True
        stepup = self.headers.get("X-Owner-Step-Up", "")
        if not self.owner_auth.consume_stepup(stepup, session_token, operation):
            self._error(403, "Fresh action-bound passkey step-up required", "authentication_error", "step_up_denied", request_id)
            return True
        if operation == "key.revoke_all":
            count = self.storage.revoke_all_keys()
            self._send(200, {"revoked": count}, request_id)
            return True
        if operation == "key.revoke":
            if not self.storage.revoke_key(target_id):
                self._error(404, "Key not found or already revoked", "invalid_request_error", "key_not_found", request_id)
                return True
            self._send(200, {"key_id": target_id, "revoked": True}, request_id)
            return True
        if operation == "tenant.delete":
            result = self.storage.delete_tenant(target_id)
            if result is None:
                self._error(404, "Tenant not found, inactive, or protected", "invalid_request_error", "tenant_not_found", request_id)
                return True
            self._send(200, result, request_id)
            return True
        if operation == "spend_cap.change":
            if not self.storage.set_spend_cap(target_id, limit):
                self._error(404, "Tenant not found, inactive, or protected", "invalid_request_error", "tenant_not_found", request_id)
                return True
            self._send(200, {"tenant_id": target_id, "daily_token_limit": limit}, request_id)
            return True
        if operation == "master_secret.rotate":
            try:
                self.owner_auth.rotate_master_key(body["new_master_key"])
            except Exception:
                self._error(409, "Master-secret rotation failed; verify owner state and current configured key", "server_error", "master_secret_rotation_failed", request_id)
                return True
            self._send(200, {"rotated": True, "restart_requires_secret_store_update": True}, request_id)
            return True
        if operation == "audit.disable":
            try:
                self.storage.audit("owner", "owner.audit_disable.prohibited", {"request_id": request_id})
            except Exception:
                self._error(503, "Audit unavailable; security operation denied", "server_error", "audit_unavailable", request_id)
                return True
            self._error(403, "Audit disable/pause is prohibited", "invalid_request_error", "audit_disable_prohibited", request_id)
            return True
        return True

    def do_POST(self):
        request_id = "req_" + uuid.uuid4().hex
        path = urlparse(self.path).path
        if path.startswith("/admin/api/auth/"):
            return self._owner_auth_post(path, request_id)
        if (path.startswith("/admin/api/keys/") or path.startswith("/admin/api/tenants/")
                or path.startswith("/admin/api/security/")):
            handled = self._owner_destructive_post(path, request_id)
            if handled:
                return
        if path.startswith("/admin/api/"):
            if not self._admin_authorized(request_id):
                return
            if path == "/admin/api/tenants":
                data = self._json_body(request_id)
                if data is None:
                    return
                name, limit = data.get("name"), data.get("daily_token_limit")
                if not isinstance(name, str) or not name.strip() or len(name) > 100 or not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 10_000_000:
                    return self._error(400, "Valid name and daily_token_limit are required", "invalid_request_error", "invalid_tenant", request_id)
                try:
                    tenant = self.storage.create_tenant(name.strip(), limit)
                except Exception:
                    return self._error(503, "Tenant creation failed", "server_error", "storage_error", request_id)
                return self._send(201, tenant, request_id)
            return self._error(404, "Not found", "invalid_request_error", "not_found", request_id)
        if path != "/v1/chat/completions":
            return self._error(404, "Not found", "invalid_request_error", "not_found", request_id)
        tenant = self._tenant(request_id)
        if not tenant:
            return self._error(401, "Invalid API key", "authentication_error", "invalid_api_key", request_id)
        data = self._json_body(request_id)
        if data is None:
            return
        messages = data.get("messages")
        if not isinstance(messages, list) or not messages or len(messages) > 100:
            return self._error(400, "messages must be a non-empty array (maximum 100)", "invalid_request_error", "invalid_messages", request_id)
        for message in messages:
            if not isinstance(message, dict) or message.get("role") not in {"system", "user", "assistant"} or not isinstance(message.get("content"), str):
                return self._error(400, "Only text system, user, and assistant messages are supported", "invalid_request_error", "invalid_messages", request_id)
        requested_model = data.get("model", MODEL)
        if requested_model not in {MODEL, "local"}:
            return self._error(400, "Only the configured local model is available", "invalid_request_error", "model_not_found", request_id)
        max_tokens = data.get("max_tokens", 256)
        temperature = data.get("temperature", 0.7)
        if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or not 1 <= max_tokens <= MAX_OUTPUT_TOKENS or not isinstance(temperature, (float, int)) or isinstance(temperature, bool) or not 0 <= temperature <= 2:
            return self._error(400, "Invalid max_tokens or temperature", "invalid_request_error", "invalid_parameters", request_id)
        # Reject tools/structured/multimodal/streaming until correctly implemented.
        unsupported = set(data) - {"model", "messages", "max_tokens", "temperature"}
        if unsupported or data.get("stream"):
            return self._error(400, "Unsupported request option", "invalid_request_error", "unsupported_option", request_id)
        estimate = estimate_tokens(messages) + max_tokens
        try:
            reservation_id = self.storage.reserve(tenant["id"], request_id, estimate)
        except OverflowError:
            try:
                self.storage.audit(tenant["id"], "quota.denied", {"request_id": request_id, "reservation_tokens": estimate})
            except Exception:
                return self._error(503, "Audit unavailable; request denied", "server_error", "audit_unavailable", request_id)
            return self._error(429, "Daily token quota exceeded", "quota_error", "daily_quota_exceeded", request_id)
        except Exception:
            return self._error(503, "Unable to reserve usage; request denied", "server_error", "reservation_failed", request_id)
        try:
            completion = self.provider.complete(messages, max_tokens, float(temperature))
            input_tokens = completion.input_tokens or estimate_tokens(messages)
            output_tokens = completion.output_tokens or max(1, (len(completion.text) + 3) // 4)
            self.storage.settle(reservation_id, tenant_id=tenant["id"], request_id=request_id,
                                provider="ollama", model=completion.model, input_tokens=input_tokens,
                                output_tokens=output_tokens)
        except ProviderError:
            self.storage.release(reservation_id)
            try:
                self.storage.audit(tenant["id"], "inference.failed", {"request_id": request_id, "reason": "provider_unavailable"})
            except Exception:
                return self._error(503, "Audit unavailable; request denied", "server_error", "audit_unavailable", request_id)
            return self._error(503, "Local model provider is unavailable", "server_error", "provider_unavailable", request_id)
        except Exception:
            self.storage.release(reservation_id)
            try:
                self.storage.audit(tenant["id"], "inference.failed", {"request_id": request_id, "reason": "settlement_failed"})
            except Exception:
                return self._error(503, "Audit unavailable; request denied", "server_error", "audit_unavailable", request_id)
            return self._error(503, "Usage settlement failed; request denied", "server_error", "settlement_failed", request_id)
        headers = {"X-Gateway-Provider": "ollama", "X-Gateway-Model": completion.model, "X-Gateway-Cache": "miss"}
        return self._send(200, {
            "id": request_id, "object": "chat.completion", "created": int(__import__("time").time()), "model": completion.model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": completion.text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": input_tokens, "completion_tokens": output_tokens, "total_tokens": input_tokens + output_tokens},
            "gateway": {"request_id": request_id, "provider": "ollama", "model": completion.model, "cache_hit": False, "estimated_cost_usd": 0},
        }, request_id, headers)


def create_server(host: str | None = None, port: int | None = None, storage: Storage | None = None, provider=None):
    mode = os.environ.get("GATEWAY_MODE", "development").strip().lower()
    dev_mode = mode not in {"prod", "production"}
    dev_bearer = os.environ.get("ADMIN_DEV_BEARER", ADMIN_DEV_BEARER)
    if dev_mode and not dev_bearer:
        raise RuntimeError("ADMIN_DEV_BEARER is required for the development-only admin API")
    if not dev_mode and dev_bearer:
        raise RuntimeError("Production startup refused: ADMIN_DEV_BEARER is configured")
    host = host if host is not None else os.environ.get("GATEWAY_HOST", "127.0.0.1")
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("M0 server must bind to loopback")
    store = storage or Storage(DB_PATH)
    configured_port = port if port is not None else int(os.environ.get("GATEWAY_PORT", "8080"))
    server = GatewayHTTPServer((host, configured_port), GatewayHandler)
    server.daemon_threads = True
    origin = os.environ.get("GATEWAY_ORIGIN", f"http://localhost:{server.server_port}")
    owner_auth = OwnerAuthenticator(store, rp_id=os.environ.get("GATEWAY_RP_ID", "localhost"),
                                    origin=origin, master_key=os.environ.get("GATEWAY_MASTER_KEY"))
    if not dev_mode:
        try:
            ready = owner_auth.production_ready()
        except Exception as exc:
            server.server_close()
            raise RuntimeError("Production startup requires enrolled WebAuthn + TOTP owner and usable GATEWAY_MASTER_KEY") from exc
        if not ready:
            server.server_close()
            raise RuntimeError("Production startup requires enrolled WebAuthn + TOTP owner and GATEWAY_MASTER_KEY")
    server.RequestHandlerClass.storage = store
    server.RequestHandlerClass.owner_auth = owner_auth
    server.RequestHandlerClass.provider = provider or OllamaProvider(
        os.environ.get("GATEWAY_OLLAMA_URL", "http://127.0.0.1:11434"), MODEL)
    return server


def main():
    mode = os.environ.get("GATEWAY_MODE", "development").strip().lower()
    if mode not in {"prod", "production"} and not os.environ.get("ADMIN_DEV_BEARER", ""):
        raise SystemExit("Set ADMIN_DEV_BEARER for development, or configure enrolled owner auth for production")
    if mode in {"prod", "production"} and os.environ.get("ADMIN_DEV_BEARER", ""):
        raise SystemExit("Production startup refused: ADMIN_DEV_BEARER is configured")
    server = create_server()
    auth_mode = "passkey + TOTP" if mode in {"prod", "production"} else "development-only bearer + localhost enrollment"
    print(f"GATEWAY listening on loopback port {server.server_port}; admin auth mode: {auth_mode}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
