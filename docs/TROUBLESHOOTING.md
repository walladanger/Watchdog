# Troubleshooting

## Dashboard says disconnected

Start the API service:

```powershell
python -m warwick_watchdog.api
```

Then open <http://127.0.0.1:8765/api/health>.

## NVIDIA data is incomplete

Install a current NVIDIA display driver and verify:

```powershell
nvidia-smi
python -c "import pynvml; pynvml.nvmlInit(); print(pynvml.nvmlSystemGetDriverVersion())"
```

If NVML fails, Warwick Watchdog falls back to `nvidia-smi` and reports provider health as degraded.

## AMD sensors are identity-only

Windows exposes AMD identity and driver events by default, but temperature, fan, clocks, and board power usually require LibreHardwareMonitor or OpenHardwareMonitor WMI exposure. Run one of those tools as Administrator with WMI enabled, then restart the collector.

## Alerts during normal LLM runs

High GPU utilization and loaded VRAM are intentionally not incidents. The watchdog alerts on abnormal collapse, thermal/performance throttling, driver resets, missing hardware, allocation/memory pressure, provider API failure, and process hangs.

## Database grows too large

Adjust:

```json
{
  "telemetry": {
    "retention_days": 14,
    "retention_max_mb": 256
  }
}
```

Warwick Watchdog v1.2.2 also throttles repeated forensic-buffer writes. If an older database already grew too large, first create a crash evidence bundle, then prune or archive the database deliberately rather than deleting it blindly.

## Create a crash evidence bundle

From the project folder:

```powershell
python scripts\export_crash_evidence.py
```

The bundle is saved under the configured `exports_dir` with `Warwick Watchdog vX.Y.Z` in the folder and filenames. It includes Windows crash markers, Watchdog samples around the window, nearest before/after samples, incidents, provider health, and TXT/CSV/JSON/PDF/Word outputs when the export dependencies are installed.

## Raw export buttons fail for PDF or Word

Install or repair the export dependencies:

```powershell
python -m pip install -r requirements.txt
```

PDF export uses `reportlab`; Word export uses `python-docx`. TXT, CSV, and JSON exports do not require those optional rendering libraries.

