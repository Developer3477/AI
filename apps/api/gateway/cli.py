from __future__ import annotations
import argparse
import json
import os
from .storage import Storage


def main():
    parser = argparse.ArgumentParser(prog="gateway")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="initialize database and bootstrap owner + demo FREE tenant")
    init.add_argument("--db", default=os.environ.get("GATEWAY_DB", "./state/gateway.sqlite3"))
    init.add_argument("--free-daily-limit", type=int, default=1000)
    args = parser.parse_args()
    if args.free_daily_limit < 1:
        parser.error("--free-daily-limit must be positive")
    try:
        records = Storage(args.db).bootstrap(free_limit=args.free_daily_limit)
    except ValueError as exc:
        raise SystemExit(str(exc))
    print("Save these API keys now. They will not be shown again.")
    print(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
