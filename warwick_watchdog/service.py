from __future__ import annotations

import argparse
import logging
import signal
import time
from pathlib import Path

from warwick_watchdog.config import load_config, resolve_path
from warwick_watchdog.database import WatchdogStore
from warwick_watchdog.naming import APP_DISPLAY_NAME, versioned_filename
from warwick_watchdog.telemetry import TelemetryCollector


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Warwick Watchdog collector service")
    parser.add_argument("--config", default=None)
    parser.add_argument("--once", action="store_true", help="Collect one sample then exit")
    args = parser.parse_args()

    config = load_config(args.config)
    logs_dir = resolve_path(config, "logs_dir", Path.cwd())
    logs_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=logs_dir / versioned_filename("collector", "log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logging.info("%s collector starting", APP_DISPLAY_NAME)
    store = WatchdogStore(resolve_path(config, "database_path", Path.cwd()))
    collector = TelemetryCollector(store, config)
    stopping = False

    def stop(*_: object) -> None:
        nonlocal stopping
        stopping = True
        collector.stop()
        store.close()

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    if args.once:
        sample = collector.sample_once()
        collector.flush_shutdown()
        print(sample)
        store.close()
        return

    collector.start()
    while not stopping:
        time.sleep(1)


if __name__ == "__main__":
    main()

