from __future__ import annotations

from warwick_watchdog.thresholds import AdaptiveThresholds


def test_high_llm_gpu_usage_is_not_an_incident() -> None:
    t = AdaptiveThresholds({})
    sample = {"gpus": [{"identity": {"stable_id": "nvidia:1", "name": "RTX"}, "utilization_percent": 98, "vram_used_mib": 22000, "vram_total_mib": 24576}], "memory_percent": 50}
    assert t.observe(sample) == []


def test_thermal_and_workload_collapse_alerts() -> None:
    t = AdaptiveThresholds({"thermal_core_c": 80})
    for _ in range(8):
        t.observe({"gpus": [{"identity": {"stable_id": "nvidia:1", "name": "RTX"}, "utilization_percent": 95}], "memory_percent": 50})
    incidents = t.observe({"gpus": [{"identity": {"stable_id": "nvidia:1", "name": "RTX"}, "utilization_percent": 2, "temperature_c": 84}], "memory_percent": 50})
    keys = {i["key"].split(":")[0] for i in incidents}
    assert "thermal_core" in keys
    assert "workload_collapse" in keys


def test_idle_throttle_and_duplicate_driver_events_are_quieted() -> None:
    t = AdaptiveThresholds({})
    sample = {
        "gpus": [
            {
                "identity": {"stable_id": "nvidia:1", "name": "RTX"},
                "throttle_reasons": ["gpu_idle"],
                "driver_events": [
                    {"Id": 4101, "Message": "Display driver stopped responding and recovered."},
                    {"Id": 4101, "Message": "Display driver stopped responding and recovered."},
                ],
            }
        ],
        "memory_percent": 50,
    }
    incidents = t.observe(sample)
    assert all("throttling" not in i["key"] for i in incidents)
    assert [i["key"] for i in incidents].count("driver_event:nvidia:1:4101") == 1

