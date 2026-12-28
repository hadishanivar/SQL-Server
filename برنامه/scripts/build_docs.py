#!/usr/bin/env python3
"""Holoo Live SQL Monitor — documentation builder (CLI).

Builds the two Markdown deliverables from a schema snapshot.

Modes
-----
  --demo            Use a synthetic Holoo-like snapshot (no DB needed).
  --json PATH       Load a snapshot previously saved as JSON.
  --server HOST     Run the READ-ONLY inspector live against SQL Server
                    (requires pyodbc + an ODBC Driver for SQL Server).

Examples
--------
  python scripts/build_docs.py --demo
  python scripts/build_docs.py --json output/database/HolooAccounting-snapshot.json
  python scripts/build_docs.py --server localhost --instance SQLEXPRESS \
        --auth sql --username app_user --password secret --database HolooAccounting
"""
from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from database.inspector import (  # noqa: E402
    live_inspect, snapshot_from_json, snapshot_to_json,
)
from database.sample import build_demo_snapshot  # noqa: E402
from documentation.markdown_generator import write_documentation  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Holoo Live SQL Monitor — documentation builder")
    ap.add_argument("--demo", action="store_true", help="Use a synthetic Holoo-like snapshot.")
    ap.add_argument("--json", help="Path to a snapshot JSON file.")
    ap.add_argument("--out", default=os.path.join(ROOT, "output", "database"),
                    help="Output directory for the Markdown files.")
    ap.add_argument("--server", help="SQL Server host (for live inspection).")
    ap.add_argument("--database", default="master")
    ap.add_argument("--instance")
    ap.add_argument("--port")
    ap.add_argument("--auth", default="sql", choices=["sql", "windows"])
    ap.add_argument("--username")
    ap.add_argument("--password")
    ap.add_argument("--driver", default="ODBC Driver 17 for SQL Server")
    ap.add_argument("--encrypt", action="store_true", default=False,
                    help="Enable TLS encryption on the connection (off by default for 2008).")
    ap.add_argument("--save-json", help="Also write the collected snapshot to this JSON path.")
    args = ap.parse_args(argv)

    if args.demo:
        snapshot = build_demo_snapshot()
    elif args.json:
        snapshot = snapshot_from_json(args.json)
    elif args.server:
        print(f"Connecting to {args.server} ...")
        snapshot = live_inspect(
            args.server, args.database,
            instance=args.instance, port=args.port, auth=args.auth,
            username=args.username, password=args.password,
            driver=args.driver, encrypt=args.encrypt,
        )
    else:
        ap.error("Provide one of: --demo, --json PATH, or --server HOST")

    if args.save_json:
        snapshot_to_json(snapshot, args.save_json)
        print("Snapshot saved:", args.save_json)

    paths = write_documentation(snapshot, args.out)
    print("Documentation written:")
    for p in paths:
        print("  -", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
