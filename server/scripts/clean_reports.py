"""Delete report data from production *after* a verified archive exists.

Scope (deliberately narrow):
    DELETE FROM reports        -- report_ratings and approval_log cascade

Keeps: users, sessions, roster, roster_cycles, roster_cycle_entries,
roster_defaults, refresh_tokens, alembic_version.

Safety gates:
    - the archive manifest must be verified: true
    - the target host must equal the archived source host
    - --execute also requires --confirm-host <exact host>
    - the live report ids must match the archived ids exactly
    - dry-run is the default

Usage:
    uv run scripts/clean_reports.py
    uv run scripts/clean_reports.py --execute --confirm-host ep-...neon.tech
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import sys
from pathlib import Path

import asyncpg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _archive_common import (  # noqa: E402
    archive_out,
    enable_utf8_stdout,
    iso_now,
    require_verified,
    resolve_target,
    write_json,
)

TABLES = [
    "users",
    "roster",
    "roster_cycles",
    "roster_cycle_entries",
    "roster_defaults",
    "reports",
    "report_ratings",
    "approval_log",
]


def read_index_ids(out: Path) -> set[str]:
    path = out / "data" / "report_index.csv"
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return {row["report_id"] for row in csv.DictReader(handle)}


async def table_counts(conn: asyncpg.Connection) -> dict[str, int]:
    return {
        table: await conn.fetchval(f'SELECT count(*) FROM "{table}"')
        for table in TABLES
    }


async def clean(
    target,
    out: Path,
    manifest: dict,
    execute: bool,
    confirm_host: str | None,
) -> None:
    if target.host != manifest["source"]["host"]:
        raise SystemExit(
            "Refusing: target host does not match the archive manifest.\n"
            f"  target:   {target.host}\n"
            f"  archived: {manifest['source']['host']}"
        )

    archived_ids = read_index_ids(out)

    conn = await asyncpg.connect(**target.dsn_kwargs())
    try:
        current_ids = {
            str(row["id"]) for row in await conn.fetch("SELECT id FROM reports")
        }
        before = await table_counts(conn)

        missing = archived_ids - current_ids
        extra = current_ids - archived_ids
        if missing or extra:
            print(f"Archived reports: {len(archived_ids)}")
            print(f"Live reports:     {len(current_ids)}")
            if missing:
                print(f"Missing since export ({len(missing)}): {sorted(missing)[:5]}")
            if extra:
                print(f"Added since export ({len(extra)}): {sorted(extra)[:5]}")
            raise SystemExit(
                "Refusing: the live report set changed since the archive was made.\n"
                "Re-run export_archive.py, dump_archive.py, render_report_pdfs.ts "
                "and verify_archive.py against the current data first."
            )

        print()
        print(f"Target:  {target.public()}")
        print(f"Archive: {out}  (verified {manifest.get('verified_at')})")
        print()
        print("Before:")
        for table in TABLES:
            print(f"  {table:<24} {before[table]:>6}")
        print()
        print("Planned:")
        print("  DELETE FROM reports;   -- report_ratings + approval_log cascade")
        print(f"  reports to delete: {len(current_ids)}")
        print("  kept: users, roster, roster_cycles, roster_cycle_entries, roster_defaults")

        if not execute:
            print()
            print("DRY RUN -- nothing changed.")
            print(
                "To execute: uv run scripts/clean_reports.py --execute "
                f"--confirm-host {target.host}"
            )
            return

        if confirm_host != target.host:
            raise SystemExit(
                "Refusing: --execute requires --confirm-host with the exact target host.\n"
                f"  expected: {target.host}"
            )

        async with conn.transaction():
            await conn.execute("DELETE FROM reports")
            after_delete = await table_counts(conn)
            if (
                after_delete["reports"]
                or after_delete["report_ratings"]
                or after_delete["approval_log"]
            ):
                raise RuntimeError(
                    "Cascade check failed inside the transaction; rolling back."
                )

        for table in ("reports", "report_ratings", "approval_log"):
            await conn.execute(f'ANALYZE "{table}"')

        after = await table_counts(conn)
        log = {
            "cleaned_at": iso_now(),
            "source": {
                "host": target.host,
                "database": target.database,
                "user": target.user,
            },
            "archive": str(out),
            "manifest_verified_at": manifest.get("verified_at"),
            "deleted_reports": len(current_ids),
            "before": before,
            "after": after,
        }
        write_json(out / "_clean_log.json", log)

        print()
        print("After:")
        for table in TABLES:
            print(f"  {table:<24} {after[table]:>6}")
        print()
        print(f"Deleted {len(current_ids)} reports (ratings and audit rows cascaded).")
        print(f"Log: {out / '_clean_log.json'}")
    finally:
        await conn.close()


def main() -> None:
    enable_utf8_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-key", default="DATABASE_URL_REAL")
    parser.add_argument("--out", default=None)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--confirm-host", default=None)
    parser.add_argument("--allow-same", action="store_true")
    args = parser.parse_args()

    out = archive_out(args.out)
    manifest = require_verified(out)
    target = resolve_target(args.env_key, allow_same=args.allow_same)

    asyncio.run(
        clean(target, out, manifest, args.execute, args.confirm_host)
    )


if __name__ == "__main__":
    main()
