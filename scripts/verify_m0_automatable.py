#!/usr/bin/env python3
"""Owner-run M0 checks using a disposable database and ephemeral test credentials.

Run from the repository root with the project virtual environment. This script
never reads or writes the configured GATEWAY_DB; it overrides database and auth
settings before importing GATEWAY, and removes the temporary database on exit.
"""
from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import secrets
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

DEFAULT_MODEL = "qwen2.5:0.5b"
CHECKS = (
    "live Ollama check",
    "GATEWAY startup",
    "provider/model/cache provenance",
    "usage and ledger/audit chains",
    "cap denial",
    "prompt redaction",
    "disposable master-key rotation",
)


def _request(url: str, *, method: str = "GET", key: str | None = None,
             body: dict | None = None, timeout: float = 180.0):
    data = None if body is None else json.dumps(body, separators=(",", ":")).encode("utf-8")
    headers = {}
    if key:
        headers["Authorization"] = "Bearer " + key
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(4 * 1024 * 1024)
            return response.status, response.headers, json.loads(raw)
    except HTTPError as exc:
        try:
            payload = json.loads(exc.read(1024 * 1024))
        except Exception:
            payload = {}
        return exc.code, exc.headers, payload


def _ephemeral_master_key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii").rstrip("=")


def _installed_model(ollama_url: str, model: str) -> bool:
    # OllamaProvider validates that the endpoint is root-path loopback HTTP only.
    from apps.api.gateway.provider import OllamaProvider

    provider = OllamaProvider(ollama_url, model, timeout=5)
    status, _, payload = _request(provider.base_url + "/api/tags", timeout=5)
    if status != 200 or not isinstance(payload, dict):
        return False
    available = payload.get("models")
    if not isinstance(available, list):
        return False
    return any(isinstance(item, dict) and model in {item.get("name"), item.get("model")}
               for item in available)


def _rotation_test_passes() -> bool:
    """Exercise the disposable DB restart test without exposing its test output."""
    from tests.security.test_webauthn_virtual_authenticator import WebAuthnFlowTests

    suite = unittest.TestSuite([
        WebAuthnFlowTests(
            "test_master_secret_rotation_rewraps_and_new_key_totp_login_after_restart"
        )
    ])
    result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
    return result.testsRun == 1 and not result.skipped and not result.failures and not result.errors


def run_checks() -> tuple[dict[str, tuple[bool, str]], bool]:
    results: dict[str, tuple[bool, str]] = {
        name: (False, "check did not complete") for name in CHECKS
    }
    original_env = {key: os.environ.get(key) for key in (
        "GATEWAY_DB", "GATEWAY_MODE", "ADMIN_DEV_BEARER", "GATEWAY_MASTER_KEY",
        "GATEWAY_HOST", "GATEWAY_PORT", "GATEWAY_OLLAMA_URL", "GATEWAY_OLLAMA_MODEL",
        "GATEWAY_MAX_REQUEST_BYTES", "GATEWAY_MAX_OUTPUT_TOKENS",
    )}
    test_root = Path(tempfile.mkdtemp(prefix="gateway-m0-verify-")).resolve()
    db_path = test_root / "disposable.sqlite3"
    server = None
    thread = None
    log_capture = io.StringIO()
    sentinel = "M0_PROMPT_REDACTION_TEST_" + secrets.token_hex(20)
    model = original_env["GATEWAY_OLLAMA_MODEL"] or DEFAULT_MODEL
    ollama_url = original_env["GATEWAY_OLLAMA_URL"] or "http://127.0.0.1:11434"
    generated_bearer = "verify-only-" + secrets.token_urlsafe(32)

    try:
        # These overrides isolate all service and authentication state. Never
        # inherit the operator's database, bearer, or master key into this run.
        os.environ.update({
            "GATEWAY_DB": str(db_path),
            "GATEWAY_MODE": "development",
            "ADMIN_DEV_BEARER": generated_bearer,
            "GATEWAY_MASTER_KEY": _ephemeral_master_key(),
            "GATEWAY_HOST": "127.0.0.1",
            "GATEWAY_PORT": "0",
            "GATEWAY_OLLAMA_URL": ollama_url,
            "GATEWAY_OLLAMA_MODEL": model,
            "GATEWAY_MAX_REQUEST_BYTES": "1048576",
            "GATEWAY_MAX_OUTPUT_TOKENS": "64",
        })

        from apps.api.gateway.provider import OllamaProvider
        from apps.api.gateway.storage import Storage
        from apps.api.gateway import server as gateway

        # Provider constructor enforces loopback-only upstream configuration.
        # If an operator has an invalid/non-loopback URL configured, mark it as
        # a failure and use only the safe default loopback endpoint for cleanup
        # checks; never attempt a connection to the invalid endpoint.
        configured_url_ok = True
        try:
            provider = OllamaProvider(ollama_url, model)
        except Exception:
            configured_url_ok = False
            provider = OllamaProvider("http://127.0.0.1:11434", model)
        try:
            ollama_ok = configured_url_ok and _installed_model(ollama_url, model)
        except Exception:
            ollama_ok = False
        results["live Ollama check"] = (
            ollama_ok,
            "loopback Ollama and configured model available" if ollama_ok
            else "local Ollama unavailable or configured model absent",
        )

        store = Storage(str(db_path))
        issued = store.bootstrap(free_limit=10_000)
        inference_key = issued[1]["api_key"]
        # The OWNER API key and bootstrap code remain ephemeral and are not used
        # or printed. A separate generated low-cap tenant tests admission denial.
        low_cap = store.create_tenant("M0 verifier cap test", 1)
        if db_path.parent != test_root or not db_path.name.endswith("disposable.sqlite3"):
            raise RuntimeError("disposable DB boundary check failed")

        with contextlib.redirect_stdout(log_capture), contextlib.redirect_stderr(log_capture):
            server = gateway.create_server("127.0.0.1", 0, storage=store, provider=provider)
            if server.server_address[0] not in {"127.0.0.1", "::1"}:
                raise RuntimeError("non-loopback server bind")
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            startup_ok = False
            try:
                for _ in range(50):
                    if thread.is_alive():
                        try:
                            status, _, _ = _request(base + "/healthz", timeout=1)
                            startup_ok = status == 200
                            if startup_ok:
                                break
                        except (URLError, TimeoutError, OSError):
                            time.sleep(0.1)
                    else:
                        break
                results["GATEWAY startup"] = (
                    startup_ok,
                    "loopback service running with disposable DB" if startup_ok
                    else "loopback service did not become healthy",
                )

                model_list_ok = False
                if startup_ok:
                    try:
                        status, _, payload = _request(base + "/v1/models", key=inference_key, timeout=5)
                        model_list_ok = (status == 200 and isinstance(payload.get("data"), list)
                                         and any(row.get("id") == model for row in payload["data"]
                                                 if isinstance(row, dict)))
                    except Exception:
                        model_list_ok = False

                inference_ok = False
                provenance_ok = False
                usage_ok = False
                request_id = None
                if startup_ok and ollama_ok and model_list_ok:
                    try:
                        status, headers, response = _request(
                            base + "/v1/chat/completions", method="POST", key=inference_key,
                            body={"model": model,
                                  "messages": [{"role": "user", "content": sentinel}],
                                  "max_tokens": 24, "temperature": 0},
                        )
                        inference_ok = status == 200
                        request_id = response.get("id") if isinstance(response, dict) else None
                        gateway_meta = response.get("gateway", {}) if isinstance(response, dict) else {}
                        provenance_ok = bool(
                            inference_ok
                            and response.get("model") == model
                            and gateway_meta.get("provider") == "ollama"
                            and gateway_meta.get("model") == model
                            and gateway_meta.get("cache_hit") is False
                            and headers.get("X-Gateway-Provider") == "ollama"
                            and headers.get("X-Gateway-Model") == model
                            and headers.get("X-Gateway-Cache") == "miss"
                        )
                        if inference_ok and request_id:
                            usage_status, _, usage = _request(base + "/v1/usage", key=inference_key, timeout=5)
                            records = usage.get("records", []) if isinstance(usage, dict) else []
                            matching = [row for row in records if row.get("request_id") == request_id]
                            api_usage = response.get("usage", {})
                            ledger_ok = False
                            with store.connect() as db:
                                row = db.execute(
                                    "SELECT provider,model,input_tokens,output_tokens,cache_hit,provider_cost_usd "
                                    "FROM ledger WHERE request_id=?", (request_id,)
                                ).fetchone()
                                actions = {r[0] for r in db.execute("SELECT action FROM audit")}
                                ledger_ok = bool(
                                    row and row["provider"] == "ollama" and row["model"] == model
                                    and row["cache_hit"] == 0 and row["provider_cost_usd"] == "0"
                                    and row["input_tokens"] == api_usage.get("prompt_tokens")
                                    and row["output_tokens"] == api_usage.get("completion_tokens")
                                )
                            usage_ok = bool(
                                usage_status == 200 and len(matching) == 1 and ledger_ok
                                and matching[0].get("provider") == "ollama"
                                and matching[0].get("model") == model
                                and matching[0].get("cache_hit") == 0
                                and matching[0].get("input_tokens") == api_usage.get("prompt_tokens")
                                and matching[0].get("output_tokens") == api_usage.get("completion_tokens")
                                and "inference.settled" in actions
                                and store.verify_chain("ledger") and store.verify_chain("audit")
                            )
                    except Exception:
                        inference_ok = provenance_ok = usage_ok = False

                results["provider/model/cache provenance"] = (
                    provenance_ok,
                    "provider=ollama; configured model matched; cache=miss" if provenance_ok
                    else "live response provenance was not verified",
                )
                results["usage and ledger/audit chains"] = (
                    usage_ok,
                    "usage reconciled; ledger and audit chains valid" if usage_ok
                    else "live usage reconciliation or chain verification failed",
                )

                cap_ok = False
                if startup_ok:
                    try:
                        cap_status, _, cap_response = _request(
                            base + "/v1/chat/completions", method="POST", key=low_cap["api_key"],
                            body={"model": model,
                                  "messages": [{"role": "user", "content": "cap admission check"}],
                                  "max_tokens": 2, "temperature": 0}, timeout=10,
                        )
                        with store.connect() as db:
                            cap_audited = db.execute(
                                "SELECT 1 FROM audit WHERE action='quota.denied' LIMIT 1"
                            ).fetchone() is not None
                            cap_has_ledger = db.execute(
                                "SELECT 1 FROM ledger WHERE tenant_id=? LIMIT 1", (low_cap["tenant_id"],)
                            ).fetchone() is not None
                        cap_ok = (cap_status == 429 and cap_audited and not cap_has_ledger
                                  and isinstance(cap_response, dict)
                                  and cap_response.get("error", {}).get("code") == "daily_quota_exceeded"
                                  and store.verify_chain("ledger") and store.verify_chain("audit"))
                    except Exception:
                        cap_ok = False
                results["cap denial"] = (
                    cap_ok,
                    "HTTP 429; quota denial audited before inference" if cap_ok
                    else "daily cap denial did not produce the expected audited HTTP 429",
                )
            finally:
                if server is not None:
                    server.shutdown()
                    server.server_close()
                if thread is not None:
                    thread.join(timeout=5)

        # Scan the captured server output and every file in this run's disposable
        # directory, including SQLite WAL/SHM files, for the unique prompt marker.
        prompt_absent = sentinel.encode("utf-8") not in log_capture.getvalue().encode("utf-8")
        for file_path in test_root.rglob("*"):
            if file_path.is_file():
                try:
                    if sentinel.encode("utf-8") in file_path.read_bytes():
                        prompt_absent = False
                except OSError:
                    prompt_absent = False
        results["prompt redaction"] = (
            bool(inference_ok and prompt_absent),
            "sentinel absent from server logs and disposable DB files" if inference_ok and prompt_absent
            else "inference unavailable or prompt sentinel found in logs/database",
        )

    except BaseException:
        # Preserve completed checks, but continue to the independent disposable
        # rotation test after service cleanup. Diagnostics stay suppressed.
        for name in CHECKS:
            if results[name] == (False, "check did not complete"):
                results[name] = (False, "verification step aborted; diagnostics redacted")
    finally:
        if server is not None:
            try:
                server.server_close()
            except Exception:
                pass
        for key, value in original_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        # TemporaryDirectory cleanup is explicit so files are removed before
        # success/failure output is emitted.
        import shutil
        shutil.rmtree(test_root, ignore_errors=True)

    try:
        rotation_ok = _rotation_test_passes()
    except Exception:
        rotation_ok = False
    results["disposable master-key rotation"] = (
        rotation_ok,
        "new key ready; old key rejected; virtual passkey/TOTP restart test passed" if rotation_ok
        else "disposable rotation/restart test failed",
    )
    return results, all(passed for passed, _ in results.values())


def main() -> int:
    try:
        results, ok = run_checks()
    except BaseException:
        # Deliberately suppress exception text, which could contain operator input.
        for name in CHECKS:
            print(f"FAIL: {name} (verification aborted; diagnostics redacted)")
        return 1
    for name, (passed, evidence) in results.items():
        print(f"{'PASS' if passed else 'FAIL'}: {name} ({evidence})")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
