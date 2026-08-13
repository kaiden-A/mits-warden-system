"""
Clean database - delete all data while keeping the schema.

Usage:
    uv run scripts/clean_db.py
    uv run scripts/clean_db.py --yes

Options:
    --yes   Skip the interactive confirmation prompt (for CI/automation)
"""

import argparse
import asyncio
from urllib.parse import urlparse

from sqlalchemy import text

from app.config import settings
from app.database import get_session_maker

TABLES = [
    "refresh_tokens",
    "report_ratings",
    "approval_log",
    "reports",
    "roster_cycle_entries",
    "roster_cycles",
    "roster_defaults",
    "roster",
    "users",
]


async def clean() -> None:
    async_session = get_session_maker()
    async with async_session() as db:
        await db.execute(
            text(
                "TRUNCATE TABLE "
                + ", ".join(TABLES)
                + " RESTART IDENTITY CASCADE"
            )
        )
        await db.commit()
        print(f"Cleaned {len(TABLES)} tables:")
        for table in TABLES:
            print(f"  - {table}")


def is_local_database() -> bool:
    host = urlparse(settings.DATABASE_URL).hostname or ""
    return host in ("localhost", "127.0.0.1", "0.0.0.0")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip the confirmation prompt (required for non-local databases)",
    )
    args = parser.parse_args()

    if not is_local_database() and not args.yes:
        print(
            "ERROR: Refusing to clean a non-local database without --yes.\n"
            "       Re-run with `--yes` if you really want to delete ALL data "
            "in this database."
        )
        raise SystemExit(1)

    if not args.yes:
        answer = input(
            "This will DELETE ALL DATA in the database. Continue? [y/N] "
        ).strip().lower()
        if answer not in ("y", "yes"):
            print("Aborted.")
            raise SystemExit(0)

    asyncio.run(clean())