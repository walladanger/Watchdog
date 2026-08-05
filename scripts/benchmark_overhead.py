from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from warwick_watchdog.config import DEFAULT_CONFIG
from warwick_watchdog.database import WatchdogStore
from warwick_watchdog.telemetry import TelemetryCollector


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=30)
    parser.add_argument("--warmup", type=int, default=5)
    parser.add_argument("--db", default="data/benchmark.db")
    args = parser.parse_args()

    cfg = DEFAULT_CONFIG.copy()
    cfg["database_path"] = args.db
    store = WatchdogStore(Path(args.db))
    collector = TelemetryCollector(store, cfg)
    timings = []
    overhead = []
    for _ in range(args.samples):
        sample = collector.sample_once()
        timings.append(sample["collector"]["collection_ms"])
        overhead.append(sample["collector"]["overhead_cpu_percent_estimate"])
        time.sleep(0.05)
    collector.flush_shutdown()
    store.close()
    steady_timings = timings[min(args.warmup, len(timings) - 1):]
    steady_overhead = overhead[min(args.warmup, len(overhead) - 1):]
    result = {
        "samples": args.samples,
        "warmup_excluded": min(args.warmup, len(timings) - 1),
        "collection_ms_avg": round(statistics.mean(timings), 3),
        "collection_ms_p95": round(statistics.quantiles(timings, n=20)[-1], 3) if len(timings) > 1 else timings[0],
        "steady_collection_ms_avg": round(statistics.mean(steady_timings), 3),
        "steady_collection_ms_p95": round(statistics.quantiles(steady_timings, n=20)[-1], 3) if len(steady_timings) > 1 else steady_timings[0],
        "estimated_cpu_overhead_percent_avg": round(statistics.mean(overhead), 4),
        "steady_estimated_cpu_overhead_percent_avg": round(statistics.mean(steady_overhead), 4),
        "target_cpu_overhead_percent": 0.5,
        "reserved_gpu_vram_mib": 0
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
