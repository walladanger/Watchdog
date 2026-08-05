# Overhead benchmark

Command:

```powershell
python scripts\benchmark_overhead.py --samples 30
```

Result on the development workstation on 2026-08-05:

```json
{
  "samples": 30,
  "warmup_excluded": 5,
  "collection_ms_avg": 297.47,
  "collection_ms_p95": 1034.525,
  "steady_collection_ms_avg": 255.174,
  "steady_collection_ms_p95": 496.184,
  "estimated_cpu_overhead_percent_avg": 0.4248,
  "steady_estimated_cpu_overhead_percent_avg": 0.375,
  "target_cpu_overhead_percent": 0.5,
  "reserved_gpu_vram_mib": 0
}
```

Notes:

- Cold-start includes initial Windows CIM/Event Log and provider capability discovery.
- Steady-state excludes the first five warmup samples.
- Default balanced sampling is intentionally conservative. Forensic bursts still capture at 500 ms during active incidents.

