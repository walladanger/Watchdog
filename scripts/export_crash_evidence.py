from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from warwick_watchdog.config import load_config, resolve_path
from warwick_watchdog.crash import build_freeze_frame
from warwick_watchdog.database import WatchdogStore
from warwick_watchdog.exporters import export_freeze_frame_bundle


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a Warwick Watchdog crash freeze-frame evidence bundle.")
    parser.add_argument("--config", default=None)
    parser.add_argument("--crash-time-utc", default=None, help="Optional exact crash marker time in UTC ISO format.")
    parser.add_argument("--before-minutes", type=int, default=45)
    parser.add_argument("--after-minutes", type=int, default=180)
    args = parser.parse_args()

    root = Path.cwd()
    config = load_config(args.config)
    store = WatchdogStore(resolve_path(config, "database_path", root))
    try:
        frame = build_freeze_frame(
            store,
            args.crash_time_utc,
            before_minutes=args.before_minutes,
            after_minutes=args.after_minutes,
        )
        store.insert_freeze_frame(frame)
        exports = export_freeze_frame_bundle(resolve_path(config, "exports_dir", root), frame)
        print(json.dumps({"event_key": frame["event_key"], "summary": frame["plain_language_summary"], "exports": exports}, indent=2))
    finally:
        store.close()


if __name__ == "__main__":
    main()
