"""SQLite historical device traffic store and human-friendly device aliases."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from lan_bandwidth_monitor.models import DeviceBandwidth


class BandwidthStorage:
    """Persists per-device usage totals and custom LAN host aliases."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS device_aliases (
                    ip TEXT PRIMARY KEY,
                    alias TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS usage_totals (
                    ip TEXT PRIMARY KEY,
                    download_bytes INTEGER NOT NULL DEFAULT 0,
                    upload_bytes INTEGER NOT NULL DEFAULT 0,
                    last_updated TEXT NOT NULL
                );
                """
            )

    def set_alias(self, ip: str, alias: str) -> None:
        """Assign a friendly device name to a LAN IP address."""
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO device_aliases (ip, alias) VALUES (?, ?)",
                (ip.strip(), alias.strip()),
            )

    def get_aliases(self) -> dict[str, str]:
        """Load `{ip: alias}` mapping."""
        with self._connect() as conn:
            rows = conn.execute("SELECT ip, alias FROM device_aliases").fetchall()
        return {r["ip"]: r["alias"] for r in rows}

    def add_usage(self, devices: list[DeviceBandwidth]) -> None:
        """Accumulate observed device download/upload bytes in SQLite."""
        now_iso = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            for d in devices:
                conn.execute(
                    """
                    INSERT INTO usage_totals (ip, download_bytes, upload_bytes, last_updated)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(ip) DO UPDATE SET
                        download_bytes = usage_totals.download_bytes + excluded.download_bytes,
                        upload_bytes = usage_totals.upload_bytes + excluded.upload_bytes,
                        last_updated = excluded.last_updated
                    """,
                    (d.ip, d.download_bytes, d.upload_bytes, now_iso),
                )

    def list_totals(self) -> list[dict[str, object]]:
        """List cumulative per-device download/upload bytes merged with aliases."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT u.ip, COALESCE(a.alias, '') AS alias,
                       u.download_bytes, u.upload_bytes, u.last_updated
                FROM usage_totals u
                LEFT JOIN device_aliases a ON u.ip = a.ip
                ORDER BY (u.download_bytes + u.upload_bytes) DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]
