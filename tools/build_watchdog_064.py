from __future__ import annotations

import argparse
import hashlib
import shutil
import zipfile
from pathlib import Path

OLD = "0.6.3"
NEW = "0.6.4"
APP = "Warwick-Watchdog-Codex-App"
TEXT_EXTENSIONS = {
    ".py", ".ps1", ".psm1", ".cmd", ".bat", ".md", ".txt", ".json", ".xml",
    ".toml", ".ini", ".cfg", ".yaml", ".yml", ".html", ".htm", ".css", ".js", ".mjs", ".cs", ".csproj",
}


def native_host_source_text() -> str:
    return r'''using System;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace WatchdogNativeHost;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        ApplicationConfiguration.Initialize();
        var url = args.Length > 0 ? args[0] : "http://127.0.0.1:8799/";
        if (!Uri.TryCreate(url, UriKind.Absolute, out var uri) || !uri.IsLoopback || (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps))
        {
            MessageBox.Show("Watchdog refused to open a non-local dashboard URL.", "Warwick Watchdog", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return;
        }
        Application.Run(new WatchdogWindow(uri));
    }
}

internal sealed class WatchdogWindow : Form
{
    private readonly Uri _dashboardUri;
    private readonly WebView2 _webView = new() { Dock = DockStyle.Fill };

    internal WatchdogWindow(Uri dashboardUri)
    {
        _dashboardUri = dashboardUri;
        Text = "Warwick Watchdog";
        StartPosition = FormStartPosition.CenterScreen;
        MinimumSize = new Size(960, 650);
        ClientSize = new Size(1440, 900);
        BackColor = Color.FromArgb(7, 16, 13);
        Controls.Add(_webView);
        Shown += async (_, _) => await InitializeAsync();
    }

    private async Task InitializeAsync()
    {
        try
        {
            var dataDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Warwick Watchdog", "WebView2");
            var env = await CoreWebView2Environment.CreateAsync(userDataFolder: dataDir);
            await _webView.EnsureCoreWebView2Async(env);
            var core = _webView.CoreWebView2;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.NavigationStarting += OnNavigationStarting;
            core.NewWindowRequested += OnNewWindowRequested;
            core.ProcessFailed += (_, _) => BeginInvoke(new Action(() => ShowLoadFailure("The Watchdog window renderer stopped unexpectedly.")));
            core.Navigate(_dashboardUri.AbsoluteUri);
        }
        catch (WebView2RuntimeNotFoundException)
        {
            ShowLoadFailure("Microsoft Edge WebView2 Runtime is required. It is normally included with Windows 11.");
        }
        catch (Exception ex)
        {
            ShowLoadFailure("Watchdog could not initialize its native window.\n\n" + ex.Message);
        }
    }

    private static bool IsAllowed(Uri? uri) => uri is not null && uri.IsLoopback && (uri.Scheme == Uri.UriSchemeHttp || uri.Scheme == Uri.UriSchemeHttps);

    private void OnNavigationStarting(object? sender, CoreWebView2NavigationStartingEventArgs e)
    {
        if (!Uri.TryCreate(e.Uri, UriKind.Absolute, out var uri) || !IsAllowed(uri)) e.Cancel = true;
    }

    private void OnNewWindowRequested(object? sender, CoreWebView2NewWindowRequestedEventArgs e)
    {
        e.Handled = true;
        if (!Uri.TryCreate(e.Uri, UriKind.Absolute, out var uri) || !IsAllowed(uri)) return;
        var child = new WatchdogWindow(uri) { Owner = this, StartPosition = FormStartPosition.CenterParent };
        child.Show(this);
    }

    private void ShowLoadFailure(string message)
    {
        MessageBox.Show(this, message, "Warwick Watchdog", MessageBoxButtons.OK, MessageBoxIcon.Error);
        Close();
    }
}
'''


def native_host_project_text() -> str:
    return '''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>WinExe</OutputType>
    <TargetFramework>net8.0-windows</TargetFramework>
    <UseWindowsForms>true</UseWindowsForms>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <AssemblyName>WatchdogNativeHost</AssemblyName>
    <RootNamespace>WatchdogNativeHost</RootNamespace>
  </PropertyGroup>
  <ItemGroup>
    <PackageReference Include="Microsoft.Web.WebView2" Version="1.0.3485.44" />
  </ItemGroup>
</Project>
'''


def patch_dashboard_launchers(package_root: Path, working: Path) -> list[Path]:
    expected = [
        package_root / f"START-HERE-{APP}-{NEW}.cmd",
        package_root / f"OPEN-DASHBOARD-{APP}-{NEW}.cmd",
    ]
    old_line = 'start "" "http://127.0.0.1:8799"'
    host_rel = working.relative_to(package_root) / "native-host" / "WatchdogNativeHost.exe"
    host_rel_text = str(host_rel).replace("/", "\\")
    replacement = f'"%~dp0{host_rel_text}" "http://127.0.0.1:8799"'

    patched: list[Path] = []
    for path in expected:
        if not path.is_file():
            raise RuntimeError(f"Expected dashboard launcher is missing: {path.name}")
        text = path.read_text(encoding="utf-8")
        count = text.count(old_line)
        if count != 1:
            raise RuntimeError(f"Dashboard launcher {path.name} expected exactly one browser launch, found {count}")
        path.write_text(text.replace(old_line, replacement, 1), encoding="utf-8", newline="\n")
        patched.append(path)
    return patched


def replace_versions(root: Path) -> None:
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        updated = raw.replace(OLD, NEW)
        if updated != raw:
            path.write_text(updated, encoding="utf-8", newline="\n")


def rename_versioned_paths(root: Path) -> Path:
    for path in sorted(root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if OLD in path.name:
            path.rename(path.with_name(path.name.replace(OLD, NEW)))
    if OLD in root.name:
        new_root = root.with_name(root.name.replace(OLD, NEW))
        root.rename(new_root)
        return new_root
    return root


def prepare(repo: Path) -> Path:
    source_zip = repo / "releases" / OLD / f"{APP}-{OLD}.zip"
    if not source_zip.exists():
        raise FileNotFoundError(source_zip)

    build = repo / ".build-watchdog-064"
    if build.exists():
        shutil.rmtree(build)
    extracted = build / "extracted"
    extracted.mkdir(parents=True)
    with zipfile.ZipFile(source_zip) as zf:
        zf.extractall(extracted)

    roots = [path for path in extracted.iterdir() if path.is_dir()]
    if len(roots) != 1:
        raise RuntimeError(f"Expected one package root, found {len(roots)}")
    root = roots[0]
    replace_versions(root)
    root = rename_versioned_paths(root)

    working = root / f"{APP}-{NEW}-Working-App"
    if not working.exists():
        raise FileNotFoundError(working)

    patched = patch_dashboard_launchers(root, working)

    host_src = build / "native-host-src"
    host_src.mkdir(parents=True)
    (host_src / "WatchdogNativeHost.csproj").write_text(native_host_project_text(), encoding="utf-8")
    (host_src / "Program.cs").write_text(native_host_source_text(), encoding="utf-8")

    print(f"working_app={working}")
    print("patched_dashboard_launchers=" + ",".join(str(path) for path in patched))
    print(f"native_host_project={host_src / 'WatchdogNativeHost.csproj'}")
    return working


def package(repo: Path) -> Path:
    build = repo / ".build-watchdog-064"
    extracted = build / "extracted"
    roots = [path for path in extracted.iterdir() if path.is_dir()]
    if len(roots) != 1:
        raise RuntimeError("Prepared package root missing.")
    root = roots[0]
    working = root / f"{APP}-{NEW}-Working-App"
    host = working / "native-host" / "WatchdogNativeHost.exe"
    if not host.exists():
        raise FileNotFoundError(host)

    for launcher_name in (
        f"START-HERE-{APP}-{NEW}.cmd",
        f"OPEN-DASHBOARD-{APP}-{NEW}.cmd",
    ):
        launcher_text = (root / launcher_name).read_text(encoding="utf-8")
        if 'start "" "http://127.0.0.1:8799"' in launcher_text:
            raise RuntimeError(f"External browser launch remains in {launcher_name}")
        if "native-host\\WatchdogNativeHost.exe" not in launcher_text:
            raise RuntimeError(f"Native host launch missing from {launcher_name}")

    release_dir = repo / "releases" / NEW
    if release_dir.exists():
        shutil.rmtree(release_dir)
    release_dir.mkdir(parents=True)
    zip_path = release_dir / f"{APP}-{NEW}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(root.parent))

    with zipfile.ZipFile(zip_path) as zf:
        bad = zf.testzip()
        if bad:
            raise RuntimeError(f"ZIP verification failed at {bad}")

    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    (release_dir / f"{APP}-{NEW}.sha256").write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")
    (release_dir / "README.md").write_text(
        f"# {APP}-{NEW}\n\nNative-window release based on validated {OLD}.\n\n"
        "## Included changes\n\n"
        "- START-HERE and OPEN-DASHBOARD now open Watchdog in a dedicated WebView2 desktop window instead of the default browser.\n"
        "- The monitoring service, dashboard UI, data collection, installer, and panel behavior are otherwise preserved from 0.6.3.\n"
        "- The native window accepts loopback HTTP/HTTPS navigation only and blocks external navigation.\n"
        "- Missing WebView2 produces a clear local error instead of silently falling back to Chrome or another browser.\n\n"
        f"## Package integrity\n\n- SHA-256: `{digest}`\n- Package: `{zip_path.name}`\n",
        encoding="utf-8",
    )
    print(f"zip={zip_path}")
    print(f"sha256={digest}")
    return zip_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "package"])
    args = parser.parse_args()
    repo = Path.cwd()
    if args.mode == "prepare":
        prepare(repo)
    else:
        package(repo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
