# Changelog

## 1.2.1 - 2026-08-06

- Added project-wide versioned app naming policy.
- Centralized app display name/version helpers.
- Added versioned log and export filenames.
- Added `/api/export/latest` with a versioned download filename.
- Added versioned Watchdog launch scripts for Desktop shortcut use.

## 1.2.0 - 2026-08-05

- Added persistent NVML NVIDIA provider with automatic `nvidia-smi` fallback.
- Added Windows AMD discovery, optional hardware-sensor ingestion, and AMD display-driver/WHEA/reset correlation.
- Added vendor-neutral GPU schema, stable identities, automatic role inference, and manual overrides.
- Added adaptive low-overhead, balanced, and forensic sampling profiles with burst capture.
- Added collector self-profiling, provider-health reporting, backpressure, missed-sample and dropped-write tracking.
- Added SQLite WAL mode, migrations, batched writes, critical flushes, rolling pre-crash buffers, and retention controls.
- Added Automatic Mode thresholds tuned for LLM workloads.
- Added PySide6 tray client.
- Added responsive dark dashboard plus three static concept directions.
- Added unit, API, migration, provider-fallback, and fixture-backed tests.
- Removed hardcoded notification secret defaults from legacy GUI source.

