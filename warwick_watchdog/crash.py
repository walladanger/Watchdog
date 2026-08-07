from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Any

from warwick_watchdog.naming import APP_DISPLAY_NAME, APP_VERSION


CRASH_EVENT_IDS = {41, 1001, 6008}
CONTEXT_EVENT_IDS = {1, 17, 18, 19, 41, 1001, 6008, 129, 4101}


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    if text.startswith("/Date("):
        match = re.search(r"/Date\((\d+)", text)
        if match:
            return datetime.fromtimestamp(int(match.group(1)) / 1000, timezone.utc)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def _run_powershell(script: str, timeout: int = 20) -> list[dict[str, Any]]:
    if os.name != "nt":
        return []
    try:
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except Exception:
        return []
    if completed.returncode != 0 or not completed.stdout.strip():
        return []
    try:
        data = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        return [_clean_event(data)]
    if isinstance(data, list):
        return [_clean_event(row) for row in data if isinstance(row, dict)]
    return []


def _clean_text(text: str) -> str:
    return (
        text.replace("\u200e", "")
        .replace("\u200f", "")
        .replace("â€Ž", "")
        .replace("â€�", "")
        .replace("\ufeff", "")
    )


def _clean_event(event: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, value in event.items():
        if isinstance(value, str):
            cleaned[key] = _clean_text(value)
        else:
            cleaned[key] = value
    return cleaned


def recent_system_events(days: int = 3) -> list[dict[str, Any]]:
    script = f"""
$start=(Get-Date).AddDays(-{int(days)});
Get-WinEvent -FilterHashtable @{{LogName='System'; StartTime=$start}} -ErrorAction SilentlyContinue |
Where-Object {{
  @({",".join(str(i) for i in sorted(CONTEXT_EVENT_IDS))}) -contains $_.Id -or
  $_.ProviderName -match 'WHEA|Display|nvlddmkm|amdkmdag|amdwddmg|Kernel-Power|WER-SystemErrorReporting|storahci|Kernel-PnP' -or
  $_.Message -match 'bugcheck|unexpected|WHEA|display driver|stopped responding|reset|TDR|device.*disappear|bad memory'
}} |
Sort-Object TimeCreated -Descending |
Select-Object -First 300 @{{Name='time_created_utc';Expression={{$_.TimeCreated.ToUniversalTime().ToString('o')}}}},
  @{{Name='event_id';Expression={{$_.Id}}}},
  @{{Name='provider_name';Expression={{$_.ProviderName}}}},
  @{{Name='level';Expression={{$_.LevelDisplayName}}}},
  @{{Name='message';Expression={{$_.Message}}}} |
ConvertTo-Json -Depth 4 -Compress
"""
    return _run_powershell(script)


def system_events_around(center_utc: datetime, before_minutes: int = 30, after_minutes: int = 45) -> list[dict[str, Any]]:
    start = center_utc - timedelta(minutes=before_minutes)
    end = center_utc + timedelta(minutes=after_minutes)
    script = f"""
$start=[datetime]::Parse('{start.isoformat()}').ToLocalTime();
$end=[datetime]::Parse('{end.isoformat()}').ToLocalTime();
Get-WinEvent -FilterHashtable @{{LogName='System'; StartTime=$start; EndTime=$end}} -ErrorAction SilentlyContinue |
Where-Object {{
  @({",".join(str(i) for i in sorted(CONTEXT_EVENT_IDS))}) -contains $_.Id -or
  $_.ProviderName -match 'WHEA|Display|nvlddmkm|amdkmdag|amdwddmg|Kernel-Power|WER-SystemErrorReporting|storahci|Kernel-PnP|Memory-Diagnostic' -or
  $_.Message -match 'bugcheck|unexpected|WHEA|display driver|stopped responding|reset|TDR|device.*disappear|bad memory'
}} |
Sort-Object TimeCreated |
Select-Object @{{Name='time_created_utc';Expression={{$_.TimeCreated.ToUniversalTime().ToString('o')}}}},
  @{{Name='event_id';Expression={{$_.Id}}}},
  @{{Name='provider_name';Expression={{$_.ProviderName}}}},
  @{{Name='level';Expression={{$_.LevelDisplayName}}}},
  @{{Name='message';Expression={{$_.Message}}}} |
ConvertTo-Json -Depth 4 -Compress
"""
    return _run_powershell(script)


def latest_crash_marker(days: int = 7) -> dict[str, Any] | None:
    events = recent_system_events(days=days)
    preferred: list[dict[str, Any]] = []
    fallback: list[dict[str, Any]] = []
    for event in events:
        event_id = int(event.get("event_id") or 0)
        provider = str(event.get("provider_name") or "")
        message = str(event.get("message") or "")
        if event_id == 1001 and ("bugcheck" in message.lower() or "dump was saved" in message.lower()):
            preferred.append(event)
        if event_id in CRASH_EVENT_IDS and provider in {"Microsoft-Windows-Kernel-Power", "EventLog"}:
            fallback.append(event)
    if preferred:
        return _enrich_crash_marker(preferred[0], events)
    if fallback:
        return _enrich_crash_marker(fallback[0], events)
    return None


def _enrich_crash_marker(marker: dict[str, Any], events: list[dict[str, Any]]) -> dict[str, Any]:
    message = str(marker.get("message") or "")
    bugcheck = re.search(r"bugcheck was:\s*([^\.]+)", message, re.IGNORECASE)
    dump = re.search(r"dump was saved in:\s*([^\.]+\.dmp)", message, re.IGNORECASE)
    marker = dict(marker)
    marker["bugcheck_code"] = bugcheck.group(1).strip() if bugcheck else None
    marker["dump_path"] = dump.group(1).strip() if dump else None
    marker_time = parse_utc(marker.get("time_created_utc")) or datetime.now(timezone.utc)
    paired = []
    for event in events:
        dt = parse_utc(event.get("time_created_utc"))
        if not dt:
            continue
        if abs((dt - marker_time).total_seconds()) <= 1800:
            paired.append(event)
            if int(event.get("event_id") or 0) == 6008 and event.get("message"):
                marker["unexpected_shutdown_text"] = event.get("message")
    marker["paired_events"] = paired[:25]
    return marker


def _summarize_sample(sample: dict[str, Any] | None) -> dict[str, Any] | None:
    if not sample:
        return None
    gpus = []
    for gpu in sample.get("gpus") or []:
        identity = gpu.get("identity") or {}
        gpus.append(
            {
                "stable_id": identity.get("stable_id"),
                "name": identity.get("name"),
                "vendor": identity.get("vendor"),
                "role": gpu.get("role"),
                "utilization_percent": gpu.get("utilization_percent"),
                "temperature_c": gpu.get("temperature_c"),
                "hotspot_temperature_c": gpu.get("hotspot_temperature_c"),
                "vram_used_mib": gpu.get("vram_used_mib"),
                "vram_total_mib": gpu.get("vram_total_mib"),
                "board_power_w": gpu.get("board_power_w"),
                "fan_percent": gpu.get("fan_percent"),
                "throttle_reasons": gpu.get("throttle_reasons") or [],
                "performance_limits": gpu.get("performance_limits") or [],
                "driver_events": gpu.get("driver_events") or [],
                "processes": gpu.get("processes") or [],
            }
        )
    return {
        "created_utc": sample.get("created_utc"),
        "profile": sample.get("profile"),
        "cpu_percent": sample.get("cpu_percent"),
        "memory_percent": sample.get("memory_percent"),
        "commit_percent": sample.get("commit_percent"),
        "pagefile_percent": sample.get("pagefile_percent"),
        "gpus": gpus,
        "active_incidents": sample.get("active_incidents") or [],
        "collector": sample.get("collector") or {},
        "providers": sample.get("providers") or {},
    }


def _plain_language_summary(frame: dict[str, Any]) -> str:
    marker = frame.get("crash_marker") or {}
    nearest = frame.get("nearest_samples") or {}
    windows_events = frame.get("windows_events") or []
    pieces = []
    crash_time = frame.get("crash_time_utc") or marker.get("time_created_utc") or "unknown time"
    pieces.append(f"{APP_DISPLAY_NAME} freeze frame for crash marker at {crash_time}.")
    if marker.get("bugcheck_code"):
        pieces.append(f"Windows reported bugcheck {marker['bugcheck_code']}.")
    if marker.get("dump_path"):
        pieces.append(f"The minidump path is {marker['dump_path']}.")
    if marker.get("unexpected_shutdown_text"):
        pieces.append(f"Windows also reported: {marker['unexpected_shutdown_text']}")
    before = nearest.get("before")
    after = nearest.get("after")
    if before and after:
        pieces.append(f"Nearest Watchdog samples bracket the event from {before.get('created_utc')} to {after.get('created_utc')}.")
    elif before:
        pieces.append(f"The nearest Watchdog sample before the marker is {before.get('created_utc')}; no after sample was found in the requested window.")
    elif after:
        pieces.append(f"The nearest Watchdog sample after the marker is {after.get('created_utc')}; no pre-crash Watchdog sample was found in the requested window.")
    else:
        pieces.append("No Watchdog telemetry sample exists inside the requested crash window, so Windows events are the primary evidence for the exact crash moment.")
    if any(str(e.get("provider_name")) == "storahci" for e in windows_events):
        pieces.append("Storage-controller reset events occurred near the crash/reboot window.")
    if any("bad memory" in str(e.get("message", "")).lower() or "removed bad memory" in str(e.get("message", "")).lower() for e in windows_events):
        pieces.append("A Windows memory diagnostic event indicates bad memory regions were removed.")
    critical_incidents = [i for i in frame.get("incidents") or [] if i.get("severity") == "critical"]
    if critical_incidents:
        pieces.append(f"Watchdog recorded {len(critical_incidents)} critical incident rows in the analysis window.")
    return " ".join(pieces)


def build_freeze_frame(
    store: Any,
    crash_time_utc: str | None = None,
    *,
    before_minutes: int = 30,
    after_minutes: int = 60,
    latest_sample: dict[str, Any] | None = None,
    sample_limit: int = 600,
) -> dict[str, Any]:
    marker = latest_crash_marker() if crash_time_utc is None else {"time_created_utc": crash_time_utc}
    center = parse_utc(crash_time_utc or (marker or {}).get("time_created_utc")) or datetime.now(timezone.utc)
    start = center - timedelta(minutes=before_minutes)
    end = center + timedelta(minutes=after_minutes)
    samples = store.samples_between(iso_utc(start), iso_utc(end), limit=max(1, min(sample_limit, 5000)))
    nearest = store.nearest_samples(iso_utc(center))
    incidents = store.incidents_between(iso_utc(start), iso_utc(end), limit=1000)
    windows_events = system_events_around(center, before_minutes=before_minutes, after_minutes=after_minutes)
    event_key = f"freeze-frame-{center.strftime('%Y%m%d-%H%M%S')}"
    frame: dict[str, Any] = {
        "app_name": APP_DISPLAY_NAME,
        "app_version": APP_VERSION,
        "event_key": event_key,
        "created_utc": iso_utc(datetime.now(timezone.utc)),
        "crash_time_utc": iso_utc(center),
        "window": {
            "before_minutes": before_minutes,
            "after_minutes": after_minutes,
            "start_utc": iso_utc(start),
            "end_utc": iso_utc(end),
        },
        "crash_marker": marker,
        "windows_events": windows_events,
        "samples": samples,
        "nearest_samples": {"before": _summarize_sample(nearest.get("before")), "after": _summarize_sample(nearest.get("after"))},
        "latest_sample": _summarize_sample(latest_sample),
        "incidents": incidents,
        "provider_health": store.provider_health(),
        "counts": {
            "samples_in_window": len(samples),
            "sample_limit": max(1, min(sample_limit, 5000)),
            "windows_events_in_window": len(windows_events),
            "incidents_in_window": len(incidents),
        },
    }
    frame["plain_language_summary"] = _plain_language_summary(frame)
    return frame
