from __future__ import annotations

from datetime import datetime
from pathlib import Path

from warwick_watchdog import __version__

APP_PRODUCT_NAME = "Warwick Watchdog"
APP_VERSION = __version__
APP_DISPLAY_NAME = f"{APP_PRODUCT_NAME} v{APP_VERSION}"
APP_SLUG = f"Warwick-Watchdog-v{APP_VERSION}"


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def versioned_filename(label: str, extension: str, *, include_timestamp: bool = True) -> str:
    """Return a filename that always includes the current app version."""
    clean_label = (
        label.strip()
        .replace(" ", "-")
        .replace("_", "-")
        .replace("/", "-")
        .replace("\\", "-")
    )
    ext = extension if extension.startswith(".") else f".{extension}"
    suffix = f"-{timestamp()}" if include_timestamp else ""
    return f"{APP_SLUG}-{clean_label}{suffix}{ext}"


def versioned_path(folder: str | Path, label: str, extension: str, *, include_timestamp: bool = True) -> Path:
    return Path(folder) / versioned_filename(label, extension, include_timestamp=include_timestamp)

