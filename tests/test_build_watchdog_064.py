import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_watchdog_064 as b


class NativeWindowPatchTests(unittest.TestCase):
    def test_patches_single_python_webbrowser_dashboard_launch(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / "watchdog" / "tray.py"
            target.parent.mkdir(parents=True)
            target.write_text(
                "import webbrowser\n\ndef open_dashboard(url):\n    webbrowser.open(url)\n",
                encoding="utf-8",
            )
            patched = b.patch_browser_launch(root)
            self.assertEqual([target], patched)
            text = target.read_text(encoding="utf-8")
            self.assertIn("from watchdog.native_window import open_native_window", text)
            self.assertIn("open_native_window(url)", text)
            self.assertNotIn("webbrowser.open(url)", text)

    def test_refuses_to_guess_when_no_supported_browser_launch_exists(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "watchdog").mkdir()
            (root / "watchdog" / "tray.py").write_text("print('no launcher')\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "browser-launch"):
                b.patch_browser_launch(root)

    def test_native_window_module_never_falls_back_to_default_browser(self):
        module = b.native_window_module_text()
        self.assertIn("WatchdogNativeHost.exe", module)
        self.assertNotIn("webbrowser", module)
        self.assertIn("raise RuntimeError", module)

    def test_host_source_uses_webview2_and_loopback_only_navigation(self):
        source = b.native_host_source_text()
        self.assertIn("Microsoft.Web.WebView2.WinForms", source)
        self.assertIn("CoreWebView2", source)
        self.assertIn("IsLoopback", source)
        self.assertIn("NavigationStarting", source)
        self.assertIn("NewWindowRequested", source)


if __name__ == "__main__":
    unittest.main()
