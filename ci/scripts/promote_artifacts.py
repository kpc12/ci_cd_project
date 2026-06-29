"""
Promote a validated database file into a target slot, keeping one
rollback backup of whatever was there before.

"Promotion" here means: copy the exact bytes of the database that already
passed dbt tests + Great Expectations in the staging job. We deliberately do
NOT rebuild/re-run models against prod - prod gets the literal artifact that
staging validated, so what you tested is what ships.

Usage:
    python ci/scripts/promote_artifacts.py \\
        --source /path/to/staging.db \\
        --dest /path/to/prod.db
"""
import argparse
import shutil
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Validated database file to promote")
    parser.add_argument("--dest", required=True, help="Destination path (e.g. the prod db file)")
    args = parser.parse_args()

    source = Path(args.source)
    dest = Path(args.dest)

    if not source.exists():
        print(f"Source database not found: {source}", file=sys.stderr)
        sys.exit(1)

    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists():
        backup = dest.with_suffix(dest.suffix + ".previous")
        shutil.copy2(dest, backup)
        print(f"Backed up previous prod database to {backup}")

    shutil.copy2(source, dest)
    print(f"Promoted {source} -> {dest}")


if __name__ == "__main__":
    main()
