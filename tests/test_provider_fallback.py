from __future__ import annotations

from warwick_watchdog.providers.nvidia import NvidiaProvider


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
