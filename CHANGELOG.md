# Changelog

## 1.2.2 - 2026-08-07

- Added Raw dashboard export buttons for TXT, PDF, CSV, and Word.
- Added versioned `/api/export/raw` downloads.
- Added crash freeze-frame generation that correlates Windows crash markers, nearby system events, Watchdog telemetry, active incidents, provider health, and nearest before/after samples.
- Added persistent `crash_freeze_frames` database migration for existing v1.1/v1.2 databases.
- Added `scripts/export_crash_evidence.py` for creating a versioned local crash evidence bundle.
- Throttled repeated forensic-buffer writes to prevent duplicated critical incidents from exploding database size.
- Added tests for freeze-frame storage, export formats, crash-frame construction, and API export/freeze-frame endpoints.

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

