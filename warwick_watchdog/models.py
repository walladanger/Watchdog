from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Vendor(str, Enum):
    NVIDIA = "nvidia"
    AMD = "amd"
    GENERIC = "generic"
    UNKNOWN = "unknown"


class HardwareRole(str, Enum):
    DISPLAY = "display"
    COMPUTE = "compute"
    MIXED = "mixed"
    STANDBY = "standby"
    IGNORED = "ignored"
    UNKNOWN = "unknown"


class CapabilityStatus(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    DEGRADED = "degraded"
    UNSUPPORTED = "unsupported"


@dataclass(slots=True)
class Capability:
    status: CapabilityStatus
    provider: str
    detail: str = ""
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data


@dataclass(slots=True)
class GpuProcess:
    pid: int | None
    name: str | None = None
    used_vram_mib: float | None = None
    sm_util_percent: float | None = None
    enc_util_percent: float | None = None
    dec_util_percent: float | None = None
    type: str | None = None


@dataclass(slots=True)
class HardwareIdentity:
    stable_id: str
    vendor: Vendor
    name: str
    uuid: str | None = None
    pci_bus_id: str | None = None
    pci_device_id: str | None = None
    driver_version: str | None = None
    provider: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["vendor"] = self.vendor.value
        return data


@dataclass(slots=True)
class GpuSample:
    identity: HardwareIdentity
    role: HardwareRole = HardwareRole.UNKNOWN
    timestamp_utc: str = field(default_factory=utcnow_iso)
    temperature_c: float | None = None
    hotspot_temperature_c: float | None = None
    utilization_percent: float | None = None
    vram_used_mib: float | None = None
    vram_total_mib: float | None = None
    board_power_w: float | None = None
    power_limit_w: float | None = None
    fan_percent: float | None = None
    sm_clock_mhz: float | None = None
    memory_clock_mhz: float | None = None
    graphics_clock_mhz: float | None = None
    pcie_link_gen: str | None = None
    pcie_link_width: str | None = None
    throttle_reasons: list[str] = field(default_factory=list)
    performance_limits: list[str] = field(default_factory=list)
    xid_errors: list[dict[str, Any]] = field(default_factory=list)
    driver_events: list[dict[str, Any]] = field(default_factory=list)
    processes: list[GpuProcess] = field(default_factory=list)
    capabilities: dict[str, Capability] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["identity"] = self.identity.to_dict()
        data["role"] = self.role.value
        data["capabilities"] = {k: v.to_dict() for k, v in self.capabilities.items()}
        return data


@dataclass(slots=True)
class SystemSample:
    created_utc: str = field(default_factory=utcnow_iso)
    profile: str = "balanced"
    cpu_percent: float | None = None
    memory_percent: float | None = None
    memory_used_bytes: int | None = None
    memory_available_bytes: int | None = None
    commit_percent: float | None = None
    pagefile_percent: float | None = None
    gpus: list[GpuSample] = field(default_factory=list)
    active_incidents: list[dict[str, Any]] = field(default_factory=list)
    collector: dict[str, Any] = field(default_factory=dict)
    providers: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["gpus"] = [gpu.to_dict() for gpu in self.gpus]
        return data


def capability(provider: str, ok: bool, detail: str = "", err: Exception | str | None = None) -> Capability:
    return Capability(
        CapabilityStatus.AVAILABLE if ok else CapabilityStatus.UNAVAILABLE,
        provider=provider,
        detail=detail,
        last_error=str(err) if err else None,
    )

