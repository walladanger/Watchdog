from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterable

from warwick_watchdog.naming import APP_DISPLAY_NAME, APP_VERSION, versioned_path


EXPORT_FORMATS = {"json", "txt", "csv", "pdf", "docx"}


def _safe_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


def _flatten_sample(sample: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    gpus = sample.get("gpus") or []
    if not gpus:
        rows.append(
            {
                "created_utc": sample.get("created_utc"),
                "profile": sample.get("profile"),
                "cpu_percent": sample.get("cpu_percent"),
                "memory_percent": sample.get("memory_percent"),
                "gpu_stable_id": "",
                "gpu_name": "",
                "gpu_vendor": "",
                "gpu_role": "",
                "gpu_utilization_percent": "",
                "gpu_temperature_c": "",
                "gpu_hotspot_temperature_c": "",
                "gpu_vram_used_mib": "",
                "gpu_vram_total_mib": "",
                "gpu_board_power_w": "",
                "active_incidents": len(sample.get("active_incidents") or []),
            }
        )
    for gpu in gpus:
        identity = gpu.get("identity") or {}
        rows.append(
            {
                "created_utc": sample.get("created_utc"),
                "profile": sample.get("profile"),
                "cpu_percent": sample.get("cpu_percent"),
                "memory_percent": sample.get("memory_percent"),
                "commit_percent": sample.get("commit_percent"),
                "pagefile_percent": sample.get("pagefile_percent"),
                "gpu_stable_id": identity.get("stable_id"),
                "gpu_name": identity.get("name"),
                "gpu_vendor": identity.get("vendor"),
                "gpu_role": gpu.get("role"),
                "gpu_utilization_percent": gpu.get("utilization_percent"),
                "gpu_temperature_c": gpu.get("temperature_c"),
                "gpu_hotspot_temperature_c": gpu.get("hotspot_temperature_c"),
                "gpu_vram_used_mib": gpu.get("vram_used_mib"),
                "gpu_vram_total_mib": gpu.get("vram_total_mib"),
                "gpu_board_power_w": gpu.get("board_power_w"),
                "gpu_power_limit_w": gpu.get("power_limit_w"),
                "gpu_fan_percent": gpu.get("fan_percent"),
                "gpu_sm_clock_mhz": gpu.get("sm_clock_mhz"),
                "gpu_memory_clock_mhz": gpu.get("memory_clock_mhz"),
                "gpu_pcie_link_gen": gpu.get("pcie_link_gen"),
                "gpu_pcie_link_width": gpu.get("pcie_link_width"),
                "throttle_reasons": "; ".join(gpu.get("throttle_reasons") or []),
                "performance_limits": "; ".join(gpu.get("performance_limits") or []),
                "gpu_process_count": len(gpu.get("processes") or []),
                "active_incidents": len(sample.get("active_incidents") or []),
            }
        )
    return rows


def _paragraph_lines(payload: Any) -> list[str]:
    if isinstance(payload, dict):
        lines = [f"{APP_DISPLAY_NAME}", f"App version: {APP_VERSION}", ""]
        if payload.get("plain_language_summary"):
            lines.extend(["Plain-language summary", str(payload["plain_language_summary"]), ""])
        for key, value in payload.items():
            if key == "plain_language_summary":
                continue
            if key == "samples" and isinstance(value, list):
                lines.append("Samples")
                lines.append(f"{len(value)} raw Watchdog sample(s) are included in JSON/CSV exports.")
                if value:
                    lines.append(f"First sample: {value[0].get('created_utc') if isinstance(value[0], dict) else ''}")
                    lines.append(f"Last sample: {value[-1].get('created_utc') if isinstance(value[-1], dict) else ''}")
                lines.append("")
                continue
            if key == "incidents" and isinstance(value, list):
                lines.append("Incidents")
                lines.append(f"{len(value)} incident row(s) in the export window. Showing up to first 25.")
                lines.append(json.dumps(value[:25], indent=2, ensure_ascii=False, default=str))
                lines.append("")
                continue
            if key == "windows_events" and isinstance(value, list):
                lines.append("Windows Events")
                lines.append(f"{len(value)} Windows System event row(s) in the export window. Showing up to first 50.")
                compact = [
                    {
                        "time_created_utc": item.get("time_created_utc"),
                        "event_id": item.get("event_id"),
                        "provider_name": item.get("provider_name"),
                        "level": item.get("level"),
                        "message": str(item.get("message") or "")[:600],
                    }
                    for item in value[:50]
                    if isinstance(item, dict)
                ]
                lines.append(json.dumps(compact, indent=2, ensure_ascii=False, default=str))
                lines.append("")
                continue
            lines.append(str(key).replace("_", " ").title())
            if isinstance(value, (dict, list)):
                lines.append(json.dumps(value, indent=2, ensure_ascii=False, default=str))
            else:
                lines.append(_safe_text(value))
            lines.append("")
        return lines
    return [json.dumps(payload, indent=2, ensure_ascii=False, default=str)]


def write_json(path: Path, payload: Any) -> Path:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return path


def write_txt(path: Path, payload: Any) -> Path:
    path.write_text("\n".join(_paragraph_lines(payload)), encoding="utf-8")
    return path


def write_csv(path: Path, payload: Any) -> Path:
    rows: list[dict[str, Any]] = []
    if isinstance(payload, dict) and "samples" in payload:
        for sample in payload.get("samples") or []:
            rows.extend(_flatten_sample(sample))
    elif isinstance(payload, dict) and "nearest_samples" in payload:
        for label, sample in (payload.get("nearest_samples") or {}).items():
            if sample:
                for row in _flatten_sample(sample):
                    row["snapshot_position"] = label
                    rows.append(row)
        for event in payload.get("windows_events") or []:
            rows.append(
                {
                    "snapshot_position": "windows_event",
                    "created_utc": event.get("time_created_utc"),
                    "profile": "",
                    "cpu_percent": "",
                    "memory_percent": "",
                    "gpu_stable_id": "",
                    "gpu_name": event.get("provider_name"),
                    "gpu_vendor": "",
                    "gpu_role": "",
                    "gpu_utilization_percent": "",
                    "gpu_temperature_c": "",
                    "gpu_hotspot_temperature_c": "",
                    "gpu_vram_used_mib": "",
                    "gpu_vram_total_mib": "",
                    "gpu_board_power_w": "",
                    "active_incidents": event.get("event_id"),
                    "event_level": event.get("level"),
                    "event_message": event.get("message"),
                }
            )
    elif isinstance(payload, list):
        rows = [r if isinstance(r, dict) else {"value": r} for r in payload]
    elif isinstance(payload, dict):
        rows = [{"key": k, "value": _safe_text(v)} for k, v in payload.items()]
    if not rows:
        rows = [{"message": "No exportable rows"}]
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _safe_text(row.get(key)) for key in fieldnames})
    return path


def write_pdf(path: Path, payload: Any) -> Path:
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except Exception as exc:  # pragma: no cover - exercised when optional dep is absent
        raise RuntimeError("PDF export requires the reportlab package.") from exc

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=letter, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    story: list[Any] = []
    story.append(Paragraph(APP_DISPLAY_NAME, styles["Title"]))
    story.append(Paragraph(f"Version {APP_VERSION}", styles["Normal"]))
    story.append(Spacer(1, 12))
    for line in _paragraph_lines(payload):
        if not line:
            story.append(Spacer(1, 8))
            continue
        clean = (
            line.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br/>")
        )
        style = styles["Heading2"] if len(line) < 64 and not line.startswith("{") and not line.startswith("[") else styles["Code"]
        story.append(Paragraph(clean, style))
    doc.build(story)
    return path


def write_docx(path: Path, payload: Any) -> Path:
    try:
        from docx import Document
    except Exception as exc:  # pragma: no cover - exercised when optional dep is absent
        raise RuntimeError("Word export requires the python-docx package.") from exc

    doc = Document()
    doc.add_heading(APP_DISPLAY_NAME, 0)
    doc.add_paragraph(f"Version {APP_VERSION}")
    for line in _paragraph_lines(payload):
        if not line:
            continue
        if len(line) < 64 and not line.startswith("{") and not line.startswith("["):
            doc.add_heading(line, level=2)
        else:
            doc.add_paragraph(line)
    doc.save(path)
    return path


def write_export(path: Path, payload: Any, fmt: str) -> Path:
    fmt = fmt.lower().lstrip(".")
    if fmt == "json":
        return write_json(path, payload)
    if fmt == "txt":
        return write_txt(path, payload)
    if fmt == "csv":
        return write_csv(path, payload)
    if fmt == "pdf":
        return write_pdf(path, payload)
    if fmt in {"docx", "word"}:
        return write_docx(path, payload)
    raise ValueError(f"Unsupported export format: {fmt}")


def export_raw_dataset(exports_dir: Path, payload: dict[str, Any], fmt: str) -> Path:
    fmt = fmt.lower().replace("word", "docx").lstrip(".")
    if fmt not in EXPORT_FORMATS:
        raise ValueError(f"Unsupported export format: {fmt}")
    exports_dir.mkdir(parents=True, exist_ok=True)
    path = versioned_path(exports_dir, "raw-forensics", fmt)
    return write_export(path, payload, fmt)


def export_freeze_frame_bundle(exports_dir: Path, frame: dict[str, Any], formats: Iterable[str] = ("json", "txt", "csv", "pdf", "docx")) -> dict[str, str]:
    event_key = str(frame.get("event_key") or "crash-freeze-frame").replace(":", "-").replace("\\", "-").replace("/", "-")
    bundle_dir = exports_dir / f"{APP_DISPLAY_NAME.replace(' ', '-')}-{event_key}"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}
    for fmt in formats:
        normalized = fmt.lower().replace("word", "docx").lstrip(".")
        suffix = "docx" if normalized == "docx" else normalized
        path = bundle_dir / f"{event_key}.{suffix}"
        try:
            write_export(path, frame, normalized)
            written[normalized] = str(path)
        except RuntimeError as exc:
            written[f"{normalized}_error"] = str(exc)
    return written
