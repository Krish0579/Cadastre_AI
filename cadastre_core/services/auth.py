"""Authentication & role-based access control.

Users are stored in the SQLite registry with PBKDF2-HMAC-SHA256 password
hashes (200k iterations, per-user salt). Four roles, lowest to highest:

  viewer(0)    read-only workspace
  surveyor(1)  + ingestion, COGO, parcel operations, map editing
  officer(2)   + case triage, deed issuance
  admin(3)     + user management, demo reset, everything

Demo credentials are seeded on first run and surfaced on the login card;
production deployments must rotate them (see `set_password`).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Any, Dict, Optional, Tuple

from cadastre_core.services import store

ROLE_LEVEL: Dict[str, int] = {"viewer": 0, "surveyor": 1, "officer": 2, "admin": 3}

_DEMO_USERS = [
    ("admin", "Site Administrator", "admin", "Admin@123"),
    ("officer", "Revenue Officer", "officer", "Officer@123"),
    ("surveyor", "Field Surveyor", "surveyor", "Survey@123"),
    ("viewer", "Public Viewer", "viewer", "View@123"),
]


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()


def seed_demo_users() -> None:
    """Create the demo users if the table is empty."""
    with store._connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
    if count:
        return
    for username, name, role, password in _DEMO_USERS:
        create_user(username, name, role, password)


def create_user(username: str, name: str, role: str, password: str) -> None:
    if role not in ROLE_LEVEL:
        raise ValueError(f"Unknown role: {role}")
    salt = secrets.token_hex(16)
    with store._LOCK, store._connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO users (username, name, role, salt, pw_hash) VALUES (?,?,?,?,?)",
            (username, name, role, salt, _hash(password, salt)),
        )


def set_password(username: str, password: str) -> bool:
    salt = secrets.token_hex(16)
    with store._LOCK, store._connect() as conn:
        cur = conn.execute(
            "UPDATE users SET salt = ?, pw_hash = ? WHERE username = ?",
            (salt, _hash(password, salt), username),
        )
    return cur.rowcount > 0


def authenticate(username: str, password: str) -> Optional[Dict[str, Any]]:
    """Return {'username','name','role'} on success, None otherwise."""
    with store._connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip().lower(),)).fetchone()
    if row is None:
        seed_demo_users()
        with store._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip().lower(),)).fetchone()
    if row is None:
        return None
    try:
        ok = hmac.compare_digest(_hash(password, row["salt"]), row["pw_hash"])
    except Exception:
        return None
    if not ok:
        return None
    return {"username": row["username"], "name": row["name"], "role": row["role"]}


def list_users() -> Tuple[list, list]:
    with store._connect() as conn:
        rows = conn.execute("SELECT username, name, role FROM users ORDER BY username").fetchall()
    return [dict(r) for r in rows], list(ROLE_LEVEL)


def can(role: Optional[str], required: str) -> bool:
    """True when `role` meets or exceeds the required role level."""
    if role is None or required not in ROLE_LEVEL:
        return False
    return ROLE_LEVEL.get(role, -1) >= ROLE_LEVEL[required]


seed_demo_users()
