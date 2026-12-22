"""SQLite persistence for GATEWAY's single-host slice."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ZERO_HASH = "0" * 64


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def canonical(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class _ClosingConnection(sqlite3.Connection):
    """Make ``with storage.connect()`` release the SQLite handle on all platforms."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


class Storage:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.path, timeout=15, isolation_level=None, factory=_ClosingConnection
        )
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=15000")
        return db

    def initialize(self) -> None:
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tenants (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, tier TEXT NOT NULL,
                    daily_token_limit INTEGER, created_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS api_keys (
                    id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id),
                    key_hash TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS reservations (
                    id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL REFERENCES tenants(id), request_id TEXT NOT NULL UNIQUE,
                    amount_tokens INTEGER NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL, state TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ledger (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, tenant_id TEXT NOT NULL,
                    request_id TEXT NOT NULL UNIQUE, provider TEXT NOT NULL, model TEXT NOT NULL,
                    input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
                    provider_cost_usd TEXT NOT NULL, billed_cost_usd TEXT NOT NULL,
                    cache_hit INTEGER NOT NULL, created_at TEXT NOT NULL,
                    prev_hash TEXT NOT NULL, hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
                    actor TEXT NOT NULL, action TEXT NOT NULL, detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS owner_auth_state (
                    id TEXT PRIMARY KEY CHECK(id='root'), owner_name TEXT NOT NULL,
                    bootstrap_hash TEXT, setup_state TEXT NOT NULL, totp_secret_enc TEXT,
                    totp_last_counter INTEGER NOT NULL DEFAULT -1,
                    totp_pending_hash TEXT, totp_pending_expires_at TEXT,
                    recovery_ticket_hash TEXT, recovery_ticket_expires_at TEXT, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS webauthn_credentials (
                    credential_id TEXT PRIMARY KEY, public_key BLOB NOT NULL,
                    sign_count INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS auth_challenges (
                    id TEXT PRIMARY KEY, challenge TEXT NOT NULL, purpose TEXT NOT NULL,
                    owner_name TEXT, session_hash TEXT, action TEXT,
                    created_at TEXT NOT NULL, expires_at TEXT NOT NULL, consumed INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS owner_sessions (
                    session_hash TEXT PRIMARY KEY, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS pending_logins (
                    token_hash TEXT PRIMARY KEY, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0, used INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS recovery_codes (
                    code_hash TEXT PRIMARY KEY, created_at TEXT NOT NULL, used_at TEXT
                );
                CREATE TABLE IF NOT EXISTS step_up_tokens (
                    token_hash TEXT PRIMARY KEY, session_hash TEXT NOT NULL, action TEXT NOT NULL,
                    created_at TEXT NOT NULL, expires_at TEXT NOT NULL, consumed INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_keys_hash ON api_keys(key_hash);
                CREATE INDEX IF NOT EXISTS idx_ledger_tenant_time ON ledger(tenant_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_reservations_tenant_state ON reservations(tenant_id, state, created_at);
            """)
            reservation_columns = {row["name"] for row in db.execute("PRAGMA table_info(reservations)")}
            if "expires_at" not in reservation_columns:
                # Existing development DBs receive a short forward-only migration.
                db.execute("ALTER TABLE reservations ADD COLUMN expires_at TEXT NOT NULL DEFAULT ''")
                db.execute("UPDATE reservations SET expires_at=created_at WHERE expires_at=''")
            owner_columns = {row["name"] for row in db.execute("PRAGMA table_info(owner_auth_state)")}
            for column, declaration in (("totp_pending_hash", "TEXT"), ("totp_pending_expires_at", "TEXT")):
                if column not in owner_columns:
                    db.execute(f"ALTER TABLE owner_auth_state ADD COLUMN {column} {declaration}")
        try:
            os.chmod(path=self.path, mode=0o600)
        except OSError:
            pass

    def bootstrap(self, owner_name: str = "Owner", free_name: str = "Free demo", free_limit: int = 1000) -> list[dict[str, str]]:
        """Create the sole owner and one low-cap FREE tenant; returns keys once."""
        db = self.connect()
        issued: list[dict[str, str]] = []
        try:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM tenants WHERE tier='OWNER'").fetchone()[0]:
                raise ValueError("owner already bootstrapped")
            for name, tier, limit in ((owner_name, "OWNER", None), (free_name, "FREE", free_limit)):
                tid = "ten_" + uuid.uuid4().hex
                key_id = "key_" + uuid.uuid4().hex
                raw = f"gw_{key_id}.{secrets.token_urlsafe(32)}"
                db.execute("INSERT INTO tenants(id,name,tier,daily_token_limit,created_at) VALUES(?,?,?,?,?)",
                           (tid, name, tier, limit, utc_now()))
                db.execute("INSERT INTO api_keys(id,tenant_id,key_hash,created_at) VALUES(?,?,?,?)",
                           (key_id, tid, digest(raw), utc_now()))
                issued.append({"tenant_id": tid, "name": name, "tier": tier, "key_id": key_id, "api_key": raw})
                self._audit(db, "bootstrap", "tenant.bootstrap", {"tenant_id": tid, "tier": tier})
            bootstrap_code = secrets.token_urlsafe(32)
            db.execute("INSERT INTO owner_auth_state(id,owner_name,bootstrap_hash,setup_state,created_at) VALUES('root',?,?,?,?)",
                       (owner_name, digest(bootstrap_code), "unconfigured", utc_now()))
            self._audit(db, "bootstrap", "owner.auth.bootstrap", {"state": "unconfigured"})
            issued.append({"type": "owner_bootstrap", "bootstrap_code": bootstrap_code})
            db.commit()
            return issued
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def issue_owner_bootstrap(self, owner_name: str = "Owner") -> str:
        """Offline/local operator action for upgrading a pre-auth dev database once."""
        code = secrets.token_urlsafe(32)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM tenants WHERE tier='OWNER' AND active=1").fetchone()[0] != 1:
                raise ValueError("exactly one active OWNER tenant is required")
            if db.execute("SELECT 1 FROM owner_auth_state WHERE id='root'").fetchone():
                raise ValueError("owner authentication bootstrap already issued")
            db.execute("INSERT INTO owner_auth_state(id,owner_name,bootstrap_hash,setup_state,created_at) VALUES('root',?,?,?,?)",
                       (owner_name, digest(code), "unconfigured", utc_now()))
            self._audit(db, "local-cli", "owner.auth.bootstrap", {"state": "unconfigured"})
            db.commit()
        return code

    @staticmethod
    def _chain_is_valid(db: sqlite3.Connection, table: str) -> bool:
        previous = ZERO_HASH
        for row in db.execute(f"SELECT * FROM {table} ORDER BY seq"):
            values = dict(row)
            chain_hash = values.pop("hash")
            values.pop("seq")
            if values.get("prev_hash") != previous or digest(canonical(values)) != chain_hash:
                return False
            previous = chain_hash
        return True

    @classmethod
    def _append_chain(cls, db: sqlite3.Connection, table: str, fields: dict[str, Any]) -> None:
        if not cls._chain_is_valid(db, table):
            raise RuntimeError(f"{table} integrity verification failed; append denied")
        last = db.execute(f"SELECT hash FROM {table} ORDER BY seq DESC LIMIT 1").fetchone()
        prev = last["hash"] if last else ZERO_HASH
        payload = {**fields, "prev_hash": prev}
        chain_hash = digest(canonical(payload))
        db.execute(
            f"INSERT INTO {table}({','.join(payload.keys())},hash) VALUES({','.join('?' for _ in range(len(payload)+1))})",
            (*payload.values(), chain_hash),
        )

    @classmethod
    def _audit(cls, db: sqlite3.Connection, actor: str, action: str, detail: dict[str, Any]) -> None:
        cls._append_chain(db, "audit", {
            "id": "aud_" + uuid.uuid4().hex, "actor": actor, "action": action,
            "detail_json": canonical(detail), "created_at": utc_now(),
        })

    def audit(self, actor: str, action: str, detail: dict[str, Any]) -> None:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._audit(db, actor, action, detail)
            db.commit()

    def authenticate(self, raw_key: str) -> dict[str, Any] | None:
        key_hash = digest(raw_key)
        key_id = None
        if raw_key.startswith("gw_key_") and "." in raw_key:
            key_id = raw_key[3:].split(".", 1)[0]
        with self.connect() as db:
            if key_id:
                row = db.execute("""SELECT t.id,t.name,t.tier,t.daily_token_limit FROM api_keys k
                    JOIN tenants t ON t.id=k.tenant_id WHERE k.id=? AND k.key_hash=? AND k.revoked=0 AND t.active=1""",
                                 (key_id, key_hash)).fetchone()
            else:
                # Backward-compatible verification for keys created by the early dev slice.
                row = db.execute("""SELECT t.id,t.name,t.tier,t.daily_token_limit FROM api_keys k
                    JOIN tenants t ON t.id=k.tenant_id WHERE k.key_hash=? AND k.revoked=0 AND t.active=1""",
                                 (key_hash,)).fetchone()
            return dict(row) if row else None

    def revoke_key(self, key_id: str, actor: str = "owner") -> bool:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT tenant_id,revoked FROM api_keys WHERE id=?", (key_id,)).fetchone()
            if not row or row["revoked"]:
                db.rollback()
                return False
            db.execute("UPDATE api_keys SET revoked=1 WHERE id=?", (key_id,))
            self._audit(db, actor, "key.revoke", {"key_id": key_id, "tenant_id": row["tenant_id"]})
            db.commit()
            return True

    def revoke_all_keys(self, actor: str = "owner") -> int:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("SELECT id,tenant_id FROM api_keys WHERE revoked=0 ORDER BY id").fetchall()
            db.execute("UPDATE api_keys SET revoked=1 WHERE revoked=0")
            self._audit(db, actor, "key.revoke_all", {"count": len(rows)})
            db.commit()
            return len(rows)

    def create_tenant(self, name: str, daily_limit: int, tier: str = "FREE") -> dict[str, str]:
        tid = "ten_" + uuid.uuid4().hex
        key_id = "key_" + uuid.uuid4().hex
        raw = f"gw_{key_id}.{secrets.token_urlsafe(32)}"
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO tenants(id,name,tier,daily_token_limit,created_at) VALUES(?,?,?,?,?)",
                       (tid, name, tier, daily_limit, utc_now()))
            db.execute("INSERT INTO api_keys(id,tenant_id,key_hash,created_at) VALUES(?,?,?,?)",
                       (key_id, tid, digest(raw), utc_now()))
            self._audit(db, "owner", "tenant.create", {"tenant_id": tid, "tier": tier, "daily_token_limit": daily_limit})
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
        return {"tenant_id": tid, "name": name, "tier": tier, "daily_token_limit": daily_limit, "key_id": key_id, "api_key": raw}

    def tenants(self) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute("SELECT id,name,tier,daily_token_limit,created_at,active FROM tenants ORDER BY created_at").fetchall()
            return [dict(row) for row in rows]

    def delete_tenant(self, tenant_id: str, actor: str = "owner") -> dict[str, Any] | None:
        """Soft-delete a tenant, preserving ledger/audit history and disabling all credentials."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id,tier,active FROM tenants WHERE id=?", (tenant_id,)).fetchone()
            if not row or row["tier"] == "OWNER" or not row["active"]:
                db.rollback()
                return None
            keys = db.execute("SELECT COUNT(*) FROM api_keys WHERE tenant_id=? AND revoked=0", (tenant_id,)).fetchone()[0]
            db.execute("UPDATE tenants SET active=0 WHERE id=?", (tenant_id,))
            db.execute("UPDATE api_keys SET revoked=1 WHERE tenant_id=?", (tenant_id,))
            db.execute("UPDATE reservations SET state='released' WHERE tenant_id=? AND state='reserved'", (tenant_id,))
            self._audit(db, actor, "tenant.delete", {"tenant_id": tenant_id, "revoked_keys": keys})
            db.commit()
            return {"tenant_id": tenant_id, "deleted": True, "revoked_keys": keys}

    def set_spend_cap(self, tenant_id: str, daily_limit: int, actor: str = "owner") -> bool:
        if isinstance(daily_limit, bool) or not isinstance(daily_limit, int) or not 1 <= daily_limit <= 10_000_000:
            raise ValueError("daily spend cap must be between 1 and 10000000 tokens")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            tenant = db.execute("SELECT tier,active,daily_token_limit FROM tenants WHERE id=?", (tenant_id,)).fetchone()
            if not tenant or not tenant["active"] or tenant["tier"] == "OWNER":
                db.rollback()
                return False
            previous = tenant["daily_token_limit"]
            db.execute("UPDATE tenants SET daily_token_limit=? WHERE id=?", (daily_limit, tenant_id))
            self._audit(db, actor, "spend_cap.change", {"tenant_id": tenant_id, "previous": previous, "daily_token_limit": daily_limit})
            db.commit()
            return True

    def reserve(self, tenant_id: str, request_id: str, amount: int) -> str:
        db = self.connect()
        rid = "res_" + uuid.uuid4().hex
        try:
            db.execute("BEGIN IMMEDIATE")
            tenant = db.execute("SELECT daily_token_limit FROM tenants WHERE id=? AND active=1", (tenant_id,)).fetchone()
            if not tenant:
                raise PermissionError("tenant inactive")
            limit = tenant["daily_token_limit"]
            now = datetime.now(timezone.utc)
            now_text = now.isoformat(timespec="milliseconds")
            expired = db.execute("UPDATE reservations SET state='expired' WHERE tenant_id=? AND state='reserved' AND expires_at<=?", (tenant_id, now_text)).rowcount
            if expired:
                self._audit(db, "system", "reservation.expired", {"tenant_id": tenant_id, "count": expired})
            if limit is not None:
                day = now.date().isoformat()
                used = db.execute("SELECT COALESCE(SUM(input_tokens+output_tokens),0) FROM ledger WHERE tenant_id=? AND substr(created_at,1,10)=?", (tenant_id, day)).fetchone()[0]
                pending = db.execute("SELECT COALESCE(SUM(amount_tokens),0) FROM reservations WHERE tenant_id=? AND state='reserved' AND expires_at>? AND substr(created_at,1,10)=?", (tenant_id, now_text, day)).fetchone()[0]
                if used + pending + amount > limit:
                    raise OverflowError("daily token quota exceeded")
            expiry = (now + timedelta(minutes=15)).isoformat(timespec="milliseconds")
            db.execute("INSERT INTO reservations(id,tenant_id,request_id,amount_tokens,created_at,expires_at,state) VALUES(?,?,?,?,?,?,?)", (rid, tenant_id, request_id, amount, now_text, expiry, "reserved"))
            db.commit()
            return rid
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def release(self, reservation_id: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE reservations SET state='released' WHERE id=? AND state='reserved'", (reservation_id,))

    def settle(self, reservation_id: str, *, tenant_id: str, request_id: str, provider: str,
               model: str, input_tokens: int, output_tokens: int, cache_hit: bool = False) -> dict[str, Any]:
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            reservation = db.execute("SELECT * FROM reservations WHERE id=? AND state='reserved'", (reservation_id,)).fetchone()
            if not reservation:
                raise RuntimeError("reservation is not active")
            if input_tokens < 0 or output_tokens < 0 or input_tokens + output_tokens > reservation["amount_tokens"]:
                raise RuntimeError("actual usage exceeded the pre-call reservation")
            fields = {
                "id": "led_" + uuid.uuid4().hex, "tenant_id": tenant_id, "request_id": request_id,
                "provider": provider, "model": model, "input_tokens": input_tokens, "output_tokens": output_tokens,
                "provider_cost_usd": "0", "billed_cost_usd": "0", "cache_hit": int(cache_hit), "created_at": reservation["created_at"],
            }
            self._append_chain(db, "ledger", fields)
            db.execute("UPDATE reservations SET state='settled' WHERE id=?", (reservation_id,))
            self._audit(db, tenant_id, "inference.settled", {"request_id": request_id, "provider": provider, "model": model, "tokens": input_tokens + output_tokens})
            db.commit()
            return fields
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def usage(self, tenant_id: str) -> dict[str, Any]:
        with self.connect() as db:
            rows = db.execute("SELECT request_id,provider,model,input_tokens,output_tokens,provider_cost_usd,billed_cost_usd,cache_hit,created_at FROM ledger WHERE tenant_id=? ORDER BY seq DESC LIMIT 100", (tenant_id,)).fetchall()
            return {"tenant_id": tenant_id, "records": [dict(row) for row in rows]}

    def verify_chain(self, table: str) -> bool:
        if table not in {"ledger", "audit"}:
            raise ValueError("unsupported chain")
        with self.connect() as db:
            return self._chain_is_valid(db, table)
