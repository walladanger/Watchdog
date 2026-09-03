# Warwick-Watchdog-Codex-App-0.6.4

Native-window release based on validated 0.6.3.

## Included changes

- START-HERE and OPEN-DASHBOARD now open Watchdog in a dedicated WebView2 desktop window instead of the default browser.
- The monitoring service, dashboard UI, data collection, installer, and panel behavior are otherwise preserved from 0.6.3.
- The native window accepts loopback HTTP/HTTPS navigation only and blocks external navigation.
- Missing WebView2 produces a clear local error instead of silently falling back to Chrome or another browser.

## Package integrity

- SHA-256: `f64db1593011a647cbcb5e4ddfe98947d3c42425bb85453c63a940b9b43552d5`
- Package: `Warwick-Watchdog-Codex-App-0.6.4.zip`
