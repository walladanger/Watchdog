from __future__ import annotations

import json
import sqlite3
import time
from collections import deque
from pathlib import Path
from typing import Any, Iterable


SCHEMA_VERSION = 4


class WatchdogStore:
    """SQLite store with WAL mode, migrations, batching, and crash-safe flushes."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA temp_store=MEMORY")
        self.migrate()

    def close(self) -> None:
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.db.close()

    def migrate(self) -> None:
        self.db.execute("CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_utc TEXT NOT NULL)")
        current = self.current_version()
        if current < 1:
            self.db.executescript(
                """
                CREATE TABLE IF NOT EXISTS sensor_samples (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  created_utc TEXT NOT NULL,
                  profile TEXT,
                  payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_sensor_samples_time ON sensor_samples(created_utc);
                CREATE TABLE IF NOT EXISTS incidents (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  created_utc TEXT NOT NULL,
                  key TEXT NOT NULL,
                  severity TEXT NOT NULL,
                  status TEXT NOT NULL,
                  title TEXT NOT NULL,
                  details TEXT,
                  payload_json TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_incidents_time ON incidents(created_utc);
                """
            )
            self._mark(1)
        if current < 2:
            self.db.executescript(
                """
                CREATE TABLE IF NOT EXISTS provider_health (
                  provider TEXT PRIMARY KEY,
                  updated_utc TEXT NOT NULL,
                  payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS forensic_buffers (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  created_utc TEXT NOT NULL,
                  reason TEXT NOT NULL,
                  payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_forensic_buffers_time ON forensic_buffers(created_utc);
                CREATE TABLE IF NOT EXISTS driver_events (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  event_utc TEXT,
                  provider TEXT,
                  event_id INTEGER,
                  severity TEXT,
                  message TEXT,
                  fingerprint TEXT UNIQUE,
                  payload_json TEXT
                );
                """
            )
            self._mark(2)
        if current < 3:
            cols = [r[1] for r in self.db.execute("PRAGMA table_info(sensor_samples)").fetchall()]
            if "profile" not in cols:
                self.db.execute("ALTER TABLE sensor_samples ADD COLUMN profile TEXT")
            if "critical" not in cols:
                self.db.execute("ALTER TABLE sensor_samples ADD COLUMN critical INTEGER NOT NULL DEFAULT 0")
            self._mark(3)
        if current < 4:
            self.db.executescript(
                """
                CREATE TABLE IF NOT EXISTS crash_freeze_frames (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  created_utc TEXT NOT NULL,
                  crash_time_utc TEXT NOT NULL,
                  event_key TEXT NOT NULL UNIQUE,
                  summary TEXT,
                  payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_crash_freeze_frames_time ON crash_freeze_frames(crash_time_utc);
                """
            )
            self._mark(4)

    def current_version(self) -> int:
        try:
            row = self.db.execute("SELECT max(version) FROM schema_migrations").fetchone()
            return int(row[0] or 0)
        except sqlite3.Error:
            return 0

    def _mark(self, version: int) -> None:
        self.db.execute("INSERT OR IGNORE INTO schema_migrations(version,applied_utc) VALUES(?,datetime('now'))", (version,))

    def insert_samples(self, samples: Iterable[dict[str, Any]], critical: bool = False) -> int:
        rows = [
            (s.get("created_utc"), s.get("profile"), json.dumps(s, separators=(",", ":")), 1 if critical else 0)
            for s in samples
        ]
        if not rows:
            return 0
        self.db.executemany(
            "INSERT INTO sensor_samples(created_utc,profile,payload_json,critical) VALUES(?,?,?,?)",
            rows,
        )
        if critical:
            self.db.execute("PRAGMA wal_checkpoint(PASSIVE)")
        return len(rows)

    def insert_incident(self, incident: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO incidents(created_utc,key,severity,status,title,details,payload_json) VALUES(?,?,?,?,?,?,?)",
            (
                incident.get("created_utc"),
                incident.get("key"),
                incident.get("severity"),
                incident.get("status", "open"),
                incident.get("title"),
                incident.get("details"),
                json.dumps(incident, separators=(",", ":")),
            ),
        )
        self.db.execute("PRAGMA wal_checkpoint(PASSIVE)")

    def update_provider_health(self, provider: str, payload: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO provider_health(provider,updated_utc,payload_json) VALUES(?,datetime('now'),?) "
            "ON CONFLICT(provider) DO UPDATE SET updated_utc=excluded.updated_utc,payload_json=excluded.payload_json",
            (provider, json.dumps(payload, separators=(",", ":"))),
        )

    def insert_forensic_buffer(self, reason: str, buffer: deque[dict[str, Any]] | list[dict[str, Any]]) -> None:
        payload = {"reason": reason, "samples": list(buffer)}
        self.db.execute(
            "INSERT INTO forensic_buffers(created_utc,reason,payload_json) VALUES(datetime('now'),?,?)",
            (reason, json.dumps(payload, separators=(",", ":"))),
        )
        self.db.execute("PRAGMA wal_checkpoint(PASSIVE)")

    def insert_freeze_frame(self, frame: dict[str, Any]) -> None:
        self.db.execute(
            """
            INSERT INTO crash_freeze_frames(created_utc,crash_time_utc,event_key,summary,payload_json)
            VALUES(?,?,?,?,?)
            ON CONFLICT(event_key) DO UPDATE SET
              created_utc=excluded.created_utc,
              crash_time_utc=excluded.crash_time_utc,
              summary=excluded.summary,
              payload_json=excluded.payload_json
            """,
            (
                frame.get("created_utc"),
                frame.get("crash_time_utc"),
                frame.get("event_key"),
                frame.get("plain_language_summary"),
                json.dumps(frame, separators=(",", ":"), default=str),
            ),
        )
        self.db.execute("PRAGMA wal_checkpoint(PASSIVE)")

    def recent_samples(self, limit: int = 300) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT payload_json FROM sensor_samples ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [json.loads(r[0]) for r in rows][::-1]

    def recent_incidents(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT payload_json FROM incidents ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def samples_between(self, start_utc: str, end_utc: str, limit: int = 5000) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT payload_json FROM sensor_samples WHERE created_utc BETWEEN ? AND ? ORDER BY created_utc LIMIT ?",
            (start_utc, end_utc, limit),
        ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def incidents_between(self, start_utc: str, end_utc: str, limit: int = 1000) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT payload_json FROM incidents WHERE created_utc BETWEEN ? AND ? ORDER BY created_utc LIMIT ?",
            (start_utc, end_utc, limit),
        ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def nearest_samples(self, center_utc: str) -> dict[str, dict[str, Any] | None]:
        before = self.db.execute(
            "SELECT payload_json FROM sensor_samples WHERE created_utc <= ? ORDER BY created_utc DESC LIMIT 1",
            (center_utc,),
        ).fetchone()
        after = self.db.execute(
            "SELECT payload_json FROM sensor_samples WHERE created_utc >= ? ORDER BY created_utc ASC LIMIT 1",
            (center_utc,),
        ).fetchone()
        return {
            "before": json.loads(before[0]) if before else None,
            "after": json.loads(after[0]) if after else None,
        }

    def recent_freeze_frames(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT payload_json FROM crash_freeze_frames ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def provider_health(self) -> dict[str, Any]:
        rows = self.db.execute("SELECT provider,payload_json FROM provider_health").fetchall()
        return {r[0]: json.loads(r[1]) for r in rows}

    def apply_retention(self, days: int, max_mb: int) -> dict[str, Any]:
        cutoff = time.time() - days * 86400
        # ISO strings sort lexically with the generated UTC format.
        import datetime as _dt

        cutoff_iso = _dt.datetime.fromtimestamp(cutoff, _dt.timezone.utc).isoformat()
        deleted = self.db.execute("DELETE FROM sensor_samples WHERE created_utc < ?", (cutoff_iso,)).rowcount
        incident_deleted = self.db.execute("DELETE FROM incidents WHERE created_utc < ?", (cutoff_iso,)).rowcount
        buffer_deleted = self.db.execute("DELETE FROM forensic_buffers WHERE created_utc < ?", (cutoff_iso,)).rowcount
        size_mb = self.path.stat().st_size / 1048576 if self.path.exists() else 0
        size_deleted = 0
        while size_mb > max_mb:
            ids = [r[0] for r in self.db.execute("SELECT id FROM forensic_buffers ORDER BY id LIMIT 100").fetchall()]
            if ids:
                self.db.executemany("DELETE FROM forensic_buffers WHERE id=?", [(i,) for i in ids])
                size_deleted += len(ids)
                self.db.execute("VACUUM")
                size_mb = self.path.stat().st_size / 1048576
                continue
            ids = [r[0] for r in self.db.execute("SELECT id FROM sensor_samples ORDER BY id LIMIT 1000").fetchall()]
            if not ids:
                break
            self.db.executemany("DELETE FROM sensor_samples WHERE id=?", [(i,) for i in ids])
            size_deleted += len(ids)
            self.db.execute("VACUUM")
            size_mb = self.path.stat().st_size / 1048576
        return {
            "age_deleted": deleted,
            "incident_age_deleted": incident_deleted,
            "forensic_buffer_age_deleted": buffer_deleted,
            "size_deleted": size_deleted,
            "size_mb": round(size_mb, 2),
        }


class TelemetryWriteQueue:
    def __init__(self, store: WatchdogStore, batch_size: int = 64, flush_seconds: float = 10.0, max_samples: int = 2000) -> None:
        self.store = store
        self.batch_size = batch_size
        self.flush_seconds = flush_seconds
        self.max_samples = max_samples
        self.queue: deque[dict[str, Any]] = deque()
        self.last_flush = time.perf_counter()
        self.dropped = 0

    def enqueue(self, sample: dict[str, Any], critical: bool = False) -> None:
        if critical:
            self.flush()
            self.store.insert_samples([sample], critical=True)
            return
        if len(self.queue) >= self.max_samples:
            self.queue.popleft()
            self.dropped += 1
        self.queue.append(sample)
        now = time.perf_counter()
        if len(self.queue) >= self.batch_size or now - self.last_flush >= self.flush_seconds:
            self.flush()

    def flush(self) -> int:
        rows = list(self.queue)
        self.queue.clear()
        self.last_flush = time.perf_counter()
        return self.store.insert_samples(rows)
