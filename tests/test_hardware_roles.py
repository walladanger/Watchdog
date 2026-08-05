from __future__ import annotations

from warwick_watchdog.hardware import HardwareRegistry
from warwick_watchdog.models import GpuProcess, GpuSample, HardwareIdentity, Vendor


def gpu(stable_id: str, vendor: Vendor, events=False, util=0, processes=False) -> GpuSample:
    sample = GpuSample(HardwareIdentity(stable_id=stable_id, vendor=vendor, name=stable_id))
    sample.utilization_percent = util
    if events:
        sample.driver_events = [{"Id": 4101, "Message": "Display driver timeout"}]
    if processes:
        sample.processes = [GpuProcess(pid=1, used_vram_mib=100)]
    return sample


def test_mixed_amd_display_nvidia_compute_roles() -> None:
    samples = HardwareRegistry().normalize([
        gpu("amd:display", Vendor.AMD, events=True),
        gpu("nvidia:compute", Vendor.NVIDIA, util=92, processes=True),
    ])
    roles = {s.identity.stable_id: s.role.value for s in samples}
    assert roles["amd:display"] == "display"
    assert roles["nvidia:compute"] == "compute"


def test_manual_override_can_ignore_gpu() -> None:
    from warwick_watchdog.hardware import HardwareOverride
    from warwick_watchdog.models import HardwareRole

    reg = HardwareRegistry(HardwareOverride(ignored_stable_ids={"nvidia:old"}))
    assert reg.normalize([gpu("nvidia:old", Vendor.NVIDIA, util=99)])[0].role == HardwareRole.IGNORED

