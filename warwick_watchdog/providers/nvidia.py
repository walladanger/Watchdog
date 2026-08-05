from __future__ import annotations

import csv
import os
import re
import shutil
import subprocess
import time
from io import StringIO
from typing import Any

from warwick_watchdog.models import (
    Capability,
    CapabilityStatus,
    GpuProcess,
    GpuSample,
    HardwareIdentity,
    Vendor,
)
from warwick_watchdog.providers.base import GpuProvider


def _num(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if text.lower() in {"", "n/a", "[n/a]", "not supported", "none"}:
        return None
    text = re.sub(r"[^0-9.+-]", "", text)
    try:
        return float(text)
    except ValueError:
        return None


class NvidiaProvider(GpuProvider):
    """NVIDIA collector using persistent NVML first, nvidia-smi fallback second."""

    name = "nvidia"

    def __init__(self, smi_path: str | None = None) -> None:
        super().__init__()
        self.smi_path = smi_path or shutil.which("nvidia-smi")
        self._nvml: Any | None = None
        self._nvml_ready = False
        self._driver_version: str | None = None
        self._xid_cache: list[dict[str, Any]] = []
        self._xid_cache_time = 0.0
        self._process_cache_by_index: dict[int, list[GpuProcess]] = {}
        self._process_cache_time = 0.0
        self._init_nvml()

    def _init_nvml(self) -> None:
        try:
            import pynvml  # type: ignore

            pynvml.nvmlInit()
            self._nvml = pynvml
            self._nvml_ready = True
            raw = pynvml.nvmlSystemGetDriverVersion()
            self._driver_version = raw.decode() if isinstance(raw, bytes) else str(raw)
            self.health.available = True
            self.health.capabilities["backend"] = "nvml"
        except Exception as exc:
            self._nvml_ready = False
            self.health.degraded = bool(self.smi_path)
            self.health.available = bool(self.smi_path)
            self.health.last_error = str(exc)
            self.health.capabilities["backend"] = "nvidia-smi" if self.smi_path else "unavailable"

    def discover(self) -> list[GpuSample]:
        return self.sample()

    def sample(self) -> list[GpuSample]:
        started = time.perf_counter()
        try:
            samples = self._sample_nvml() if self._nvml_ready else self._sample_smi()
            self.health.samples_collected += 1
            self.health.available = True
            return samples
        except Exception as exc:
            if self._nvml_ready and self.smi_path:
                self.health.degraded = True
                self.health.last_error = f"NVML failed, using nvidia-smi: {exc}"
                try:
                    samples = self._sample_smi()
                    self.health.samples_collected += 1
                    return samples
                finally:
                    self.health.last_latency_ms = round((time.perf_counter() - started) * 1000, 2)
            self.health.missed_samples += 1
            self.health.last_error = str(exc)
            self.health.available = False
            return []
        finally:
            self.health.last_latency_ms = round((time.perf_counter() - started) * 1000, 2)

    def _identity(self, index: int, name: str, uuid: str | None, pci: str | None) -> HardwareIdentity:
        stable = uuid or pci or f"nvidia-index-{index}"
        return HardwareIdentity(
            stable_id=f"nvidia:{stable}",
            vendor=Vendor.NVIDIA,
            name=name,
            uuid=uuid,
            pci_bus_id=pci,
            driver_version=self._driver_version,
            provider=self.health.capabilities.get("backend", "nvidia"),
        )

    def _cap(self, key: str, ok: bool, provider: str = "nvml", detail: str = "") -> tuple[str, Capability]:
        return key, Capability(CapabilityStatus.AVAILABLE if ok else CapabilityStatus.UNAVAILABLE, provider, detail)

    def _sample_nvml(self) -> list[GpuSample]:
        nv = self._nvml
        count = nv.nvmlDeviceGetCount()
        out: list[GpuSample] = []
        for index in range(count):
            h = nv.nvmlDeviceGetHandleByIndex(index)
            name_raw = nv.nvmlDeviceGetName(h)
            name = name_raw.decode() if isinstance(name_raw, bytes) else str(name_raw)
            uuid_raw = nv.nvmlDeviceGetUUID(h)
            uuid = uuid_raw.decode() if isinstance(uuid_raw, bytes) else str(uuid_raw)
            pci_info = nv.nvmlDeviceGetPciInfo(h)
            pci = getattr(pci_info, "busId", None)
            if isinstance(pci, bytes):
                pci = pci.decode()
            sample = GpuSample(identity=self._identity(index, name, uuid, pci))
            sample.raw["index"] = index

            def get(key: str, fn, transform=lambda x: x) -> None:
                try:
                    setattr(sample, key, transform(fn()))
                    sample.capabilities[key] = Capability(CapabilityStatus.AVAILABLE, "nvml")
                except Exception as exc:
                    sample.capabilities[key] = Capability(CapabilityStatus.UNAVAILABLE, "nvml", last_error=str(exc))

            get("temperature_c", lambda: nv.nvmlDeviceGetTemperature(h, nv.NVML_TEMPERATURE_GPU), float)
            get("fan_percent", lambda: nv.nvmlDeviceGetFanSpeed(h), float)
            get("sm_clock_mhz", lambda: nv.nvmlDeviceGetClockInfo(h, nv.NVML_CLOCK_SM), float)
            get("memory_clock_mhz", lambda: nv.nvmlDeviceGetClockInfo(h, nv.NVML_CLOCK_MEM), float)
            get("graphics_clock_mhz", lambda: nv.nvmlDeviceGetClockInfo(h, nv.NVML_CLOCK_GRAPHICS), float)
            try:
                util = nv.nvmlDeviceGetUtilizationRates(h)
                sample.utilization_percent = float(util.gpu)
                sample.capabilities["utilization_percent"] = Capability(CapabilityStatus.AVAILABLE, "nvml")
            except Exception as exc:
                sample.capabilities["utilization_percent"] = Capability(CapabilityStatus.UNAVAILABLE, "nvml", last_error=str(exc))
            try:
                mem = nv.nvmlDeviceGetMemoryInfo(h)
                sample.vram_used_mib = round(mem.used / 1048576, 2)
                sample.vram_total_mib = round(mem.total / 1048576, 2)
                sample.capabilities["vram"] = Capability(CapabilityStatus.AVAILABLE, "nvml")
            except Exception as exc:
                sample.capabilities["vram"] = Capability(CapabilityStatus.UNAVAILABLE, "nvml", last_error=str(exc))
            try:
                sample.board_power_w = round(nv.nvmlDeviceGetPowerUsage(h) / 1000, 2)
                sample.capabilities["board_power_w"] = Capability(CapabilityStatus.AVAILABLE, "nvml")
            except Exception as exc:
                sample.capabilities["board_power_w"] = Capability(CapabilityStatus.UNAVAILABLE, "nvml", last_error=str(exc))
            try:
                sample.power_limit_w = round(nv.nvmlDeviceGetPowerManagementLimit(h) / 1000, 2)
            except Exception:
                pass
            try:
                sample.pcie_link_gen = str(nv.nvmlDeviceGetCurrPcieLinkGeneration(h))
                sample.pcie_link_width = str(nv.nvmlDeviceGetCurrPcieLinkWidth(h))
            except Exception:
                pass
            try:
                reasons = nv.nvmlDeviceGetCurrentClocksThrottleReasons(h)
                sample.raw["throttle_mask"] = int(reasons)
                sample.throttle_reasons = self._decode_throttle_mask(int(reasons), nv)
            except Exception:
                pass
            sample.processes = self._nvml_processes(index, h)
            sample.xid_errors = self._recent_xid_events()
            out.append(sample)
        return out

    def _nvml_processes(self, index: int, handle: Any) -> list[GpuProcess]:
        now = time.monotonic()
        if now - self._process_cache_time < 5 and index in self._process_cache_by_index:
            return self._process_cache_by_index[index]
        nv = self._nvml
        processes: list[GpuProcess] = []
        try:
            for p in nv.nvmlDeviceGetComputeRunningProcesses(handle):
                processes.append(GpuProcess(pid=int(p.pid), used_vram_mib=round(getattr(p, "usedGpuMemory", 0) / 1048576, 2), type="compute"))
        except Exception:
            pass
        self._process_cache_by_index[index] = processes
        self._process_cache_time = now
        return processes

    def _decode_throttle_mask(self, mask: int, nv: Any) -> list[str]:
        names = {
            "gpu_idle": getattr(nv, "nvmlClocksThrottleReasonGpuIdle", 0),
            "applications_clocks_setting": getattr(nv, "nvmlClocksThrottleReasonApplicationsClocksSetting", 0),
            "sw_power_cap": getattr(nv, "nvmlClocksThrottleReasonSwPowerCap", 0),
            "hw_slowdown": getattr(nv, "nvmlClocksThrottleReasonHwSlowdown", 0),
            "sync_boost": getattr(nv, "nvmlClocksThrottleReasonSyncBoost", 0),
            "sw_thermal_slowdown": getattr(nv, "nvmlClocksThrottleReasonSwThermalSlowdown", 0),
            "hw_thermal_slowdown": getattr(nv, "nvmlClocksThrottleReasonHwThermalSlowdown", 0),
            "hw_power_brake": getattr(nv, "nvmlClocksThrottleReasonHwPowerBrakeSlowdown", 0),
        }
        return [name for name, bit in names.items() if bit and mask & int(bit)]

    def _sample_smi(self) -> list[GpuSample]:
        if not self.smi_path:
            return []
        query = (
            "index,name,uuid,pci.bus_id,driver_version,temperature.gpu,utilization.gpu,"
            "memory.used,memory.total,power.draw,power.limit,fan.speed,clocks.sm,clocks.mem,"
            "clocks.gr,pcie.link.gen.current,pcie.link.width.current,clocks_throttle_reasons.active"
        )
        proc = subprocess.run(
            [self.smi_path, f"--query-gpu={query}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=8,
            check=True,
            env={**os.environ, "CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES", "")},
        )
        rows = csv.reader(StringIO(proc.stdout))
        out: list[GpuSample] = []
        for row in rows:
            if len(row) < 18:
                continue
            row = [x.strip() for x in row]
            index = int(_num(row[0]) or 0)
            self._driver_version = row[4] or self._driver_version
            sample = GpuSample(identity=self._identity(index, row[1], row[2] or None, row[3] or None))
            sample.temperature_c = _num(row[5])
            sample.utilization_percent = _num(row[6])
            sample.vram_used_mib = _num(row[7])
            sample.vram_total_mib = _num(row[8])
            sample.board_power_w = _num(row[9])
            sample.power_limit_w = _num(row[10])
            sample.fan_percent = _num(row[11])
            sample.sm_clock_mhz = _num(row[12])
            sample.memory_clock_mhz = _num(row[13])
            sample.graphics_clock_mhz = _num(row[14])
            sample.pcie_link_gen = row[15] or None
            sample.pcie_link_width = row[16] or None
            throttle = ",".join(row[17:]).strip()
            sample.throttle_reasons = [] if throttle.lower() in {"", "not active", "none", "n/a"} else [throttle]
            sample.processes = self._sample_smi_processes()
            sample.xid_errors = self._recent_xid_events()
            for field in ("temperature_c", "utilization_percent", "vram", "board_power_w", "fan_percent", "clocks"):
                sample.capabilities[field] = Capability(CapabilityStatus.AVAILABLE, "nvidia-smi")
            out.append(sample)
        return out

    def _sample_smi_processes(self) -> list[GpuProcess]:
        if not self.smi_path:
            return []
        try:
            p = subprocess.run(
                [self.smi_path, "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=5,
                check=True,
            )
        except Exception:
            return []
        processes: list[GpuProcess] = []
        for row in csv.reader(StringIO(p.stdout)):
            if len(row) >= 3:
                processes.append(GpuProcess(pid=int(_num(row[0]) or 0), name=row[1].strip(), used_vram_mib=_num(row[2]), type="compute"))
        return processes

    def _recent_xid_events(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        if now - self._xid_cache_time < 30:
            return self._xid_cache
        if os.name != "nt":
            return []
        ps = (
            "Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='nvlddmkm'; StartTime=(Get-Date).AddMinutes(-30)} "
            "-ErrorAction SilentlyContinue | Select-Object -First 20 TimeCreated,Id,ProviderName,Message | ConvertTo-Json -Compress"
        )
        try:
            p = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=6)
            text = p.stdout.strip()
            if not text:
                return []
            import json

            data = json.loads(text)
            events = data if isinstance(data, list) else [data]
            self._xid_cache = [e for e in events if "xid" in str(e.get("Message", "")).lower()]
            self._xid_cache_time = now
            return self._xid_cache
        except Exception:
            return []
