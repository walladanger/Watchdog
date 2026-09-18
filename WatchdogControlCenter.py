#!/usr/bin/env python
"""Watchdog Control Center GUI.

A dependency-light Windows GUI wrapper for the existing C:\\Tools\\Watchdog
PowerShell watchdog scripts.  It can run the monitors, inspect generated
incidents, view logs, install scheduled tasks via the existing deployer, and
perform a non-invasive self-test for packaged EXE verification.
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

APP_NAME = "Watchdog Control Center"
DEFAULT_WATCHDOG_DIR = Path(r"C:\Tools\Watchdog")
SCRIPT_NAMES = {
    "monitor": "Monitor-SystemCrash.ps1",
    "brief": "Send-MorningBrief.ps1",
    "alert": "SimpleAlert.ps1",
    "deploy": "Deploy-Watchdog.bat",
}
TASK_NAMES = [
    "Watchdog - System Crashes",
    "Watchdog - VSS AutoHeal Controller",
    "Watchdog - Daily Morning Brief",
]
CRASH_EVENT_IDS = [41, 1001, 6008]
BACKUP_EVENT_IDS = [8193, 517, 521]


@dataclass
class CommandResult:
    args: list[str]
    returncode: int
    stdout: str
    stderr: str


def app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def watchdog_dir() -> Path:
    env_dir = os.environ.get("WATCHDOG_DIR")
    if env_dir:
        return Path(env_dir)
    # Prefer the folder containing the executable/script when the scripts are there.
    base = app_base_dir()
    if (base / SCRIPT_NAMES["monitor"]).exists():
        return base
    return DEFAULT_WATCHDOG_DIR


def powershell_exe() -> str:
    # Windows PowerShell is always present on Windows 10.  Prefer it over pwsh for
    # consistent scheduled-task cmdlets and legacy .NET SMTP support.
    return "powershell.exe"


def run_command(args: list[str], timeout: int = 120, cwd: Path | None = None) -> CommandResult:
    proc = subprocess.run(
        args,
        cwd=str(cwd) if cwd else None,
        text=True,
        capture_output=True,
        timeout=timeout,
        shell=False,
        encoding="utf-8",
        errors="replace",
    )
    return CommandResult(args=args, returncode=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)


def run_ps(command: str, timeout: int = 120) -> CommandResult:
    return run_command(
        [powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        timeout=timeout,
        cwd=watchdog_dir(),
    )


def read_recent_log_lines(limit: int = 250) -> str:
    log = watchdog_dir() / "watchdog-history.log"
    if not log.exists():
        return "No watchdog-history.log file exists yet. Run a sweep or morning brief to create it."
    data = log.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(data[-limit:])


def list_incident_files(limit: int = 80) -> list[Path]:
    folder = watchdog_dir()
    files = list(folder.glob("*Incident-*.json"))
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files[:limit]


def safe_json_summary(path: Path) -> str:
    try:
        raw = path.read_text(encoding="utf-8-sig", errors="replace")
        obj = json.loads(raw)
        bits: list[str] = [path.name]
        for key in ("Time", "EventID", "HealingState", "Message"):
            if key in obj:
                val = str(obj[key]).replace("\r", " ").replace("\n", " ")
                if len(val) > 180:
                    val = val[:177] + "..."
                bits.append(f"{key}: {val}")
        return " | ".join(bits)
    except Exception as exc:
        return f"{path.name} | Unable to parse JSON: {exc}"


def get_script_path(kind: str) -> Path:
    return watchdog_dir() / SCRIPT_NAMES[kind]


def validate_installation() -> tuple[bool, list[str]]:
    folder = watchdog_dir()
    messages = [f"Watchdog directory: {folder}"]
    ok = True
    if not folder.exists():
        ok = False
        messages.append("ERROR: Watchdog directory does not exist.")
        return ok, messages
    for label, name in SCRIPT_NAMES.items():
        path = folder / name
        if path.exists():
            messages.append(f"OK: {name}")
        else:
            ok = False
            messages.append(f"ERROR: Missing {name}")
    try:
        ps = run_ps("$PSVersionTable.PSVersion.ToString()", timeout=20)
        if ps.returncode == 0:
            messages.append(f"OK: PowerShell {ps.stdout.strip()}")
        else:
            ok = False
            messages.append(f"ERROR: PowerShell check failed: {ps.stderr.strip() or ps.stdout.strip()}")
    except Exception as exc:
        ok = False
        messages.append(f"ERROR: PowerShell launch failed: {exc}")
    return ok, messages


def self_test(log_path: str | None = None) -> int:
    ok, messages = validate_installation()
    lines = [f"{APP_NAME} self-test"]
    lines.extend(messages)
    # Verify Tkinter can initialize without entering the main loop.  In headless
    # sessions this can fail; that is an environment issue, not a packaging issue.
    try:
        root = tk.Tk()
        root.withdraw()
        root.destroy()
        lines.append("OK: Tkinter GUI subsystem initialized")
    except Exception as exc:
        ok = False
        lines.append(f"ERROR: Tkinter GUI subsystem failed: {exc}")
    incidents = list_incident_files(limit=5)
    lines.append(f"OK: Incident files visible: {len(incidents)}")
    log = watchdog_dir() / "watchdog-history.log"
    lines.append(f"OK: Log file {'present' if log.exists() else 'not present yet'}")
    report = "\n".join(lines)
    print(report)
    if log_path:
        Path(log_path).write_text(report + "\n", encoding="utf-8")
    return 0 if ok else 1


class WatchdogApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1120x760")
        self.minsize(940, 640)
        self.configure(bg="#f3f6fb")
        self.work_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self.current_processes: list[subprocess.Popen[str]] = []
        self._setup_style()
        self._build_ui()
        self.after(250, self._drain_queue)
        self.after(500, self.refresh_all)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            style.theme_use("clam")
        style.configure("TFrame", background="#f3f6fb")
        style.configure("Card.TFrame", background="#ffffff", relief="flat")
        style.configure("TLabel", background="#f3f6fb", foreground="#162033", font=("Segoe UI", 10))
        style.configure("Card.TLabel", background="#ffffff", foreground="#162033", font=("Segoe UI", 10))
        style.configure("Title.TLabel", background="#f3f6fb", foreground="#162033", font=("Segoe UI Semibold", 22))
        style.configure("Subtitle.TLabel", background="#f3f6fb", foreground="#5b677a", font=("Segoe UI", 10))
        style.configure("Accent.TButton", font=("Segoe UI Semibold", 10), padding=(12, 7))
        style.configure("TButton", font=("Segoe UI", 10), padding=(10, 6))
        style.configure("StatusGood.TLabel", background="#ffffff", foreground="#167c3a", font=("Segoe UI Semibold", 10))
        style.configure("StatusWarn.TLabel", background="#ffffff", foreground="#b15a00", font=("Segoe UI Semibold", 10))
        style.configure("StatusBad.TLabel", background="#ffffff", foreground="#b42318", font=("Segoe UI Semibold", 10))

    def _build_ui(self) -> None:
        outer = ttk.Frame(self, padding=18)
        outer.pack(fill="both", expand=True)

        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 12))
        ttk.Label(header, text=APP_NAME, style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="Run crash/backup sweeps, send daily briefs, inspect incidents, and manage scheduled watchdog tasks.",
            style="Subtitle.TLabel",
        ).pack(anchor="w")

        body = ttk.PanedWindow(outer, orient="horizontal")
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body, width=350)
        right = ttk.Frame(body)
        body.add(left, weight=0)
        body.add(right, weight=1)

        self._build_status_card(left)
        self._build_actions_card(left)
        self._build_scripts_card(left)
        self._build_tabs(right)

    def _card(self, parent: tk.Widget, title: str) -> ttk.Frame:
        card = ttk.Frame(parent, style="Card.TFrame", padding=14)
        card.pack(fill="x", pady=(0, 12))
        ttk.Label(card, text=title, style="Card.TLabel", font=("Segoe UI Semibold", 12)).pack(anchor="w", pady=(0, 8))
        return card

    def _build_status_card(self, parent: tk.Widget) -> None:
        card = self._card(parent, "System status")
        self.dir_label = ttk.Label(card, text=f"Folder: {watchdog_dir()}", style="Card.TLabel", wraplength=310)
        self.dir_label.pack(anchor="w", pady=(0, 8))
        self.health_label = ttk.Label(card, text="Checking...", style="StatusWarn.TLabel")
        self.health_label.pack(anchor="w", pady=(0, 8))
        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="Refresh", command=self.refresh_all).pack(side="left")
        ttk.Button(row, text="Open Folder", command=self.open_folder).pack(side="left", padx=(8, 0))

    def _build_actions_card(self, parent: tk.Widget) -> None:
        card = self._card(parent, "Run actions")
        ttk.Button(card, text="Run Crash/Backup Sweep", style="Accent.TButton", command=self.run_monitor).pack(fill="x", pady=(0, 8))
        ttk.Button(card, text="Send Morning Brief Now", command=self.run_brief).pack(fill="x", pady=(0, 8))
        ttk.Button(card, text="Send Simple Test Alert", command=self.run_simple_alert).pack(fill="x", pady=(0, 8))
        ttk.Button(card, text="Install / Repair Scheduled Tasks", command=self.install_tasks).pack(fill="x", pady=(0, 8))
        ttk.Button(card, text="Show Scheduled Task Status", command=self.show_task_status).pack(fill="x")

    def _build_scripts_card(self, parent: tk.Widget) -> None:
        card = self._card(parent, "Scripts")
        for label, kind in (("Open Crash Monitor", "monitor"), ("Open Morning Brief", "brief"), ("Open Test Alert", "alert")):
            ttk.Button(card, text=label, command=lambda k=kind: self.open_script(k)).pack(fill="x", pady=(0, 7))

    def _build_tabs(self, parent: tk.Widget) -> None:
        tabs = ttk.Notebook(parent)
        tabs.pack(fill="both", expand=True)

        self.log_text = scrolledtext.ScrolledText(tabs, wrap="word", font=("Consolas", 10), bg="#0f172a", fg="#e2e8f0", insertbackground="#e2e8f0")
        tabs.add(self.log_text, text="Log")

        inc_frame = ttk.Frame(tabs, padding=8)
        tabs.add(inc_frame, text="Incidents")
        columns = ("file", "summary")
        self.incident_tree = ttk.Treeview(inc_frame, columns=columns, show="headings", height=12)
        self.incident_tree.heading("file", text="Incident file")
        self.incident_tree.heading("summary", text="Summary")
        self.incident_tree.column("file", width=250, stretch=False)
        self.incident_tree.column("summary", width=660, stretch=True)
        self.incident_tree.pack(fill="both", expand=True, side="top")
        inc_buttons = ttk.Frame(inc_frame)
        inc_buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(inc_buttons, text="Refresh Incidents", command=self.refresh_incidents).pack(side="left")
        ttk.Button(inc_buttons, text="Open Selected", command=self.open_selected_incident).pack(side="left", padx=(8, 0))

        self.output_text = scrolledtext.ScrolledText(tabs, wrap="word", font=("Consolas", 10), bg="#111827", fg="#d1d5db", insertbackground="#d1d5db")
        tabs.add(self.output_text, text="Command Output")

        help_text = scrolledtext.ScrolledText(tabs, wrap="word", font=("Segoe UI", 10))
        tabs.add(help_text, text="Help")
        help_text.insert("1.0", self._help_content())
        help_text.configure(state="disabled")

    def _help_content(self) -> str:
        return f"""{APP_NAME}

This app wraps the existing PowerShell scripts in {watchdog_dir()}.

Main buttons:
- Run Crash/Backup Sweep: executes Monitor-SystemCrash.ps1 once. It scans Windows event logs for crash IDs {CRASH_EVENT_IDS} and backup/VSS IDs {BACKUP_EVENT_IDS}; your script can also auto-heal VSS services.
- Send Morning Brief Now: executes Send-MorningBrief.ps1 once and appends a heartbeat line to watchdog-history.log.
- Send Simple Test Alert: executes SimpleAlert.ps1. This can send real email/SMS using the credentials in that script.
- Install / Repair Scheduled Tasks: runs Deploy-Watchdog.bat elevated. Approve the Windows UAC prompt if shown.
- Show Scheduled Task Status: queries the three Watchdog scheduled tasks.

Notes:
- Some actions require administrator rights because Windows event logs, VSS services, and scheduled tasks are privileged.
- The EXE is portable. Keep it in the same folder as the .ps1/.bat scripts or set WATCHDOG_DIR to another folder.
- Use --self-test from a terminal for a non-invasive packaging check.
"""

    def append_output(self, text: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.output_text.insert("end", f"\n[{timestamp}] {text}\n")
        self.output_text.see("end")

    def run_async(self, title: str, args: list[str], timeout: int = 300, cwd: Path | None = None) -> None:
        self.append_output(f"START {title}\n$ {' '.join(args)}")

        def worker() -> None:
            try:
                result = run_command(args, timeout=timeout, cwd=cwd or watchdog_dir())
                body = [f"DONE {title} (exit {result.returncode})"]
                if result.stdout.strip():
                    body.append("STDOUT:\n" + result.stdout.rstrip())
                if result.stderr.strip():
                    body.append("STDERR:\n" + result.stderr.rstrip())
                self.work_queue.put(("output", "\n".join(body)))
                self.work_queue.put(("refresh", ""))
            except subprocess.TimeoutExpired:
                self.work_queue.put(("output", f"TIMEOUT {title} after {timeout}s"))
            except Exception as exc:
                self.work_queue.put(("output", f"ERROR {title}: {exc}"))

        threading.Thread(target=worker, daemon=True).start()

    def _drain_queue(self) -> None:
        try:
            while True:
                kind, payload = self.work_queue.get_nowait()
                if kind == "output":
                    self.append_output(payload)
                elif kind == "refresh":
                    self.refresh_all()
        except queue.Empty:
            pass
        self.after(250, self._drain_queue)

    def run_monitor(self) -> None:
        script = get_script_path("monitor")
        if not script.exists():
            messagebox.showerror(APP_NAME, f"Missing script: {script}")
            return
        self.run_async("Crash/Backup Sweep", [powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], timeout=600)

    def run_brief(self) -> None:
        script = get_script_path("brief")
        if not script.exists():
            messagebox.showerror(APP_NAME, f"Missing script: {script}")
            return
        self.run_async("Morning Brief", [powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], timeout=300)

    def run_simple_alert(self) -> None:
        if not messagebox.askyesno(APP_NAME, "This will send a real test email/SMS using SimpleAlert.ps1. Continue?"):
            return
        script = get_script_path("alert")
        if not script.exists():
            messagebox.showerror(APP_NAME, f"Missing script: {script}")
            return
        self.run_async("Simple Test Alert", [powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)], timeout=180)

    def install_tasks(self) -> None:
        deploy = get_script_path("deploy")
        if not deploy.exists():
            messagebox.showerror(APP_NAME, f"Missing deployer: {deploy}")
            return
        if not messagebox.askyesno(APP_NAME, "This opens the installer with administrator privileges and can create/replace scheduled tasks. Continue?"):
            return
        # Start elevated via ShellExecute; output is not capturable from the UAC-launched process.
        ps_cmd = f"Start-Process -FilePath '{deploy}' -Verb RunAs"
        self.run_async("Elevated Task Installer", [powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd], timeout=60)

    def show_task_status(self) -> None:
        names_literal = ",".join([f"'{name}'" for name in TASK_NAMES])
        command = f"$names=@({names_literal}); foreach($n in $names){{ $t=Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue; if($t){{ $i=Get-ScheduledTaskInfo -TaskName $n; [pscustomobject]@{{TaskName=$n; State=$t.State; LastRunTime=$i.LastRunTime; LastTaskResult=$i.LastTaskResult; NextRunTime=$i.NextRunTime}} }} else {{ [pscustomobject]@{{TaskName=$n; State='Missing'; LastRunTime=''; LastTaskResult=''; NextRunTime=''}} }} }} | Format-Table -AutoSize | Out-String -Width 220"
        self.run_async("Scheduled Task Status", [powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command], timeout=60)

    def refresh_all(self) -> None:
        self.refresh_health()
        self.refresh_log()
        self.refresh_incidents()

    def refresh_health(self) -> None:
        ok, messages = validate_installation()
        self.health_label.configure(text="Ready" if ok else "Needs attention", style="StatusGood.TLabel" if ok else "StatusBad.TLabel")
        self.dir_label.configure(text=f"Folder: {watchdog_dir()}")
        self.append_output("Installation check:\n" + "\n".join(messages))

    def refresh_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.insert("1.0", read_recent_log_lines())
        self.log_text.configure(state="disabled")
        self.log_text.see("end")

    def refresh_incidents(self) -> None:
        for item in self.incident_tree.get_children():
            self.incident_tree.delete(item)
        for path in list_incident_files():
            self.incident_tree.insert("", "end", values=(path.name, safe_json_summary(path)), tags=(str(path),))

    def selected_incident_path(self) -> Path | None:
        sel = self.incident_tree.selection()
        if not sel:
            return None
        item = sel[0]
        tags = self.incident_tree.item(item, "tags")
        if tags:
            return Path(tags[0])
        vals = self.incident_tree.item(item, "values")
        if vals:
            return watchdog_dir() / vals[0]
        return None

    def open_selected_incident(self) -> None:
        path = self.selected_incident_path()
        if not path:
            messagebox.showinfo(APP_NAME, "Select an incident first.")
            return
        self.open_path(path)

    def open_folder(self) -> None:
        self.open_path(watchdog_dir())

    def open_script(self, kind: str) -> None:
        self.open_path(get_script_path(kind))

    def open_path(self, path: Path) -> None:
        if not path.exists():
            messagebox.showerror(APP_NAME, f"Path does not exist:\n{path}")
            return
        try:
            os.startfile(str(path))  # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Unable to open {path}:\n{exc}")

    def _on_close(self) -> None:
        self.destroy()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--self-test", action="store_true", help="Run a non-invasive package/install verification and exit.")
    parser.add_argument("--self-test-log", help="Optional path where self-test writes its report; useful for --windowed EXE builds.")
    parser.add_argument("--watchdog-dir", help="Override watchdog folder for this run.")
    args = parser.parse_args(argv)
    if args.watchdog_dir:
        os.environ["WATCHDOG_DIR"] = args.watchdog_dir
    if args.self_test:
        return self_test(args.self_test_log)
    app = WatchdogApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
