from __future__ import annotations

import json
import os
import subprocess
import time
from typing import Any

from warwick_watchdog.models import Capability, CapabilityStatus, GpuSample, HardwareIdentity, Vendor
from warwick_watchdog.providers.base import GpuProvider


class GenericGpuProvider(GpuProvider):
    """Fallback identity-only GPU provider for unsupported or sensor-less systems."""

    name = "generic"

    def discover(self) -> list[GpuSample]:
        return self.sample()

    def sample(self) -> list[GpuSample]:
        started = time.perf_counter()
        try:
            samples = self._windows_video_controllers() if os.name == "nt" else []
            self.health.available = bool(samples)
            self.health.degraded = True
            self.health.samples_collected += 1
            return samples
        except Exception as exc:
            self.health.missed_samples += 1
            self.health.last_error = str(exc)
            return []
        finally:
            self.health.last_latency_ms = round((time.perf_counter() - started) * 1000, 2)

    def _windows_video_controllers(self) -> list[GpuSample]:
        ps = (
            "Get-CimInstance Win32_VideoController | "
            "Select-Object Name,PNPDeviceID,AdapterCompatibility,DriverVersion,AdapterRAM | ConvertTo-Json -Compress"
        )
        p = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=8)
        if p.returncode != 0 or not p.stdout.strip():
            return []
        data: Any = json.loads(p.stdout)
        rows = data if isinstance(data, list) else [data]
        samples: list[GpuSample] = []
        for idx, row in enumerate(rows):
            vendor = Vendor.UNKNOWN
            vendor_text = f"{row.get('Name','')} {row.get('AdapterCompatibility','')}".lower()
            if "nvidia" in vendor_text:
                vendor = Vendor.NVIDIA
            elif "amd" in vendor_text or "radeon" in vendor_text or "ati" in vendor_text:
                vendor = Vendor.AMD
            ident = HardwareIdentity(
                stable_id=f"generic:{row.get('PNPDeviceID') or idx}",
                vendor=vendor if vendor != Vendor.UNKNOWN else Vendor.GENERIC,
                name=row.get("Name") or "Display adapter",
                pci_device_id=row.get("PNPDeviceID"),
                driver_version=row.get("DriverVersion"),
                provider="windows-cim",
            )
            sample = GpuSample(identity=ident)
            ram = row.get("AdapterRAM")
            if ram:
                sample.vram_total_mib = round(float(ram) / 1048576, 2)
            sample.capabilities["identity"] = Capability(CapabilityStatus.AVAILABLE, "windows-cim")
            sample.capabilities["sensors"] = Capability(CapabilityStatus.UNAVAILABLE, "windows-cim", "identity-only fallback")
            samples.append(sample)
        return samples

