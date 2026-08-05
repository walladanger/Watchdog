from __future__ import annotations

import json
import os
import subprocess
from typing import Any


CRITICAL_EVENT_PATTERNS = (
    "WHEA",
    "LiveKernelEvent",
    "display driver",
    "stopped responding",
    "reset",
    "TDR",
    "VIDEO_TDR",
    "nvlddmkm",
    "amdkmdag",
    "amdwddmg",
    "device disappeared",
)


def recent_windows_gpu_events(minutes: int = 30) -> list[dict[str, Any]]:
    if os.name != "nt":
        return []
    providers = "'Display','nvlddmkm','amdkmdag','amdwddmg','Microsoft-Windows-WHEA-Logger','Microsoft-Windows-Kernel-PnP'"
    ps = (
        "$start=(Get-Date).AddMinutes(-%d); "
        "Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=$start} -ErrorAction SilentlyContinue | "
        "Where-Object { @(%s) -contains $_.ProviderName -or $_.Message -match 'WHEA|display driver|stopped responding|reset|TDR|device.*disappear|GPU' } | "
        "Select-Object -First 100 TimeCreated,Id,ProviderName,LevelDisplayName,Message | ConvertTo-Json -Compress"
    ) % (minutes, providers)
    try:
        p = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=10)
        if p.returncode != 0 or not p.stdout.strip():
            return []
        data = json.loads(p.stdout)
        return data if isinstance(data, list) else [data]
    except Exception:
        return []


def is_critical_event(event: dict[str, Any]) -> bool:
    text = json.dumps(event, default=str)
    return any(pattern.lower() in text.lower() for pattern in CRITICAL_EVENT_PATTERNS)

