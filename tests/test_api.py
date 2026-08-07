from __future__ import annotations

from fastapi.testclient import TestClient

from warwick_watchdog.api import WatchdogRuntime
from warwick_watchdog.models import GpuSample, HardwareIdentity, Vendor
from warwick_watchdog.providers.base import GpuProvider


class FakeProvider(GpuProvider):
    name = "fake"

    def discover(self):
        return self.sample()

    def sample(self):
        self.health.available = True
        s = GpuSample(HardwareIdentity("nvidia:fake", Vendor.NVIDIA, "Fake RTX"))
        s.utilization_percent = 50
        return [s]


def test_api_health_and_latest(tmp_path) -> None:
    cfg = tmp_path / "config.json"
    cfg.write_text('{"database_path":"watchdog.db","dashboard_dir":"dashboard"}', encoding="utf-8")
    cwd = __import__("os").getcwd()
    __import__("os").chdir(tmp_path)
    runtime = WatchdogRuntime(str(cfg))
    runtime.collector.providers = [FakeProvider()]
    try:
        client = TestClient(runtime.app)
        latest = client.get("/api/telemetry/latest").json()
        assert latest["gpus"][0]["identity"]["stable_id"] == "nvidia:fake"
        assert client.get("/api/health").json()["status"] in {"healthy", "warning", "critical"}
    finally:
        runtime.store.close()
        __import__("os").chdir(cwd)


def test_api_raw_export_and_freeze_frame(tmp_path, monkeypatch) -> None:
    cfg = tmp_path / "config.json"
    cfg.write_text('{"database_path":"watchdog.db","dashboard_dir":"dashboard","exports_dir":"exports"}', encoding="utf-8")
    cwd = __import__("os").getcwd()
    __import__("os").chdir(tmp_path)
    runtime = WatchdogRuntime(str(cfg))
    runtime.collector.providers = [FakeProvider()]
    monkeypatch.setattr(
        "warwick_watchdog.api.build_freeze_frame",
        lambda store, crash_time_utc=None, **kwargs: {
            "created_utc": "2026-08-07T09:06:00+00:00",
            "crash_time_utc": crash_time_utc or "2026-08-07T09:05:00+00:00",
            "event_key": "freeze-frame-api-test",
            "plain_language_summary": "API freeze frame test",
            "nearest_samples": {},
            "windows_events": [],
        },
    )
    try:
        client = TestClient(runtime.app)
        raw = client.get("/api/export/raw?format=txt")
        assert raw.status_code == 200
        assert "Warwick-Watchdog-v" in raw.headers["content-disposition"]
        freeze = client.post("/api/crashes/freeze-frame")
        assert freeze.status_code == 200
        assert freeze.json()["frame"]["event_key"] == "freeze-frame-api-test"
        assert runtime.store.recent_freeze_frames()[0]["event_key"] == "freeze-frame-api-test"
    finally:
        runtime.store.close()
        __import__("os").chdir(cwd)
