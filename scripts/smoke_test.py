from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from warwick_watchdog.api import WatchdogRuntime


def main() -> None:
    cfg = Path("config.json")
    runtime = WatchdogRuntime(str(cfg) if cfg.exists() else None)
    client = TestClient(runtime.app)
    health = client.get("/api/health")
    latest = client.get("/api/telemetry/latest")
    assert health.status_code == 200
    assert latest.status_code == 200
    assert "gpus" in latest.json()
    runtime.store.close()
    print(json.dumps({"health": health.json()["status"], "gpus": len(latest.json()["gpus"])}, indent=2))


if __name__ == "__main__":
    main()
