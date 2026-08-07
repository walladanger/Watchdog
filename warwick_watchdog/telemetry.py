from __future__ import annotations

import atexit
import threading
import time
from collections import deque
from typing import Any, Callable

import psutil

from warwick_watchdog.database import TelemetryWriteQueue, WatchdogStore
from warwick_watchdog.events import is_critical_event, recent_windows_gpu_events
from warwick_watchdog.hardware import HardwareOverride, HardwareRegistry
from warwick_watchdog.models import SystemSample
from warwick_watchdog.providers.amd import AmdProvider
from warwick_watchdog.providers.base import GpuProvider
from warwick_watchdog.providers.generic import GenericGpuProvider
from warwick_watchdog.providers.nvidia import NvidiaProvider
from warwick_watchdog.thresholds import AdaptiveThresholds


class TelemetryCollector:
    """Adaptive, low-overhead collector with event-triggered forensic bursts."""

    def __init__(self, store: WatchdogStore, config: dict[str, Any], providers: list[GpuProvider] | None = None) -> None:
        self.store = store
        self.config = config
        tel = config.get("telemetry", {})
        self.profile = tel.get("profile", "balanced")
        self.automatic_mode = bool(tel.get("automatic_mode", True))
        self.write_queue = TelemetryWriteQueue(
            store,
            batch_size=int(tel.get("normal_batch_size", 64)),
            flush_seconds=float(tel.get("normal_flush_seconds", 10)),
            max_samples=int(tel.get("queue_max_samples", 2000)),
        )
        self.providers = providers or [NvidiaProvider(), AmdProvider(), GenericGpuProvider()]
        self.registry = HardwareRegistry(HardwareOverride.from_config(config.get("hardware_overrides")))
        self.thresholds = AdaptiveThresholds(config.get("thresholds", {}))
        self.buffer: deque[dict[str, Any]] = deque(maxlen=int(tel.get("rolling_buffer_samples", 3600)))
        self.subscribers: set[Callable[[dict[str, Any]], None]] = set()
        self.latest: dict[str, Any] | None = None
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.paused_until = 0.0
        self.maintenance = False
        self.forensic_until = 0.0
        self._event_cache: list[dict[str, Any]] = []
        self._event_cache_time = 0.0
        self._last_forensic_buffer_by_reason: dict[str, float] = {}
        self.self_profile: dict[str, Any] = {"missed_samples": 0, "dropped_writes": 0, "collection_ms": 0, "overhead_cpu_percent_estimate": 0}
        atexit.register(self.flush_shutdown)

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.thread = threading.Thread(target=self._run, name="WarwickWatchdogTelemetry", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)
        self.flush_shutdown()

    def pause(self, seconds: int) -> None:
        self.paused_until = time.time() + seconds

    def set_maintenance(self, enabled: bool) -> None:
        self.maintenance = enabled

    def trigger_forensic_burst(self, reason: str = "manual") -> None:
        seconds = float(self.config.get("telemetry", {}).get("forensic_burst_seconds", 45))
        self.forensic_until = max(self.forensic_until, time.time() + seconds)
        self._insert_forensic_buffer(reason, min_interval_seconds=seconds)

    def _insert_forensic_buffer(self, reason: str, min_interval_seconds: float = 30.0) -> bool:
        now = time.time()
        last = self._last_forensic_buffer_by_reason.get(reason, 0)
        if now - last < min_interval_seconds:
            return False
        self._last_forensic_buffer_by_reason[reason] = now
        self.store.insert_forensic_buffer(reason, self.buffer)
        return True

    def subscribe(self, callback: Callable[[dict[str, Any]], None]) -> None:
        self.subscribers.add(callback)

    def unsubscribe(self, callback: Callable[[dict[str, Any]], None]) -> None:
        self.subscribers.discard(callback)

    def sample_once(self) -> dict[str, Any]:
        started = time.perf_counter()
        proc_started = time.process_time()
        vm = psutil.virtual_memory()
        swap = psutil.swap_memory()
        sample = SystemSample(profile=self.current_profile())
        sample.cpu_percent = psutil.cpu_percent(interval=None)
        sample.memory_percent = vm.percent
        sample.memory_used_bytes = int(vm.used)
        sample.memory_available_bytes = int(vm.available)
        sample.commit_percent = vm.percent
        sample.pagefile_percent = swap.percent
        gpu_samples = []
        generic_provider = None
        for provider in self.providers:
            if provider.name == "generic":
                generic_provider = provider
                continue
            provider_samples = provider.sample()
            gpu_samples.extend(provider_samples)
            self.store.update_provider_health(provider.name, provider.health.to_dict())
        if not gpu_samples and generic_provider:
            gpu_samples.extend(generic_provider.sample())
            self.store.update_provider_health(generic_provider.name, generic_provider.health.to_dict())
        sample.gpus = self.registry.normalize(gpu_samples)
        events = self._recent_critical_events()
        if any(is_critical_event(e) for e in events):
            self.trigger_forensic_burst("windows-critical-gpu-event")
        data = sample.to_dict()
        incidents = self.thresholds.observe(data)
        data["active_incidents"] = incidents
        critical = any(i["severity"] == "critical" for i in incidents)
        if critical:
            self._insert_forensic_buffer("critical-incident", min_interval_seconds=60.0)
        collection_ms = round((time.perf_counter() - started) * 1000, 3)
        cpu_ms = (time.process_time() - proc_started) * 1000
        interval_ms = max(self.interval_seconds() * 1000, 1)
        self.self_profile = {
            "collection_ms": collection_ms,
            "collector_cpu_ms": round(cpu_ms, 3),
            "overhead_cpu_percent_estimate": round((cpu_ms / interval_ms) * 100, 4),
            "missed_samples": self.self_profile.get("missed_samples", 0),
            "dropped_writes": self.write_queue.dropped,
            "queue_depth": len(self.write_queue.queue),
            "buffer_samples": len(self.buffer),
            "provider_health": self.store.provider_health(),
        }
        data["collector"] = self.self_profile
        data["providers"] = self.store.provider_health()
        self.latest = data
        self.buffer.append(data)
        self.write_queue.enqueue(data, critical=critical)
        for incident in incidents:
            if incident["severity"] == "critical":
                self.store.insert_incident(incident)
        for cb in list(self.subscribers):
            try:
                cb(data)
            except Exception:
                self.subscribers.discard(cb)
        return data

    def _recent_critical_events(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        ttl = 5.0 if time.time() < self.forensic_until else 30.0
        if now - self._event_cache_time < ttl:
            return self._event_cache
        self._event_cache = recent_windows_gpu_events(minutes=5)
        self._event_cache_time = now
        return self._event_cache

    def current_profile(self) -> str:
        if self.maintenance:
            return "maintenance"
        if time.time() < self.forensic_until:
            return "forensic"
        if not self.automatic_mode:
            return self.profile
        cpu = psutil.cpu_percent(interval=None)
        if cpu > 85 and not self.latest:
            return "low_overhead"
        if self.latest and self.latest.get("active_incidents"):
            return "forensic"
        return self.profile

    def interval_seconds(self) -> float:
        tel = self.config.get("telemetry", {})
        profile = self.current_profile()
        if profile == "forensic":
            return float(tel.get("forensic_interval_seconds", 0.5))
        if profile == "low_overhead":
            return float(tel.get("low_overhead_interval_seconds", 5.0))
        if profile == "maintenance":
            return float(tel.get("low_overhead_interval_seconds", 5.0))
        return float(tel.get("balanced_interval_seconds", 2.0))

    def _run(self) -> None:
        while not self.stop_event.is_set():
            start = time.perf_counter()
            if time.time() < self.paused_until:
                self.stop_event.wait(1.0)
                continue
            try:
                self.sample_once()
            except Exception:
                self.self_profile["missed_samples"] = self.self_profile.get("missed_samples", 0) + 1
            elapsed = time.perf_counter() - start
            wait = self.interval_seconds() - elapsed
            if wait < 0:
                self.self_profile["missed_samples"] = self.self_profile.get("missed_samples", 0) + 1
                wait = 0.05
            self.stop_event.wait(wait)

    def flush_shutdown(self) -> None:
        try:
            self.write_queue.flush()
            self._insert_forensic_buffer("shutdown", min_interval_seconds=1.0)
        except Exception:
            pass
