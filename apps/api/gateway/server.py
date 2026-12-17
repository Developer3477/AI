"""Small OpenAI-compatible HTTP surface; loopback bind is a security boundary."""
from __future__ import annotations

import hmac
import json
import os
import secrets
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .provider import OllamaProvider, ProviderError
from .storage import Storage, digest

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

    def _admin_authorized(self, request_id: str) -> bool:
        peer_ok = self._peer_is_loopback()
        auth = self.headers.get("Authorization", "")
        supplied = auth[7:] if auth.startswith("Bearer ") else ""
        accepted = bool(peer_ok and ADMIN_DEV_BEARER and hmac.compare_digest(digest(supplied), digest(ADMIN_DEV_BEARER)))
        try:
            self.storage.audit("owner" if accepted else "unknown", "auth.admin", {"accepted": accepted, "loopback_peer": peer_ok, "request_id": request_id})
        except Exception:
            self._error(503, "Audit unavailable; action denied", "server_error", "audit_unavailable", request_id)
            return False
        if not peer_ok or not ADMIN_DEV_BEARER:
            self._error(403, "Owner admin unavailable", "authentication_error", "admin_denied", request_id)
            return False
        if not accepted:
            self._error(401, "Owner authentication required", "authentication_error", "admin_auth_required", request_id)
            return False
        return True

    def do_POST(self):
        request_id = "req_" + uuid.uuid4().hex
        path = urlparse(self.path).path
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
    if os.environ.get("GATEWAY_MODE", "development").strip().lower() in {"prod", "production"}:
        raise RuntimeError("Production startup refused: owner WebAuthn + TOTP auth is not implemented")
    if not ADMIN_DEV_BEARER:
        raise RuntimeError("ADMIN_DEV_BEARER is required for the development-only admin API")
    host = host if host is not None else os.environ.get("GATEWAY_HOST", "127.0.0.1")
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("M0 server must bind to loopback")
    server = GatewayHTTPServer((host, port if port is not None else int(os.environ.get("GATEWAY_PORT", "8080"))), GatewayHandler)
    server.daemon_threads = True
    server.RequestHandlerClass.storage = storage or Storage(DB_PATH)
    server.RequestHandlerClass.provider = provider or OllamaProvider(
        os.environ.get("GATEWAY_OLLAMA_URL", "http://127.0.0.1:11434"), MODEL)
    return server


def main():
    if os.environ.get("GATEWAY_MODE", "development").strip().lower() in {"prod", "production"}:
        raise SystemExit("Production startup refused: owner WebAuthn + TOTP auth is not implemented")
    if not os.environ.get("ADMIN_DEV_BEARER", ""):
        raise SystemExit("Set ADMIN_DEV_BEARER to run the development-only admin API")
    server = create_server()
    print(f"GATEWAY listening on loopback port {server.server_port}; admin auth is bootstrap/dev-only")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
