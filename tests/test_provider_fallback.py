from __future__ import annotations

from warwick_watchdog.providers.nvidia import NvidiaProvider
from warwick_watchdog.providers.amd import AmdProvider


def test_nvidia_provider_degrades_without_nvml_or_smi(monkeypatch) -> None:
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "pynvml":
            raise ImportError("no pynvml")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.setattr("shutil.which", lambda name: None)
    provider = NvidiaProvider()
    assert provider.health.available is False
    assert provider.sample() == []


def test_amd_driver_event_filter_ignores_app_repository_noise(monkeypatch) -> None:
    monkeypatch.setattr(AmdProvider, "discover_backends", lambda self: ["cim"])
    provider = AmdProvider()
    assert not provider._is_amd_driver_event(
        {
            "ProviderName": "Microsoft-Windows-Kernel-General",
            "Id": 16,
            "Message": "The access history in hive C:\\ProgramData\\Microsoft\\Windows\\AppRepository\\Packages\\Example\\ActivationStore.dat was cleared updating 0 keys.",
        }
    )
    assert provider._is_amd_driver_event(
        {
            "ProviderName": "Display",
            "Id": 4101,
            "Message": "Display driver amdwddmg stopped responding and has recovered.",
        }
    )
