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
