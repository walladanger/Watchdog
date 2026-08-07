from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from warwick_watchdog import __version__


def main() -> None:
    root = Path.cwd()
    out_dir = root / "dist"
    out_dir.mkdir(exist_ok=True)
    package = out_dir / f"Warwick_Watchdog_v{__version__}_Hardware_Forensics.zip"
    staging = out_dir / f"Warwick_Watchdog_v{__version__}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir()
    for name in ("warwick_watchdog", "dashboard", "docs", "scripts", "tests"):
        shutil.copytree(root / name, staging / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"))
    for name in ("README.md", "CHANGELOG.md", "pyproject.toml", "requirements.txt", "config.example.json", "Deploy-Watchdog.bat", "Monitor-SystemCrash.ps1", "Send-MorningBrief.ps1", "SimpleAlert.ps1"):
        src = root / name
        if src.exists():
            shutil.copy2(src, staging / name)
    for src in root.glob("Start-Warwick-Watchdog-v*.ps1"):
        shutil.copy2(src, staging / src.name)
    for src in root.glob("Start-Warwick-Watchdog-v*.cmd"):
        shutil.copy2(src, staging / src.name)
    if package.exists():
        package.unlink()
    shutil.make_archive(str(package.with_suffix("")), "zip", staging)
    print(package)


if __name__ == "__main__":
    main()
