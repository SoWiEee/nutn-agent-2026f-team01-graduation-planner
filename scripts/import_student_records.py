"""Import a user-prepared normalized student record JSON into local private storage."""

import argparse
from pathlib import Path

from nutn_agent.student_records import import_records


def main() -> None:
    parser = argparse.ArgumentParser(description="Import normalized records to local private storage")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--confirm", action="store_true", help="Confirm writing private local data")
    parser.add_argument("--replace", action="store_true", help="Explicitly replace a prior import")
    args = parser.parse_args()
    if not args.confirm:
        parser.error("--confirm is required before writing.")
    try:
        count = import_records(args.input, replace=args.replace)
    except (OSError, ValueError):
        parser.error("Import failed; check the normalized JSON and private storage. Existing records were preserved.")
    print(f"Imported {count} records to local private storage.")


if __name__ == "__main__":
    main()
