from __future__ import annotations

import argparse
import os
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Any

import requests
from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from warwick_watchdog.naming import APP_DISPLAY_NAME


STATE_COLORS = {
    "healthy": "#22c55e",
    "warning": "#f59e0b",
    "critical": "#ef4444",
    "paused": "#60a5fa",
    "maintenance": "#a78bfa",
    "disconnected": "#64748b",
}


class TrayApp:
    def __init__(self, api_base: str) -> None:
        self.api_base = api_base.rstrip("/")
        self.app = QApplication.instance() or QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)
        self.tray = QSystemTrayIcon()
        self.tray.setToolTip(APP_DISPLAY_NAME)
        self.menu = QMenu()
        self.summary_action = QAction("Connecting to Watchdog service...")
        self.summary_action.setEnabled(False)
        self.menu.addAction(self.summary_action)
        self.menu.addSeparator()
        self.menu.addAction("Open dashboard", self.open_dashboard)
        pause_menu = self.menu.addMenu("Pause monitoring")
        for label, seconds in (("15 minutes", 900), ("1 hour", 3600), ("4 hours", 14400)):
            pause_menu.addAction(label, lambda checked=False, s=seconds: self.pause(s))
        self.maintenance_action = QAction("Enter maintenance mode")
        self.maintenance_action.triggered.connect(self.toggle_maintenance)
        self.menu.addAction(self.maintenance_action)
        self.menu.addAction("Send test alert", self.test_alert)
        self.menu.addAction("Restart watchdog service", self.restart_service)
        self.menu.addAction("Open logs", self.open_logs)
        self.menu.addSeparator()
        self.menu.addAction("Quit tray UI", self.quit_tray)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.on_activate)
        self.tray.show()
        self.timer = QTimer()
        self.timer.timeout.connect(self.refresh)
        self.timer.start(4000)
        self.refresh()

    def icon(self, state: str) -> QIcon:
        pix = QPixmap(64, 64)
        pix.fill(QColor("transparent"))
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(STATE_COLORS.get(state, STATE_COLORS["disconnected"])))
        painter.setPen(QColor("#0f172a"))
        painter.drawEllipse(6, 6, 52, 52)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(24, 24, 16, 16)
        painter.end()
        return QIcon(pix)

    def get(self, path: str) -> Any:
        return requests.get(f"{self.api_base}{path}", timeout=3).json()

    def post(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return requests.post(f"{self.api_base}{path}", params=params or {}, timeout=5).json()

    def refresh(self) -> None:
        try:
            health = self.get("/api/health")
            latest = self.get("/api/telemetry/latest")
            state = "maintenance" if health.get("maintenance") else health.get("status", "healthy")
            if health.get("paused", 0):
                state = "paused"
            self.tray.setIcon(self.icon(state))
            gpus = latest.get("gpus", [])
            hottest = max([g.get("temperature_c") or g.get("hotspot_temperature_c") or 0 for g in gpus] or [0])
            gpu_util = max([g.get("utilization_percent") or 0 for g in gpus] or [0])
            vram = max([((g.get("vram_used_mib") or 0) / max(g.get("vram_total_mib") or 1, 1)) * 100 for g in gpus] or [0])
            power = sum([g.get("board_power_w") or 0 for g in gpus])
            alerts = len(latest.get("active_incidents", []))
            text = (
                f"{state.title()} | CPU {latest.get('cpu_percent', 0):.0f}% | RAM {latest.get('memory_percent', 0):.0f}% | "
                f"GPU {gpu_util:.0f}% | Temp {hottest:.0f}°C | VRAM {vram:.0f}% | Power {power:.0f}W | Alerts {alerts}"
            )
            self.summary_action.setText(text)
            self.tray.setToolTip(f"{APP_DISPLAY_NAME}\n{text}")
            self.maintenance_action.setText("Exit maintenance mode" if health.get("maintenance") else "Enter maintenance mode")
        except Exception:
            self.tray.setIcon(self.icon("disconnected"))
            self.summary_action.setText("Disconnected from Watchdog service")
            self.tray.setToolTip(f"{APP_DISPLAY_NAME} disconnected")

    def open_dashboard(self) -> None:
        webbrowser.open(self.api_base)

    def pause(self, seconds: int) -> None:
        self.post("/api/control/pause", {"seconds": seconds})
        self.refresh()

    def toggle_maintenance(self) -> None:
        try:
            health = self.get("/api/health")
            self.post("/api/control/maintenance", {"enabled": not bool(health.get("maintenance"))})
        finally:
            self.refresh()

    def test_alert(self) -> None:
        result = self.post("/api/control/test-alert")
        QMessageBox.information(None, APP_DISPLAY_NAME, "Test alert recorded." if result.get("ok") else str(result))

    def restart_service(self) -> None:
        if os.name == "nt":
            subprocess.Popen(["powershell.exe", "-NoProfile", "-Command", "Restart-Service WarwickWatchdog -ErrorAction SilentlyContinue"], creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            QMessageBox.information(None, APP_DISPLAY_NAME, "Service restart is only automated on Windows.")

    def open_logs(self) -> None:
        path = Path.cwd() / "logs"
        path.mkdir(exist_ok=True)
        if os.name == "nt":
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            webbrowser.open(path.as_uri())

    def on_activate(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.DoubleClick:
            self.open_dashboard()

    def quit_tray(self) -> None:
        self.tray.hide()
        self.app.quit()

    def run(self) -> int:
        return self.app.exec()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default=os.environ.get("WARWICK_WATCHDOG_API", "http://127.0.0.1:8765"))
    args = parser.parse_args()
    sys.exit(TrayApp(args.api).run())


if __name__ == "__main__":
    main()

