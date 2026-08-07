from __future__ import annotations

import json
import os
import re
import subprocess
import time
from typing import Any

from warwick_watchdog.models import Capability, CapabilityStatus, GpuSample, HardwareIdentity, Vendor
from warwick_watchdog.providers.base import GpuProvider


def _num(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if text.lower() in {"", "n/a", "not supported", "none"}:
        return None
    text = re.sub(r"[^0-9.+-]", "", text)
    try:
        return float(text)
    except ValueError:
        return None


class AmdProvider(GpuProvider):
    """Windows AMD GPU collector with automatic backend discovery.

    Backends are intentionally optional. On Warwick's physical workstation this
    will prefer LibreHardwareMonitor/OpenHardwareMonitor WMI sensors when
    present, then Windows CIM/PNP identity and event-log correlation. ADLX can be
    added later without changing the normalized schema.
    """

    name = "amd"

    SENSOR_NAMES = {
        "core_temperature": ("gpu core", "edge", "temperature"),
        "hotspot_temperature": ("hot spot", "hotspot", "junction"),
        "utilization": ("gpu core", "gpu usage", "d3d 3d"),
        "vram": ("gpu memory", "vram"),
        "power": ("gpu power", "asic power", "total board power"),
        "fan": ("gpu fan", "fan"),
        "core_clock": ("gpu core", "core clock", "graphics clock"),
        "memory_clock": ("gpu memory", "memory clock"),
    }

    def __init__(self) -> None:
        super().__init__()
        self.backends = self.discover_backends()
        self._identity_cache: list[HardwareIdentity] | None = None
        self._identity_cache_time = 0.0
        self._sensor_cache: list[dict[str, Any]] = []
        self._sensor_cache_time = 0.0
        self._event_cache: list[dict[str, Any]] = []
        self._event_cache_time = 0.0
        self.health.available = bool(self.backends)
        self.health.degraded = "sensors" not in self.backends
        self.health.capabilities = {name: "available" for name in self.backends}

    def discover_backends(self) -> list[str]:
        if os.name != "nt":
            return []
        backends: list[str] = []
        if self._powershell_json("Get-CimInstance Win32_VideoController | Select-Object -First 1 Name | ConvertTo-Json -Compress", timeout=5):
            backends.append("cim")
        if self._powershell_json("Get-CimInstance -Namespace root\\LibreHardwareMonitor -ClassName Sensor -ErrorAction SilentlyContinue | Select-Object -First 1 Name | ConvertTo-Json -Compress", timeout=5):
            backends.append("sensors")
        elif self._powershell_json("Get-CimInstance -Namespace root\\OpenHardwareMonitor -ClassName Sensor -ErrorAction SilentlyContinue | Select-Object -First 1 Name | ConvertTo-Json -Compress", timeout=5):
            backends.append("sensors")
        return backends

    def discover(self) -> list[GpuSample]:
        return self.sample()

    def sample(self) -> list[GpuSample]:
        started = time.perf_counter()
        try:
            identities = self._amd_identities()
            sensor_rows = self._sensor_rows()
            events = self.recent_driver_events()
            samples: list[GpuSample] = []
            for ident in identities:
                sample = GpuSample(identity=ident)
                self._apply_sensors(sample, sensor_rows)
                sample.driver_events = events
                self._mark_capabilities(sample)
                samples.append(sample)
            self.health.samples_collected += 1
            self.health.available = bool(samples)
            return samples
        except Exception as exc:
            self.health.missed_samples += 1
            self.health.last_error = str(exc)
            self.health.available = False
            return []
        finally:
            self.health.last_latency_ms = round((time.perf_counter() - started) * 1000, 2)

    def _amd_identities(self) -> list[HardwareIdentity]:
        now = time.monotonic()
        if self._identity_cache is not None and now - self._identity_cache_time < 300:
            return self._identity_cache
        ps = (
            "Get-CimInstance Win32_VideoController | "
            "Where-Object { $_.Name -match 'AMD|Radeon|ATI' -or $_.AdapterCompatibility -match 'AMD|ATI' } | "
            "Select-Object Name,PNPDeviceID,DeviceID,AdapterCompatibility,DriverVersion,VideoProcessor | ConvertTo-Json -Compress"
        )
        data = self._powershell_json(ps, timeout=8)
        rows = data if isinstance(data, list) else ([data] if data else [])
        identities: list[HardwareIdentity] = []
        for idx, row in enumerate(rows):
            pnp = row.get("PNPDeviceID") or row.get("DeviceID") or f"amd-index-{idx}"
            pci = self._pci_from_pnp(str(pnp))
            identities.append(
                HardwareIdentity(
                    stable_id=f"amd:{pnp}",
                    vendor=Vendor.AMD,
                    name=row.get("Name") or row.get("VideoProcessor") or "AMD GPU",
                    pci_bus_id=pci,
                    pci_device_id=str(pnp),
                    driver_version=row.get("DriverVersion"),
                    provider="windows-cim",
                )
            )
        self._identity_cache = identities
        self._identity_cache_time = now
        return identities

    def _sensor_rows(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        if now - self._sensor_cache_time < 5:
            return self._sensor_cache
        namespaces = ("root\\LibreHardwareMonitor", "root\\OpenHardwareMonitor")
        for ns in namespaces:
            ps = (
                f"Get-CimInstance -Namespace {ns} -ClassName Sensor -ErrorAction SilentlyContinue | "
                "Where-Object { $_.Name -match 'GPU|VRAM|Memory|Fan|Clock|Power|Temperature|Hot' -or $_.Identifier -match 'gpu|amdgpu' } | "
                "Select-Object Name,SensorType,Value,Min,Max,Identifier,Hardware | ConvertTo-Json -Compress"
            )
            data = self._powershell_json(ps, timeout=8)
            if data:
                rows = data if isinstance(data, list) else [data]
                self._sensor_cache = rows
                self._sensor_cache_time = now
                return rows
        self._sensor_cache = []
        self._sensor_cache_time = now
        return []

    def _apply_sensors(self, sample: GpuSample, rows: list[dict[str, Any]]) -> None:
        for row in rows:
            name = f"{row.get('Name','')} {row.get('SensorType','')} {row.get('Identifier','')}".lower()
            val = _num(row.get("Value"))
            if val is None:
                continue
            if any(k in name for k in self.SENSOR_NAMES["hotspot_temperature"]):
                sample.hotspot_temperature_c = val
            elif "temperature" in name and any(k in name for k in self.SENSOR_NAMES["core_temperature"]):
                sample.temperature_c = val
            elif "load" in name or "%" in name or any(k in name for k in self.SENSOR_NAMES["utilization"]):
                if "memory" not in name and "vram" not in name:
                    sample.utilization_percent = val
            elif any(k in name for k in self.SENSOR_NAMES["vram"]):
                sample.vram_used_mib = val if val > 100 else None
                sample.raw.setdefault("vram_sensor_value", val)
            elif any(k in name for k in self.SENSOR_NAMES["power"]):
                sample.board_power_w = val
            elif any(k in name for k in self.SENSOR_NAMES["fan"]):
                sample.fan_percent = val
            elif any(k in name for k in self.SENSOR_NAMES["memory_clock"]):
                sample.memory_clock_mhz = val
            elif any(k in name for k in self.SENSOR_NAMES["core_clock"]):
                sample.graphics_clock_mhz = val
        sample.performance_limits = self._performance_limits(sample)

    def _mark_capabilities(self, sample: GpuSample) -> None:
        fields = {
            "temperature_c": sample.temperature_c,
            "hotspot_temperature_c": sample.hotspot_temperature_c,
            "utilization_percent": sample.utilization_percent,
            "vram": sample.vram_used_mib,
            "board_power_w": sample.board_power_w,
            "fan_percent": sample.fan_percent,
            "clocks": sample.graphics_clock_mhz or sample.memory_clock_mhz,
            "driver_events": sample.driver_events,
        }
        for key, value in fields.items():
            status = CapabilityStatus.AVAILABLE if value not in (None, [], {}) else CapabilityStatus.UNAVAILABLE
            provider = "Libre/OpenHardwareMonitor" if key != "driver_events" else "Windows Event Log"
            sample.capabilities[key] = Capability(status, provider, "AMD backend discovered; sensor may require LibreHardwareMonitor service")

    def _performance_limits(self, sample: GpuSample) -> list[str]:
        limits: list[str] = []
        if sample.hotspot_temperature_c and sample.hotspot_temperature_c >= 100:
            limits.append("hotspot_thermal_limit")
        if sample.temperature_c and sample.temperature_c >= 90:
            limits.append("core_thermal_limit")
        if sample.board_power_w and sample.power_limit_w and sample.board_power_w >= sample.power_limit_w * 0.97:
            limits.append("power_limit")
        return limits

    def recent_driver_events(self, minutes: int = 60) -> list[dict[str, Any]]:
        now = time.monotonic()
        if now - self._event_cache_time < 30:
            return self._event_cache
        if os.name != "nt":
            return []
        providers = "'amdkmdag','amdwddmg','Display','Microsoft-Windows-WHEA-Logger','Microsoft-Windows-Kernel-PnP'"
        ps = (
            "$start=(Get-Date).AddMinutes(-%d); "
            "Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=$start} -ErrorAction SilentlyContinue | "
            "Where-Object { @(%s) -contains $_.ProviderName -or $_.Message -match 'AMD|Radeon|amdkmdag|amdwddmg|WHEA|display driver|reset|timeout|stopped responding|device.*disappear' } | "
            "Select-Object -First 80 TimeCreated,Id,ProviderName,LevelDisplayName,Message | ConvertTo-Json -Compress"
        ) % (minutes, providers)
        data = self._powershell_json(ps, timeout=10)
        rows = data if isinstance(data, list) else ([data] if data else [])
        self._event_cache = [row for row in rows if self._is_amd_driver_event(row)]
        self._event_cache_time = now
        return self._event_cache

    def _is_amd_driver_event(self, row: dict[str, Any]) -> bool:
        provider = str(row.get("ProviderName") or row.get("provider_name") or "").lower()
        message = str(row.get("Message") or row.get("message") or "").lower()
        event_id = int(row.get("Id") or row.get("event_id") or 0)
        amd_provider = provider in {
            "amdkmdag",
            "amdwddmg",
            "display",
            "microsoft-windows-whea-logger",
            "microsoft-windows-kernel-pnp",
        }
        gpu_words = ("amd", "radeon", "amdkmdag", "amdwddmg", "display driver", "video", "gpu")
        critical_words = ("whea", "timeout", "tdr", "stopped responding", "reset", "crash", "bugcheck", "device disappeared", "device not migrated")
        if amd_provider and any(word in message for word in critical_words):
            return True
        if event_id in {4101, 17, 18, 19, 41, 1001} and any(word in message for word in gpu_words) and any(word in message for word in critical_words):
            return True
        return False

    def _powershell_json(self, command: str, timeout: int = 8) -> Any:
        if os.name != "nt":
            return None
        p = subprocess.run(["powershell.exe", "-NoProfile", "-Command", command], capture_output=True, text=True, timeout=timeout)
        if p.returncode != 0 or not p.stdout.strip():
            return None
        return json.loads(p.stdout)

    def _pci_from_pnp(self, pnp: str) -> str | None:
        match = re.search(r"PCI\\VEN_[0-9A-F]+&DEV_([0-9A-F]+).*?\\([^\\]+)", pnp, re.I)
        return match.group(0) if match else None
