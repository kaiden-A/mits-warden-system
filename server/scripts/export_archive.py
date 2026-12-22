"""Export the 2026 warden reports to a self-contained archive.

Read-only. Writes:

    report-2026/data/<table>.csv        one CSV per table
    report-2026/data/reports.json       nested, re-importable report bundle
    report-2026/data/report_index.csv   one row per report + PDF filename
    report-2026/_manifest.json          counts, hashes, source, provenance

Usage:
    uv run scripts/export_archive.py
    uv run scripts/export_archive.py --env-key DATABASE_URL_REAL
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import uuid
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path

import asyncpg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _archive_common import (  # noqa: E402
    DbTarget,
    archive_out,
    enable_utf8_stdout,
    file_entry,
    git_commit,
    guard_new_archive,
    iso_now,
    resolve_target,
    write_json,
)

TABLES = [
    ("users", "users.csv"),
    ("roster", "roster.csv"),
    ("roster_cycles", "roster_cycles.csv"),
    ("roster_cycle_entries", "roster_cycle_entries.csv"),
    ("roster_defaults", "roster_defaults.csv"),
    ("reports", "reports.csv"),
    ("report_ratings", "report_ratings.csv"),
    ("approval_log", "approval_log.csv"),
]

ORDER_BY = {
    "users": "created_at",
    "roster": "date",
    "roster_cycles": "start_date",
    "roster_cycle_entries": "date",
    "roster_defaults": "updated_at",
    "reports": "date, hostel",
    "report_ratings": "report_id, section_id, item_key",
    "approval_log": "created_at",
}

# Never copy credential material into an archive or a CSV.
DENY_COLUMNS = {"password_hash", "must_change_password"}


def cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def json_value(value):
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    return value


def pdf_filename(report: dict) -> str:
    hostel = str(report["hostel"]).replace(" ", "-")
    return f"{report['date']}_{hostel}_{str(report['id'])[:8]}.pdf"


def person(user_id, users: dict[str, dict]) -> dict | None:
    if not user_id:
        return None
    key = str(user_id)
    user = users.get(key)
    return {
        "id": key,
        "name": user["name"] if user else "",
        "email": user["email"] if user else "",
    }


async def fetch_columns(conn: asyncpg.Connection, table: str) -> list[str]:
    rows = await conn.fetch(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = $1
        ORDER BY ordinal_position
        """,
        table,
    )
    return [row["column_name"] for row in rows if row["column_name"] not in DENY_COLUMNS]


async def export(target: DbTarget, out: Path, env_key: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    data_dir = out / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (out / "pdf").mkdir(exist_ok=True)
    (out / "dump").mkdir(exist_ok=True)

    conn = await asyncpg.connect(**target.dsn_kwargs())
    try:
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            alembic = await conn.fetchval(
                "SELECT version_num FROM alembic_version"
            ) if await conn.fetchval(
                "SELECT to_regclass('public.alembic_version') IS NOT NULL"
            ) else None

            tables: dict[str, list[dict]] = {}
            columns: dict[str, list[str]] = {}
            counts: dict[str, int] = {}

            for table, _ in TABLES:
                cols = await fetch_columns(conn, table)
                if not cols:
                    raise SystemExit(f"Table not found in target database: {table}")
                columns[table] = cols

                order = [
                    part.strip()
                    for part in ORDER_BY.get(table, "").split(",")
                    if part.strip() and part.strip() in cols
                ]
                sql = "SELECT " + ", ".join(f'"{c}"' for c in cols) + f' FROM "{table}"'
                if order:
                    sql += " ORDER BY " + ", ".join(f'"{c}"' for c in order)

                records = await conn.fetch(sql)
                rows = [dict(record) for record in records]

                db_count = await conn.fetchval(f'SELECT count(*) FROM "{table}"')
                if db_count != len(rows):
                    raise SystemExit(
                        f"Row count mismatch for {table}: db={db_count} fetched={len(rows)}"
                    )

                tables[table] = rows
                counts[table] = len(rows)

                csv_path = data_dir / dict(TABLES)[table]
                with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
                    writer = csv.writer(handle, lineterminator="\n")
                    writer.writerow(cols)
                    for row in rows:
                        writer.writerow([cell(row[col]) for col in cols])
                print(f"  {table:<24} {len(rows):>6} rows -> {csv_path.name}")

            users = {str(row["id"]): row for row in tables["users"]}

            ratings: dict[str, dict] = {}
            for row in tables["report_ratings"]:
                ratings.setdefault(str(row["report_id"]), {}).setdefault(
                    row["section_id"], {}
                )[row["item_key"]] = row["rating"] or ""

            trails: dict[str, list] = {}
            for row in tables["approval_log"]:
                trails.setdefault(str(row["report_id"]), []).append(
                    {
                        "action": row["action"],
                        "note": row["note"],
                        "at": json_value(row["created_at"]),
                        "user": person(row["user_id"], users),
                    }
                )
            for entries in trails.values():
                entries.sort(key=lambda entry: entry["at"] or "")

            reports: list[dict] = []
            index_rows: list[dict] = []
            for row in tables["reports"]:
                report = {key: json_value(value) for key, value in row.items()}
                report_id = str(row["id"])
                report["submitted_by"] = person(row["submitted_by"], users)
                report["duty_warden"] = person(row["duty_warden_id"], users)
                report["reviewed_by"] = person(row["reviewed_by"], users)
                report["flagged_by"] = person(row["flagged_by"], users)
                report["ratings"] = ratings.get(report_id, {})
                report["approval_trail"] = trails.get(report_id, [])
                reports.append(report)

                submitter = report["submitted_by"] or {}
                duty = report["duty_warden"] or {}
                index_rows.append(
                    {
                        "report_id": report_id,
                        "date": report["date"],
                        "hostel": report["hostel"],
                        "status": report["status"],
                        "submitted_by": submitter.get("name", ""),
                        "submitted_by_email": submitter.get("email", ""),
                        "duty_warden": duty.get("name", ""),
                        "duty_warden_email": duty.get("email", ""),
                        "is_substitution": report.get("is_substitution", False),
                        "inspection_time": report.get("inspection_time") or "",
                        "submitted_at": report.get("submitted_at") or "",
                        "reviewed_at": report.get("reviewed_at") or "",
                        "flagged_at": report.get("flagged_at") or "",
                        "rating_rows": sum(
                            len(items) for items in report["ratings"].values()
                        ),
                        "approval_events": len(report["approval_trail"]),
                        "pdf_file": f"pdf/{pdf_filename(report)}",
                    }
                )

    finally:
        await conn.close()

    report_dates = [row["date"] for row in tables["reports"]]
    payload = {
        "exported_at": iso_now(),
        "source": {
            "env_key": env_key,
            "host": target.host,
            "database": target.database,
            "alembic_revision": alembic,
        },
        "count": len(reports),
        "reports": reports,
    }
    reports_path = data_dir / "reports.json"
    write_json(reports_path, payload)
    print(f"  reports.json             {len(reports):>6} reports")

    index_path = data_dir / "report_index.csv"
    index_columns = list(index_rows[0].keys()) if index_rows else [
        "report_id", "date", "hostel", "status", "pdf_file"
    ]
    with index_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=index_columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(index_rows)
    print(f"  report_index.csv         {len(index_rows):>6} rows")

    files = [
        file_entry(path, out)
        for path in sorted(data_dir.rglob("*"))
        if path.is_file()
    ]

    manifest = {
        "archive_version": 1,
        "exported_at": iso_now(),
        "verified": False,
        "source": {
            "env_key": env_key,
            "host": target.host,
            "database": target.database,
            "user": target.user,
            "alembic_revision": alembic,
        },
        "git_commit": git_commit(),
        "date_range": {
            "min": min(report_dates) if report_dates else None,
            "max": max(report_dates) if report_dates else None,
        },
        "counts": counts,
        "files": files,
    }
    write_json(out / "_manifest.json", manifest)

    summary = [
        "Archive export",
        f"target: {target.public()}",
        f"alembic: {alembic}",
        f"exported_at: {manifest['exported_at']}",
        f"date range: {manifest['date_range']['min']} -> {manifest['date_range']['max']}",
        "",
        "counts:",
        *[f"  {table:<24} {count:>6}" for table, count in counts.items()],
        "",
        f"reports.json: {len(reports)}",
        f"size: {sum(entry['bytes'] for entry in files):,} bytes",
    ]
    (out / "export.log").write_text("\n".join(summary) + "\n", encoding="utf-8")

    print()
    print(f"Manifest: {out / '_manifest.json'}")
    print(f"Reports:  {len(reports)}")
    print("Next:     uv run scripts/dump_archive.py")


def main() -> None:
    enable_utf8_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-key", default="DATABASE_URL_REAL")
    parser.add_argument("--out", default=None, help="Archive folder (default: report-2026)")
    parser.add_argument(
        "--allow-same",
        action="store_true",
        help="Allow --env-key to be the same database as DATABASE_URL",
    )
    args = parser.parse_args()

    out = archive_out(args.out)
    guard_new_archive(out)

    target = resolve_target(args.env_key, allow_same=args.allow_same)

    print()
    print("Exporting read-only snapshot (REPEATABLE READ)...")
    asyncio.run(export(target, out, args.env_key))


if __name__ == "__main__":
    main()
