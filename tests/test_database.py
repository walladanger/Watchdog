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
    assert store.current_version() == 4
    store.close()


def test_freeze_frame_storage_and_nearest_samples(tmp_path) -> None:
    store = WatchdogStore(tmp_path / "watchdog.db")
    store.insert_samples(
        [
            {"created_utc": "2026-08-07T09:00:00+00:00", "profile": "balanced", "gpus": []},
            {"created_utc": "2026-08-07T09:10:00+00:00", "profile": "forensic", "gpus": []},
        ],
        critical=True,
    )
    nearest = store.nearest_samples("2026-08-07T09:05:00+00:00")
    assert nearest["before"]["created_utc"] == "2026-08-07T09:00:00+00:00"
    assert nearest["after"]["created_utc"] == "2026-08-07T09:10:00+00:00"
    frame = {
        "created_utc": "2026-08-07T09:06:00+00:00",
        "crash_time_utc": "2026-08-07T09:05:00+00:00",
        "event_key": "freeze-frame-test",
        "plain_language_summary": "test frame",
    }
    store.insert_freeze_frame(frame)
    assert store.recent_freeze_frames()[0]["event_key"] == "freeze-frame-test"
    store.close()

