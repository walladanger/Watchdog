import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_watchdog_064 as b


class NativeWindowPatchTests(unittest.TestCase):
    def test_patches_start_here_and_open_dashboard_cmd_launchers(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "Warwick-Watchdog-Codex-App-0.6.4"
            working = root / "Warwick-Watchdog-Codex-App-0.6.4-Working-App"
            working.mkdir(parents=True)
            for name in (
                "START-HERE-Warwick-Watchdog-Codex-App-0.6.4.cmd",
                "OPEN-DASHBOARD-Warwick-Watchdog-Codex-App-0.6.4.cmd",
            ):
                (root / name).write_text(
                    '@echo off\nstart "" "http://127.0.0.1:8799"\n',
                    encoding="utf-8",
                )

            patched = b.patch_dashboard_launchers(root, working)
            self.assertEqual(2, len(patched))
            for path in patched:
                text = path.read_text(encoding="utf-8")
                self.assertIn("native-host\\WatchdogNativeHost.exe", text)
                self.assertIn("http://127.0.0.1:8799", text)
                self.assertNotIn('start "" "http://127.0.0.1:8799"', text)

    def test_refuses_to_guess_when_expected_cmd_launchers_do_not_match(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "Warwick-Watchdog-Codex-App-0.6.4"
            working = root / "Warwick-Watchdog-Codex-App-0.6.4-Working-App"
            working.mkdir(parents=True)
            (root / "START-HERE-Warwick-Watchdog-Codex-App-0.6.4.cmd").write_text("@echo off\n", encoding="utf-8")
            (root / "OPEN-DASHBOARD-Warwick-Watchdog-Codex-App-0.6.4.cmd").write_text("@echo off\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "launcher"):
                b.patch_dashboard_launchers(root, working)

    def test_host_source_uses_webview2_and_loopback_only_navigation(self):
        source = b.native_host_source_text()
        self.assertIn("Microsoft.Web.WebView2.WinForms", source)
        self.assertIn("CoreWebView2", source)
        self.assertIn("IsLoopback", source)
        self.assertIn("NavigationStarting", source)
        self.assertIn("NewWindowRequested", source)


if __name__ == "__main__":
    unittest.main()
