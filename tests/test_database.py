from __future__ import annotations

import sqlite3

from warwick_watchdog.database import TelemetryWriteQueue, WatchdogStore


def test_wal_and_batch_flush(tmp_path) -> None:
    store = WatchdogStore(tmp_path / "watchdog.db")
    mode = store.db.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode.lower() == "wal"
    q = TelemetryWriteQueue(store, batch_size=2)
    q.enqueue({"created_utc": "2026-08-05T00:00:00+00:00", "profile": "balanced"})
    assert store.recent_samples() == []
    q.enqueue({"created_utc": "2026-08-05T00:00:01+00:00", "profile": "balanced"})
    assert len(store.recent_samples()) == 2
    store.close()


def test_migration_from_v1_sensor_table(tmp_path) -> None:
    db = tmp_path / "legacy.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE sensor_samples(id INTEGER PRIMARY KEY AUTOINCREMENT, created_utc TEXT NOT NULL, payload_json TEXT NOT NULL)")
    con.commit()
    con.close()
    store = WatchdogStore(db)
    cols = [r[1] for r in store.db.execute("PRAGMA table_info(sensor_samples)").fetchall()]
    assert "profile" in cols
    assert "critical" in cols
    assert store.current_version() == 3
    store.close()

