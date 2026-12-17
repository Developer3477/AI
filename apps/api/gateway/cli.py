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
    owner_bootstrap = sub.add_parser("owner-bootstrap", help="issue a one-time localhost owner-enrollment code for an existing dev database")
    owner_bootstrap.add_argument("--db", default=os.environ.get("GATEWAY_DB", "./state/gateway.sqlite3"))
    args = parser.parse_args()
    store = Storage(args.db)
    if args.command == "owner-bootstrap":
        try:
            code = store.issue_owner_bootstrap()
        except ValueError as exc:
            raise SystemExit(str(exc))
        print("Local-only owner enrollment code; shown once:")
        print(code)
        return
    if args.free_daily_limit < 1:
        parser.error("--free-daily-limit must be positive")
    try:
        records = store.bootstrap(free_limit=args.free_daily_limit)
    except ValueError as exc:
        raise SystemExit(str(exc))
    print("Save these tenant API keys and the owner enrollment code now. They will not be shown again.")
    print(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
