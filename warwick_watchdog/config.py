from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


DEFAULT_CONFIG: dict[str, Any] = {
    "database_path": "data/watchdog.db",
    "logs_dir": "logs",
    "exports_dir": "exports",
    "dashboard_dir": "dashboard",
    "api": {"host": "127.0.0.1", "port": 8765},
    "telemetry": {
        "automatic_mode": True,
        "profile": "balanced",
        "low_overhead_interval_seconds": 180.0,
        "balanced_interval_seconds": 90.0,
        "forensic_interval_seconds": 0.5,
        "forensic_burst_seconds": 45,
        "normal_batch_size": 64,
        "normal_flush_seconds": 10,
        "queue_max_samples": 2000,
        "rolling_buffer_samples": 3600,
        "retention_days": 30,
        "retention_max_mb": 512,
    },
    "thresholds": {
        "automatic": True,
        "thermal_core_c": 88,
        "thermal_hotspot_c": 102,
        "pagefile_percent": 85,
        "commit_percent": 90,
        "workload_collapse_util_drop_percent": 55,
        "workload_collapse_seconds": 12,
    },
    "hardware_overrides": {"roles": {}, "ignored_stable_ids": []},
    "notifications": {
        "smtp_host": "",
        "smtp_port": 587,
        "sender_env": "WATCHDOG_SMTP_SENDER",
        "password_env": "WATCHDOG_SMTP_PASSWORD",
        "recipients": [],
    },
}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    path = Path(path or os.environ.get("WARWICK_WATCHDOG_CONFIG", "config.json"))
    if not path.exists():
        return DEFAULT_CONFIG.copy()
    with path.open("r", encoding="utf-8") as f:
        user = json.load(f)
    return deep_merge(DEFAULT_CONFIG, user)


def resolve_path(config: dict[str, Any], key: str, root: Path | None = None) -> Path:
    root = root or Path.cwd()
    p = Path(config[key])
    return p if p.is_absolute() else root / p
