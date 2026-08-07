from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from warwick_watchdog.config import load_config, resolve_path
from warwick_watchdog.crash import build_freeze_frame
from warwick_watchdog.database import WatchdogStore
from warwick_watchdog.exporters import EXPORT_FORMATS, export_freeze_frame_bundle, export_raw_dataset
from warwick_watchdog.naming import APP_DISPLAY_NAME, APP_VERSION, versioned_filename, versioned_path
from warwick_watchdog.telemetry import TelemetryCollector


class WatchdogRuntime:
    def __init__(self, config_path: str | None = None) -> None:
        self.root = Path.cwd()
        self.config = load_config(config_path)
        self.configure_logging()
        self.store = WatchdogStore(resolve_path(self.config, "database_path", self.root))
        self.collector = TelemetryCollector(self.store, self.config)
        self.app = self.create_app()

    def configure_logging(self) -> None:
        logs_dir = resolve_path(self.config, "logs_dir", self.root)
        logs_dir.mkdir(parents=True, exist_ok=True)
        log_path = logs_dir / versioned_filename("api", "log")
        logging.basicConfig(
            filename=log_path,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        logging.getLogger(__name__).info("%s API starting", APP_DISPLAY_NAME)

    def create_app(self) -> FastAPI:
        app = FastAPI(title=f"{APP_DISPLAY_NAME} API", version=APP_VERSION)
        dashboard_dir = resolve_path(self.config, "dashboard_dir", self.root)
        if dashboard_dir.exists():
            app.mount("/static", StaticFiles(directory=dashboard_dir), name="static")

        @app.on_event("startup")
        async def startup() -> None:
            self.collector.start()

        @app.on_event("shutdown")
        async def shutdown() -> None:
            self.collector.stop()
            self.store.close()

        @app.get("/", response_class=HTMLResponse)
        async def index() -> Any:
            html = dashboard_dir / "index.html"
            if html.exists():
                return FileResponse(html)
            return HTMLResponse("<h1>Warwick Watchdog</h1><p>Dashboard not packaged.</p>")

        @app.get("/api/health")
        async def health() -> dict[str, Any]:
            latest = self.collector.latest or self.collector.sample_once()
            severity = "healthy"
            if any(i.get("severity") == "critical" for i in latest.get("active_incidents", [])):
                severity = "critical"
            elif latest.get("active_incidents"):
                severity = "warning"
            return {
                "app_name": APP_DISPLAY_NAME,
                "app_version": APP_VERSION,
                "status": severity,
                "profile": latest.get("profile"),
                "paused": self.collector.paused_until,
                "maintenance": self.collector.maintenance,
                "providers": self.store.provider_health(),
                "collector": latest.get("collector", {}),
            }

        @app.get("/api/telemetry/latest")
        async def latest() -> dict[str, Any]:
            sample = self.collector.latest or self.collector.sample_once()
            sample["app_name"] = APP_DISPLAY_NAME
            sample["app_version"] = APP_VERSION
            return sample

        @app.get("/api/telemetry/recent")
        async def recent(limit: int = 300) -> list[dict[str, Any]]:
            return self.store.recent_samples(limit=min(limit, 5000))

        @app.get("/api/incidents")
        async def incidents(limit: int = 100) -> list[dict[str, Any]]:
            return self.store.recent_incidents(limit=min(limit, 500))

        @app.get("/api/hardware")
        async def hardware() -> list[dict[str, Any]]:
            latest = self.collector.latest or self.collector.sample_once()
            return [g.get("identity", {}) | {"role": g.get("role"), "capabilities": g.get("capabilities", {})} for g in latest.get("gpus", [])]

        @app.get("/api/settings")
        async def settings() -> dict[str, Any]:
            return {"app_name": APP_DISPLAY_NAME, "app_version": APP_VERSION, **self.config}

        @app.get("/api/export/latest")
        async def export_latest() -> JSONResponse:
            exports_dir = resolve_path(self.config, "exports_dir", self.root)
            exports_dir.mkdir(parents=True, exist_ok=True)
            sample = self.collector.latest or self.collector.sample_once()
            payload = {"app_name": APP_DISPLAY_NAME, "app_version": APP_VERSION, "latest": sample}
            path = versioned_path(exports_dir, "latest-telemetry", "json")
            path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            return JSONResponse(
                payload,
                headers={"Content-Disposition": f'attachment; filename="{path.name}"'},
            )

        @app.get("/api/export/raw")
        async def export_raw(format: str = "txt", limit: int = 300) -> FileResponse:
            fmt = format.lower().replace("word", "docx").lstrip(".")
            if fmt not in EXPORT_FORMATS:
                raise HTTPException(status_code=400, detail=f"Unsupported format. Use one of: {', '.join(sorted(EXPORT_FORMATS))}")
            exports_dir = resolve_path(self.config, "exports_dir", self.root)
            sample = self.collector.latest or self.collector.sample_once()
            payload = {
                "app_name": APP_DISPLAY_NAME,
                "app_version": APP_VERSION,
                "plain_language_summary": "Raw Watchdog forensic export from the dashboard Raw panel.",
                "latest": sample,
                "samples": self.store.recent_samples(limit=min(limit, 5000)),
                "incidents": self.store.recent_incidents(limit=500),
                "freeze_frames": self.store.recent_freeze_frames(limit=50),
                "provider_health": self.store.provider_health(),
            }
            try:
                path = export_raw_dataset(exports_dir, payload, fmt)
            except RuntimeError as exc:
                raise HTTPException(status_code=500, detail=str(exc)) from exc
            return FileResponse(path, filename=path.name)

        @app.get("/api/crashes")
        async def crashes(limit: int = 50) -> list[dict[str, Any]]:
            return self.store.recent_freeze_frames(limit=min(limit, 200))

        @app.post("/api/crashes/freeze-frame")
        async def freeze_frame(crash_time_utc: str | None = None, before_minutes: int = 30, after_minutes: int = 60) -> dict[str, Any]:
            exports_dir = resolve_path(self.config, "exports_dir", self.root)
            sample = self.collector.latest or self.collector.sample_once()
            frame = build_freeze_frame(
                self.store,
                crash_time_utc,
                before_minutes=max(1, min(before_minutes, 240)),
                after_minutes=max(1, min(after_minutes, 240)),
                latest_sample=sample,
            )
            self.store.insert_freeze_frame(frame)
            exports = export_freeze_frame_bundle(exports_dir, frame)
            return {"ok": True, "frame": frame, "exports": exports}

        @app.post("/api/control/pause")
        async def pause(seconds: int = 900) -> dict[str, Any]:
            self.collector.pause(seconds)
            return {"paused_seconds": seconds}

        @app.post("/api/control/maintenance")
        async def maintenance(enabled: bool = True) -> dict[str, Any]:
            self.collector.set_maintenance(enabled)
            return {"maintenance": enabled}

        @app.post("/api/control/test-alert")
        async def test_alert() -> dict[str, Any]:
            incident = {
                "created_utc": self.collector.sample_once()["created_utc"],
                "key": "test_alert",
                "severity": "warning",
                "status": "test",
                "title": "Test alert sent",
                "details": "Manual test alert requested from tray or dashboard.",
            }
            self.store.insert_incident(incident)
            return {"ok": True, "incident": incident}

        @app.post("/api/control/forensic-burst")
        async def burst(reason: str = "manual") -> dict[str, Any]:
            self.collector.trigger_forensic_burst(reason)
            return {"ok": True, "reason": reason}

        @app.websocket("/ws/telemetry")
        async def ws_telemetry(ws: WebSocket) -> None:
            await ws.accept()
            q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=5)
            loop = asyncio.get_running_loop()

            def cb(sample: dict[str, Any]) -> None:
                def push() -> None:
                    try:
                        q.put_nowait(sample)
                    except asyncio.QueueFull:
                        pass

                loop.call_soon_threadsafe(push)

            self.collector.subscribe(cb)
            try:
                while True:
                    sample = await q.get()
                    await ws.send_text(json.dumps(sample, separators=(",", ":")))
            except WebSocketDisconnect:
                self.collector.unsubscribe(cb)

        return app


runtime: WatchdogRuntime | None = None


def create_app(config_path: str | None = None) -> FastAPI:
    global runtime
    runtime = WatchdogRuntime(config_path)
    return runtime.app


def main() -> None:
    cfg = load_config()
    api_cfg = cfg.get("api", {})
    uvicorn.run("warwick_watchdog.api:create_app", factory=True, host=api_cfg.get("host", "127.0.0.1"), port=int(api_cfg.get("port", 8765)))


if __name__ == "__main__":
    main()
