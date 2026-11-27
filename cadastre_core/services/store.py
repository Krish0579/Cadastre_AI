"""SQLite persistence layer.

Durable, multi-session storage for the deed registry (with a tamper-evident
hash chain), the operations audit trail, the officer review queue, users and
the working parcel fabric. stdlib-only (sqlite3) so it runs anywhere; swap
for PostGIS in production by keeping this module's interface.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from typing import Any, Dict, List, Optional

from datetime import datetime, timezone

_DB_PATH = os.environ.get("CADASTREAI_DB", os.path.join("data", "cadastreai.db"))
_LOCK = threading.Lock()


def _get_db_path() -> str:
    return os.environ.get("CADASTREAI_DB", _DB_PATH)


def _connect() -> sqlite3.Connection:
    p = _get_db_path()
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    conn = sqlite3.connect(p, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.row_factory = sqlite3.Row
    # Ensure schema exists on connection
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS deeds (
            digest TEXT PRIMARY KEY,
            parcel_id TEXT NOT NULL,
            survey_no TEXT,
            owner TEXT,
            area_ha REAL,
            payload TEXT NOT NULL,
            prev_digest TEXT,
            signature TEXT,
            issued TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            time TEXT NOT NULL,
            action TEXT NOT NULL,
            detail TEXT
        );
        CREATE TABLE IF NOT EXISTS queue (
            case_id TEXT PRIMARY KEY,
            survey_no TEXT,
            issue TEXT,
            area_m2 REAL,
            priority TEXT,
            status TEXT,
            created TEXT
        );
        CREATE TABLE IF NOT EXISTS fabric (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            parcels_geojson TEXT,
            structures_geojson TEXT,
            updated TEXT
        );
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            name TEXT,
            role TEXT NOT NULL,
            salt TEXT NOT NULL,
            pw_hash TEXT NOT NULL
        );
        """
    )
    return conn


def init_db() -> None:
    with _LOCK, _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS deeds (
                digest TEXT PRIMARY KEY,
                parcel_id TEXT NOT NULL,
                survey_no TEXT,
                owner TEXT,
                area_ha REAL,
                payload TEXT NOT NULL,
                prev_digest TEXT,
                signature TEXT,
                issued TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                time TEXT NOT NULL,
                action TEXT NOT NULL,
                detail TEXT
            );
            CREATE TABLE IF NOT EXISTS queue (
                case_id TEXT PRIMARY KEY,
                survey_no TEXT,
                issue TEXT,
                area_m2 REAL,
                priority TEXT,
                status TEXT,
                created TEXT
            );
            CREATE TABLE IF NOT EXISTS fabric (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                parcels_geojson TEXT,
                structures_geojson TEXT,
                updated TEXT
            );
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                name TEXT,
                role TEXT NOT NULL,
                salt TEXT NOT NULL,
                pw_hash TEXT NOT NULL
            );
            """
        )


# ---------------------------------------------------------------------------
# Deeds (hash-chained registry)
# ---------------------------------------------------------------------------

def save_deed(digest: str, payload: Dict[str, Any], prev_digest: Optional[str], signature: Optional[str]) -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO deeds (digest, parcel_id, survey_no, owner, area_ha, payload, prev_digest, signature, issued)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                digest,
                str(payload.get("parcel_id", "")),
                str(payload.get("survey_no", "")),
                str(payload.get("owner", "")),
                float(payload.get("area_ha", 0.0) or 0.0),
                json.dumps(payload, sort_keys=True, default=str),
                prev_digest,
                signature,
                str(payload.get("issued_utc", utc_now_iso())),
            ),
        )


def list_deeds(limit: int = 200) -> List[Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT digest, parcel_id, survey_no, owner, area_ha, payload, prev_digest, signature, issued"
            " FROM deeds ORDER BY issued DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = []
    for r in rows:
        try:
            payload = json.loads(r["payload"])
        except Exception:
            payload = {}
        out.append({**{k: r[k] for k in ("digest", "parcel_id", "survey_no", "owner", "area_ha", "prev_digest", "signature", "issued")}, "payload": payload})
    return out


def find_deed_by_prefix(prefix: str) -> Optional[Dict[str, Any]]:
    prefix = prefix.upper()
    with _connect() as conn:
        row = conn.execute(
            "SELECT digest, payload, signature, prev_digest, issued FROM deeds WHERE upper(digest) LIKE ? ORDER BY issued DESC LIMIT 1",
            (prefix + "%",),
        ).fetchone()
    if row is None:
        return None
    try:
        payload = json.loads(row["payload"])
    except Exception:
        return None
    return {
        "digest": row["digest"],
        "payload": payload,
        "signature": row["signature"],
        "prev_digest": row["prev_digest"],
        "issued": row["issued"],
    }


def chain_valid() -> Dict[str, Any]:
    """Recompute the whole hash chain and verify payload digests and signatures."""
    import hashlib
    from cadastre_core.services.docs import canonical_json, verify_signature

    with _connect() as conn:
        rows = conn.execute("SELECT digest, payload, prev_digest, signature, issued FROM deeds ORDER BY issued ASC, digest ASC").fetchall()

    broken: List[str] = []
    payload_mismatch: List[str] = []
    signature_invalid: List[str] = []
    prev: Optional[str] = None

    for r in rows:
        d = r["digest"]
        # Check 1: Chain linkage (prev_digest must match previous block digest)
        if prev is not None and r["prev_digest"] != prev:
            broken.append(d[:12])
        prev = d

        # Check 2: Payload tamper check (re-hash canonical payload)
        try:
            payload_dict = json.loads(r["payload"])
            canon = canonical_json(payload_dict)
            recomputed = hashlib.sha256(canon.encode("utf-8")).hexdigest()
            if recomputed.lower() != d.lower():
                payload_mismatch.append(d[:12])
        except Exception:
            payload_mismatch.append(d[:12])

        # Check 3: Digital Signature verification
        sig = r["signature"]
        if sig:
            try:
                if not verify_signature(d, sig):
                    signature_invalid.append(d[:12])
            except Exception:
                signature_invalid.append(d[:12])

    is_intact = (not broken) and (not payload_mismatch) and (not signature_invalid)
    return {
        "deeds": len(rows),
        "intact": is_intact,
        "broken": broken,
        "payload_mismatch": payload_mismatch,
        "signature_invalid": signature_invalid,
    }


def simulate_tamper_deed(digest_prefix: str = "") -> Optional[Dict[str, Any]]:
    """Simulates an unauthorized, direct SQL modification on a registered deed in SQLite.

    Alters the registered owner and extent in the payload WITHOUT updating the cryptographic digest,
    demonstrating that SHA-256 hash chains and RSA-PSS signatures immediately detect corruption.
    """
    from cadastre_core.services.docs import canonical_json

    with _LOCK, _connect() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS _tamper_backup ("
            "digest TEXT PRIMARY KEY, orig_payload TEXT, orig_owner TEXT, orig_area REAL"
            ")"
        )
        if digest_prefix:
            row = conn.execute(
                "SELECT digest, payload, owner, area_ha FROM deeds WHERE digest LIKE ? LIMIT 1",
                (digest_prefix + "%",),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT digest, payload, owner, area_ha FROM deeds ORDER BY issued DESC LIMIT 1"
            ).fetchone()

        if row is None:
            return None

        digest = row["digest"]
        orig_payload = row["payload"]
        orig_owner = row["owner"]
        orig_area = float(row["area_ha"] or 0.05)

        conn.execute(
            "INSERT OR REPLACE INTO _tamper_backup (digest, orig_payload, orig_owner, orig_area) VALUES (?,?,?,?)",
            (digest, orig_payload, orig_owner, orig_area),
        )

        try:
            p = json.loads(orig_payload)
        except Exception:
            p = {}

        p["owner"] = "FRAUDULENT CLAIMANT (UNAUTHORIZED CORRUPTION)"
        p["area_ha"] = round(orig_area * 1.5, 4)
        tampered_json = canonical_json(p)

        # Directly update the record behind the cryptographic back
        conn.execute(
            "UPDATE deeds SET payload = ?, owner = ?, area_ha = ? WHERE digest = ?",
            (tampered_json, p["owner"], p["area_ha"], digest),
        )

    return {
        "digest": digest,
        "orig_owner": orig_owner,
        "tampered_owner": p["owner"],
    }


def restore_tampered_deeds() -> int:
    """Restores tampered deeds by restoring original canonical records from backup."""
    with _LOCK, _connect() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS _tamper_backup ("
            "digest TEXT PRIMARY KEY, orig_payload TEXT, orig_owner TEXT, orig_area REAL"
            ")"
        )
        backups = conn.execute("SELECT digest, orig_payload, orig_owner, orig_area FROM _tamper_backup").fetchall()
        restored = 0
        for b in backups:
            conn.execute(
                "UPDATE deeds SET payload = ?, owner = ?, area_ha = ? WHERE digest = ?",
                (b["orig_payload"], b["orig_owner"], b["orig_area"], b["digest"]),
            )
            restored += 1
        conn.execute("DELETE FROM _tamper_backup")
    return restored


# ---------------------------------------------------------------------------
# Audit trail
# ---------------------------------------------------------------------------

def append_audit(action: str, detail: str = "") -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT INTO audit (time, action, detail) VALUES (?,?,?)",
            (datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), action, detail),
        )


def list_audit(limit: int = 100) -> List[Dict[str, str]]:
    with _connect() as conn:
        rows = conn.execute("SELECT time, action, detail FROM audit ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{"time": r["time"], "action": r["action"], "detail": r["detail"] or ""} for r in rows]


# ---------------------------------------------------------------------------
# Officer review queue
# ---------------------------------------------------------------------------

def replace_queue(items: List[Dict[str, Any]]) -> None:
    with _LOCK, _connect() as conn:
        conn.execute("DELETE FROM queue")
        for it in items:
            conn.execute(
                "INSERT OR REPLACE INTO queue (case_id, survey_no, issue, area_m2, priority, status, created) VALUES (?,?,?,?,?,?,?)",
                (
                    str(it.get("case_id", "")),
                    str(it.get("survey_no", "")),
                    str(it.get("issue", "")),
                    float(it.get("area_m2", 0.0) or 0.0),
                    str(it.get("priority", "")),
                    str(it.get("status", "")),
                    str(it.get("created", utc_now_iso())),
                ),
            )


def load_queue() -> List[Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute("SELECT case_id, survey_no, issue, area_m2, priority, status, created FROM queue ORDER BY case_id").fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Working fabric (last state survives restarts)
# ---------------------------------------------------------------------------

def save_fabric(parcels_geojson: str, structures_geojson: str) -> None:
    with _LOCK, _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO fabric (id, parcels_geojson, structures_geojson, updated) VALUES (1,?,?,?)",
            (parcels_geojson, structures_geojson, utc_now_iso()),
        )


def load_fabric() -> Optional[Dict[str, str]]:
    with _connect() as conn:
        row = conn.execute("SELECT parcels_geojson, structures_geojson, updated FROM fabric WHERE id = 1").fetchone()
    return None if row is None else {"parcels": row["parcels_geojson"], "structures": row["structures_geojson"], "updated": row["updated"]}


def clear_fabric() -> None:
    with _LOCK, _connect() as conn:
        conn.execute("DELETE FROM fabric WHERE id = 1")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


init_db()
