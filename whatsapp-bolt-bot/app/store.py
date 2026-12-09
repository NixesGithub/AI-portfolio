"""Persistencia en SQLite: leads, reservas e idempotencia de webhooks."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    phone      TEXT PRIMARY KEY,
    state      TEXT NOT NULL,
    data       TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    phone      TEXT PRIMARY KEY REFERENCES leads(phone),
    slot       TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS bookings_slot ON bookings(slot);
CREATE TABLE IF NOT EXISTS processed_messages (
    sid TEXT PRIMARY KEY,
    at  TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Lead:
    phone: str
    state: str = "NUEVO"
    data: dict = field(default_factory=dict)


class Store:
    def __init__(self, path: str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # Un solo proceso y un solo event loop: la conexión no se comparte
        # entre hilos de verdad, pero FastAPI puede crearla en otro hilo.
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    # --- leads ---
    def get_lead(self, phone: str) -> Lead:
        row = self._db.execute(
            "SELECT state, data FROM leads WHERE phone = ?", (phone,)
        ).fetchone()
        if row is None:
            return Lead(phone=phone)
        return Lead(phone=phone, state=row["state"], data=json.loads(row["data"]))

    def save_lead(self, lead: Lead) -> None:
        now = _now()
        self._db.execute(
            """INSERT INTO leads (phone, state, data, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(phone) DO UPDATE SET
                 state = excluded.state, data = excluded.data,
                 updated_at = excluded.updated_at""",
            (lead.phone, lead.state, json.dumps(lead.data, ensure_ascii=False), now, now),
        )

    def list_leads(self) -> list[dict]:
        rows = self._db.execute(
            """SELECT l.phone, l.state, l.data, l.created_at, l.updated_at, b.slot
               FROM leads l LEFT JOIN bookings b ON b.phone = l.phone
               ORDER BY l.updated_at DESC LIMIT 500"""
        ).fetchall()
        return [{**dict(r), "data": json.loads(r["data"])} for r in rows]

    # --- idempotencia ---
    def mark_processed(self, sid: str) -> bool:
        """True si es la primera vez que vemos este MessageSid."""
        cur = self._db.execute(
            "INSERT OR IGNORE INTO processed_messages (sid, at) VALUES (?, ?)",
            (sid, _now()),
        )
        return cur.rowcount == 1

    # --- agenda ---
    def slot_counts(self) -> dict[str, int]:
        rows = self._db.execute(
            "SELECT slot, COUNT(*) AS n FROM bookings GROUP BY slot"
        ).fetchall()
        return {r["slot"]: r["n"] for r in rows}

    def book(self, phone: str, slot: str, capacity: int) -> bool:
        """Reserva (o cambia) el turno del lead. False si el turno está lleno."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            taken = self._db.execute(
                "SELECT COUNT(*) FROM bookings WHERE slot = ? AND phone != ?",
                (slot, phone),
            ).fetchone()[0]
            if taken >= capacity:
                self._db.execute("ROLLBACK")
                return False
            self._db.execute(
                """INSERT INTO bookings (phone, slot, created_at) VALUES (?, ?, ?)
                   ON CONFLICT(phone) DO UPDATE SET
                     slot = excluded.slot, created_at = excluded.created_at""",
                (phone, slot, _now()),
            )
            self._db.execute("COMMIT")
            return True
        except Exception:
            self._db.execute("ROLLBACK")
            raise

    def cancel_booking(self, phone: str) -> None:
        self._db.execute("DELETE FROM bookings WHERE phone = ?", (phone,))
