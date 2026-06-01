"""SQLite storage for Plaid access tokens (encrypted) and cached month data."""
import os
import sqlite3
import json
from cryptography.fernet import Fernet
import base64
import hashlib

DB_PATH = os.environ.get("DB_PATH", "finance.db")


def _fernet() -> Fernet:
    secret = os.environ.get("SECRET_KEY")
    if not secret:
        raise RuntimeError("SECRET_KEY env var required for token encryption")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
    return Fernet(key)


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS plaid_items (
                item_id TEXT PRIMARY KEY,
                institution TEXT,
                access_token_enc BLOB NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS month_cache (
                month_key TEXT PRIMARY KEY,
                data_json TEXT NOT NULL,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS income_history (
                month_key TEXT PRIMARY KEY,
                amount REAL NOT NULL,
                detected_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """
        )


def save_access_token(item_id: str, access_token: str, institution: str = "") -> None:
    enc = _fernet().encrypt(access_token.encode())
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO plaid_items (item_id, institution, access_token_enc) VALUES (?, ?, ?)",
            (item_id, institution, enc),
        )


def get_all_access_tokens() -> list[dict]:
    f = _fernet()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT item_id, institution, access_token_enc FROM plaid_items"
        ).fetchall()
    return [
        {
            "item_id": r["item_id"],
            "institution": r["institution"],
            "access_token": f.decrypt(r["access_token_enc"]).decode(),
        }
        for r in rows
    ]


def save_month_cache(month_key: str, data: dict) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO month_cache (month_key, data_json, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
            (month_key, json.dumps(data)),
        )


def get_month_cache(month_key: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT data_json FROM month_cache WHERE month_key = ?", (month_key,)
        ).fetchone()
    return json.loads(row["data_json"]) if row else None


def save_income(month_key: str, amount: float) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO income_history (month_key, amount) VALUES (?, ?)",
            (month_key, amount),
        )


def get_latest_income() -> float | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT amount FROM income_history ORDER BY month_key DESC LIMIT 1"
        ).fetchone()
    return row["amount"] if row else None


def get_income(month_key: str) -> float | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT amount FROM income_history WHERE month_key = ?", (month_key,)
        ).fetchone()
    return row["amount"] if row else None
