from __future__ import annotations

from collections import deque
from statistics import mean
from typing import Any


class AdaptiveThresholds:
    """Automatic thresholds tuned to avoid noisy LLM workload alerts."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config
        self.history: deque[dict[str, Any]] = deque(maxlen=900)
        self.baseline_ready = False

    def observe(self, sample: dict[str, Any]) -> list[dict[str, Any]]:
        self.history.append(sample)
        if len(self.history) >= 30:
            self.baseline_ready = True
        return self.evaluate(sample)

    def baseline(self) -> dict[str, Any]:
        if not self.history:
            return {"ready": False}
        cpu = [s.get("cpu_percent") or 0 for s in self.history]
        mem = [s.get("memory_percent") or 0 for s in self.history]
        gpu_utils = [
            gpu.get("utilization_percent") or 0
            for s in self.history
            for gpu in s.get("gpus", [])
            if gpu.get("utilization_percent") is not None
        ]
        return {
            "ready": self.baseline_ready,
            "samples": len(self.history),
            "cpu_avg": round(mean(cpu), 2),
            "memory_avg": round(mean(mem), 2),
            "gpu_util_avg": round(mean(gpu_utils), 2) if gpu_utils else None,
        }

    def evaluate(self, sample: dict[str, Any]) -> list[dict[str, Any]]:
        incidents: list[dict[str, Any]] = []
        cfg = self.config
        if (sample.get("commit_percent") or 0) >= cfg.get("commit_percent", 90):
            incidents.append(self._incident("memory_commit_pressure", "warning", "Memory commit pressure is high", "Commit charge is near the configured limit."))
        if (sample.get("pagefile_percent") or 0) >= cfg.get("pagefile_percent", 85):
            incidents.append(self._incident("pagefile_pressure", "warning", "Pagefile pressure is high", "Windows is leaning hard on pagefile-backed memory."))
        for gpu in sample.get("gpus", []):
            ident = gpu.get("identity", {})
            label = ident.get("name", "GPU")
            if (gpu.get("temperature_c") or 0) >= cfg.get("thermal_core_c", 88):
                incidents.append(self._incident(f"thermal_core:{ident.get('stable_id')}", "critical", f"{label} core temperature is abnormal", "Core temperature exceeded the automatic thermal threshold."))
            if (gpu.get("hotspot_temperature_c") or 0) >= cfg.get("thermal_hotspot_c", 102):
                incidents.append(self._incident(f"thermal_hotspot:{ident.get('stable_id')}", "critical", f"{label} hotspot is abnormal", "Hotspot temperature exceeded the automatic thermal threshold."))
            throttle_reasons = [str(r) for r in (gpu.get("throttle_reasons") or [])]
            performance_limits = [str(r) for r in (gpu.get("performance_limits") or [])]
            noisy_idle_only = set(throttle_reasons + performance_limits).issubset({"gpu_idle", "idle", "not_active"})
            if (throttle_reasons or performance_limits) and not noisy_idle_only:
                incidents.append(self._incident(f"throttling:{ident.get('stable_id')}", "warning", f"{label} is throttling", "The provider reported active throttle or performance-limit reasons."))
            for event in gpu.get("driver_events", []):
                incidents.append(self._incident(f"driver_event:{ident.get('stable_id')}:{event.get('Id')}", "critical", f"{label} driver event detected", str(event.get("Message", ""))[:500]))
        incidents.extend(self._detect_workload_collapse(sample))
        deduped: list[dict[str, Any]] = []
        seen: set[str] = set()
        for incident in incidents:
            key = incident.get("key", "")
            if key in seen:
                continue
            seen.add(key)
            deduped.append(incident)
        return deduped

    def _detect_workload_collapse(self, sample: dict[str, Any]) -> list[dict[str, Any]]:
        if len(self.history) < 8:
            return []
        incidents: list[dict[str, Any]] = []
        for gpu_index, gpu in enumerate(sample.get("gpus", [])):
            sid = gpu.get("identity", {}).get("stable_id", str(gpu_index))
            current = gpu.get("utilization_percent")
            if current is None:
                continue
            prior = []
            for old in list(self.history)[-8:-1]:
                if gpu_index < len(old.get("gpus", [])):
                    val = old["gpus"][gpu_index].get("utilization_percent")
                    if val is not None:
                        prior.append(val)
            if prior and mean(prior) >= 60 and current <= 10:
                incidents.append(self._incident(f"workload_collapse:{sid}", "warning", "GPU workload appears to have collapsed", "Utilization dropped sharply after sustained work; this is more meaningful than high utilization during normal LLM runs."))
        return incidents

    def _incident(self, key: str, severity: str, title: str, details: str) -> dict[str, Any]:
        from warwick_watchdog.models import utcnow_iso

        return {
            "created_utc": utcnow_iso(),
            "key": key,
            "severity": severity,
            "status": "open",
            "title": title,
            "details": details,
        }

