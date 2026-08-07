from __future__ import annotations

from warwick_watchdog.crash import build_freeze_frame
from warwick_watchdog.database import WatchdogStore


def test_build_freeze_frame_uses_nearest_samples_and_events(tmp_path, monkeypatch) -> None:
    store = WatchdogStore(tmp_path / "watchdog.db")
    store.insert_samples(
        [
            {"created_utc": "2026-08-07T09:00:00+00:00", "profile": "balanced", "cpu_percent": 10, "memory_percent": 20, "gpus": []},
            {"created_utc": "2026-08-07T09:10:00+00:00", "profile": "forensic", "cpu_percent": 90, "memory_percent": 80, "gpus": []},
        ],
        critical=True,
    )
    store.insert_incident(
        {
            "created_utc": "2026-08-07T09:04:00+00:00",
            "key": "driver_event:test",
            "severity": "critical",
            "status": "open",
            "title": "Driver event",
            "details": "GPU reset",
        }
    )
    monkeypatch.setattr(
        "warwick_watchdog.crash.system_events_around",
        lambda *_, **__: [
            {
                "time_created_utc": "2026-08-07T09:05:00+00:00",
                "event_id": 1001,
                "provider_name": "Microsoft-Windows-WER-SystemErrorReporting",
                "level": "Error",
                "message": "The computer has rebooted from a bugcheck. A dump was saved in: C:\\WINDOWS\\Minidump\\test.dmp.",
            }
        ],
    )
    frame = build_freeze_frame(store, "2026-08-07T09:05:00+00:00", before_minutes=10, after_minutes=10)
    assert frame["counts"]["samples_in_window"] == 2
    assert frame["nearest_samples"]["before"]["created_utc"] == "2026-08-07T09:00:00+00:00"
    assert frame["nearest_samples"]["after"]["created_utc"] == "2026-08-07T09:10:00+00:00"
    assert frame["counts"]["incidents_in_window"] == 1
    assert "freeze frame" in frame["plain_language_summary"]
    store.close()
