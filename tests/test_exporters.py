from __future__ import annotations

import csv
import json

from warwick_watchdog.exporters import export_freeze_frame_bundle, export_raw_dataset


def test_raw_exports_json_txt_csv(tmp_path) -> None:
    payload = {
        "plain_language_summary": "Raw export test",
        "samples": [
            {
                "created_utc": "2026-08-07T09:00:00+00:00",
                "profile": "balanced",
                "cpu_percent": 12,
                "memory_percent": 34,
                "gpus": [{"identity": {"stable_id": "nvidia:test", "name": "Test GPU", "vendor": "nvidia"}, "role": "compute", "utilization_percent": 55}],
            }
        ],
    }
    json_path = export_raw_dataset(tmp_path, payload, "json")
    txt_path = export_raw_dataset(tmp_path, payload, "txt")
    csv_path = export_raw_dataset(tmp_path, payload, "csv")
    assert "app_version" in json_path.name.lower() or "Warwick-Watchdog-v" in json_path.name
    assert json.loads(json_path.read_text(encoding="utf-8"))["plain_language_summary"] == "Raw export test"
    assert "Raw export test" in txt_path.read_text(encoding="utf-8")
    rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8")))
    assert rows[0]["gpu_stable_id"] == "nvidia:test"


def test_freeze_frame_bundle_writes_core_formats(tmp_path) -> None:
    frame = {
        "event_key": "freeze-frame-test",
        "plain_language_summary": "Crash frame test",
        "nearest_samples": {},
        "windows_events": [],
    }
    exports = export_freeze_frame_bundle(tmp_path, frame, formats=("json", "txt", "csv"))
    assert set(exports) == {"json", "txt", "csv"}
    assert "Crash frame test" in open(exports["txt"], "r", encoding="utf-8").read()
