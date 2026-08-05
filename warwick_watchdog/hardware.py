from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from warwick_watchdog.models import GpuSample, HardwareRole, Vendor


@dataclass(slots=True)
class HardwareOverride:
    role_by_stable_id: dict[str, HardwareRole] = field(default_factory=dict)
    ignored_stable_ids: set[str] = field(default_factory=set)

    @classmethod
    def from_config(cls, config: dict[str, Any] | None) -> "HardwareOverride":
        config = config or {}
        roles = {
            sid: HardwareRole(str(role))
            for sid, role in config.get("roles", {}).items()
            if str(role) in HardwareRole._value2member_map_
        }
        return cls(role_by_stable_id=roles, ignored_stable_ids=set(config.get("ignored_stable_ids", [])))


class HardwareRegistry:
    """Normalizes multiple provider records into stable hardware identities and roles."""

    def __init__(self, overrides: HardwareOverride | None = None) -> None:
        self.overrides = overrides or HardwareOverride()
        self.last_seen: dict[str, GpuSample] = {}

    def normalize(self, provider_samples: list[GpuSample]) -> list[GpuSample]:
        deduped: dict[str, GpuSample] = {}
        for sample in provider_samples:
            sid = sample.identity.stable_id
            if sid in self.overrides.ignored_stable_ids:
                sample.role = HardwareRole.IGNORED
            if sid in deduped:
                deduped[sid] = self._merge(deduped[sid], sample)
            else:
                deduped[sid] = sample
        samples = list(deduped.values())
        self._infer_roles(samples)
        for sample in samples:
            override = self.overrides.role_by_stable_id.get(sample.identity.stable_id)
            if override:
                sample.role = override
            self.last_seen[sample.identity.stable_id] = sample
        return samples

    def _merge(self, old: GpuSample, new: GpuSample) -> GpuSample:
        for attr in (
            "temperature_c",
            "hotspot_temperature_c",
            "utilization_percent",
            "vram_used_mib",
            "vram_total_mib",
            "board_power_w",
            "power_limit_w",
            "fan_percent",
            "sm_clock_mhz",
            "memory_clock_mhz",
            "graphics_clock_mhz",
            "pcie_link_gen",
            "pcie_link_width",
        ):
            if getattr(old, attr) is None and getattr(new, attr) is not None:
                setattr(old, attr, getattr(new, attr))
        old.throttle_reasons = sorted(set(old.throttle_reasons + new.throttle_reasons))
        old.performance_limits = sorted(set(old.performance_limits + new.performance_limits))
        old.driver_events.extend(new.driver_events)
        old.processes.extend(new.processes)
        old.capabilities.update(new.capabilities)
        old.raw.update(new.raw)
        return old

    def _infer_roles(self, samples: list[GpuSample]) -> None:
        amd = [s for s in samples if s.identity.vendor == Vendor.AMD]
        nvidia = [s for s in samples if s.identity.vendor == Vendor.NVIDIA]
        for sample in samples:
            if sample.role == HardwareRole.IGNORED:
                continue
            has_processes = bool(sample.processes)
            has_display_driver_events = bool(sample.driver_events)
            high_compute = (sample.utilization_percent or 0) > 15 or has_processes
            if amd and nvidia:
                if sample.identity.vendor == Vendor.AMD and has_display_driver_events:
                    sample.role = HardwareRole.DISPLAY
                elif sample.identity.vendor == Vendor.NVIDIA and high_compute:
                    sample.role = HardwareRole.COMPUTE
                else:
                    sample.role = HardwareRole.STANDBY
            elif high_compute and has_display_driver_events:
                sample.role = HardwareRole.MIXED
            elif has_display_driver_events:
                sample.role = HardwareRole.DISPLAY
            elif high_compute:
                sample.role = HardwareRole.COMPUTE
            else:
                sample.role = HardwareRole.STANDBY

