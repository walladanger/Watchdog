from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from warwick_watchdog.models import GpuSample


@dataclass(slots=True)
class ProviderHealth:
    name: str
    available: bool = False
    degraded: bool = False
    last_error: str | None = None
    samples_collected: int = 0
    missed_samples: int = 0
    last_latency_ms: float | None = None
    capabilities: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "available": self.available,
            "degraded": self.degraded,
            "last_error": self.last_error,
            "samples_collected": self.samples_collected,
            "missed_samples": self.missed_samples,
            "last_latency_ms": self.last_latency_ms,
            "capabilities": self.capabilities,
        }


class GpuProvider(ABC):
    name: str

    def __init__(self) -> None:
        self.health = ProviderHealth(name=self.name)

    @abstractmethod
    def discover(self) -> list[GpuSample]:
        """Return discovered GPUs with capability status."""

    @abstractmethod
    def sample(self) -> list[GpuSample]:
        """Return current GPU samples."""

