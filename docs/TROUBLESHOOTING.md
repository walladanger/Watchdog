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

