"""Restore archived reports without bringing back old wardens as active accounts.

Restores:
    reports, report_ratings, approval_log

Old archived users are only restored when they are referenced by a report or
an approval-log row. A referenced user whose e-mail already exists in the live
database (for example the current pentadbir account) is reused and the old
foreign keys are remapped to that live row. Every other referenced old user is
inserted as a read-only historical identity:

    role="warden", roles=[], is_admin=false, status="revoked",
    zitadel_sub=NULL, archived_at=<restore time>

Historical users cannot log in and are hidden from the warden management list.
Roster cycles, schedules and unreferenced old users are not restored.

Safety:
    - dry-run is the default
    - archive manifest must be verified
    - the target host must match the archived source host
    - --execute requires --confirm-host <exact host>
    - the whole restore runs in one transaction
    - overlapping report ids or (date, hostel) slots abort before any write
    - post-insert counts and foreign-key links are checked before commit

Usage:
    uv run scripts/restore_reports.py
    uv run scripts/restore_reports.py --execute --confirm-host ep-...neon.tech
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import sys
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from pathlib import Path

import asyncpg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _archive_common import (  # noqa: E402
    DbTarget,
    _parse_url,
    archive_out,
    enable_utf8_stdout,
    iso_now,
    load_env,
    require_verified,
    write_json,
)

REPORT_COLUMNS = [
    "id",
    "date",
    "hostel",
    "submitted_by",
    "duty_warden_id",
    "is_substitution",
    "is_late",
    "inspection_time",
    "status",
    "submitted_at",
    "reviewed_by",
    "reviewed_at",
    "flagged_by",
    "flagged_at",
    "admin_note",
    "aduan_kerosakan",
    "murid_sakit",
    "kawalan_keselamatan",
    "catatan_tambahan",
    "created_at",
    "updated_at",
]
REPORT_USER_FIELDS = ("submitted_by", "duty_warden_id", "reviewed_by", "flagged_by")
REQUIRED_TABLES = ["users", "reports", "report_ratings", "approval_log"]


@dataclass(frozen=True)
class HistoricalUser:
    id: uuid.UUID
    email: str
    name: str
    hostel: str | None
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass
class ArchiveData:
    users: dict[str, dict[str, str]]
    reports: list[dict[str, str]]
    ratings: list[dict[str, str]]
    logs: list[dict[str, str]]


def current_target(env_key: str) -> DbTarget:
    raw = load_env().get(env_key, "").strip()
    if not raw:
        raise SystemExit(f"{env_key} is empty in server/.env")
    host, port, user, password, database = _parse_url(raw)
    return DbTarget(env_key, host, port, user, password, database)


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"Missing archive file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def parse_ts(value: str, *, field: str, row_id: str) -> datetime | None:
    if value == "":
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise SystemExit(f"Timestamp without timezone: {field} in {row_id}")
    return parsed


def parse_date(value: str, *, field: str, row_id: str) -> date:
    if value == "":
        raise SystemExit(f"Missing {field} in {row_id}")
    return date.fromisoformat(value)


def parse_time(value: str, *, field: str, row_id: str) -> time | None:
    if value == "":
        return None
    return time.fromisoformat(value)


def parse_bool(value: str, *, field: str, row_id: str) -> bool:
    lowered = value.strip().lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    raise SystemExit(f"Invalid boolean {field}={value!r} in {row_id}")


def load_archive(out: Path, manifest: dict) -> ArchiveData:
    counts = manifest.get("counts", {})
    users_rows = read_csv(out / "data" / "users.csv")
    reports = read_csv(out / "data" / "reports.csv")
    ratings = read_csv(out / "data" / "report_ratings.csv")
    logs = read_csv(out / "data" / "approval_log.csv")

    for table, rows in (
        ("users", users_rows),
        ("reports", reports),
        ("report_ratings", ratings),
        ("approval_log", logs),
    ):
        if len(rows) != counts.get(table):
            raise SystemExit(
                f"Archive count mismatch for {table}: csv={len(rows)} "
                f"manifest={counts.get(table)}"
            )

    users = {row["id"]: row for row in users_rows}
    if len(users) != len(users_rows):
        raise SystemExit("Duplicate user id in archive users.csv")

    report_ids = {row["id"] for row in reports}
    if len(report_ids) != len(reports):
        raise SystemExit("Duplicate report id in archive reports.csv")
    if len({row["id"] for row in ratings}) != len(ratings):
        raise SystemExit("Duplicate rating id in archive report_ratings.csv")
    if len({row["id"] for row in logs}) != len(logs):
        raise SystemExit("Duplicate approval_log id in archive approval_log.csv")

    for row in reports:
        for field in ("submitted_by", "duty_warden_id"):
            if row[field] not in users:
                raise SystemExit(f"Report {row['id']} references unknown user {row[field]}")
        for field in ("reviewed_by", "flagged_by"):
            if row[field] and row[field] not in users:
                raise SystemExit(f"Report {row['id']} references unknown user {row[field]}")
    for row in ratings:
        if row["report_id"] not in report_ids:
            raise SystemExit(f"Rating {row['id']} references unknown report {row['report_id']}")
    for row in logs:
        if row["report_id"] not in report_ids:
            raise SystemExit(f"Approval log {row['id']} references unknown report {row['report_id']}")
        if row["user_id"] not in users:
            raise SystemExit(f"Approval log {row['id']} references unknown user {row['user_id']}")

    return ArchiveData(users=users, reports=reports, ratings=ratings, logs=logs)


def referenced_user_ids(data: ArchiveData) -> set[str]:
    referenced: set[str] = set()
    for row in data.reports:
        for field in REPORT_USER_FIELDS:
            if row[field]:
                referenced.add(row[field])
    for row in data.logs:
        referenced.add(row["user_id"])
    return referenced


async def table_counts(conn: asyncpg.Connection) -> dict[str, int]:
    return {
        table: await conn.fetchval(f'SELECT count(*) FROM "{table}"')
        for table in REQUIRED_TABLES
    }


async def has_archived_at(conn: asyncpg.Connection) -> bool:
    return bool(
        await conn.fetchval(
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = 'users'
                  AND column_name = 'archived_at'
            )
            """
        )
    )


def plan_users(
    data: ArchiveData,
    referenced: set[str],
    live_users: list[asyncpg.Record],
) -> tuple[dict[str, uuid.UUID], list[HistoricalUser]]:
    live_by_id = {str(row["id"]): row for row in live_users}
    live_by_email: dict[str, asyncpg.Record] = {}
    for row in live_users:
        key = str(row["email"]).strip().lower()
        if key in live_by_email:
            raise SystemExit(
                f"Live database has duplicate case-insensitive e-mail for user {row['id']}"
            )
        live_by_email[key] = row

    id_map: dict[str, uuid.UUID] = {}
    historical: list[HistoricalUser] = []

    for old_id in sorted(referenced):
        archived = data.users[old_id]
        email = archived["email"].strip().lower()

        same_id = live_by_id.get(old_id)
        if same_id is not None:
            if str(same_id["email"]).strip().lower() != email:
                raise SystemExit(
                    f"User id {old_id} exists live with a different e-mail; refusing."
                )
            id_map[old_id] = same_id["id"]
            continue

        existing = live_by_email.get(email)
        if existing is not None:
            if existing["archived_at"] is not None:
                raise SystemExit(
                    f"Archived e-mail already belongs to historical user {existing['id']}; refusing."
                )
            id_map[old_id] = existing["id"]
            continue

        if archived["role"] != "warden":
            raise SystemExit(
                f"Referenced archived user {old_id} has role {archived['role']!r}, "
                "not warden; refusing to guess a historical role."
            )

        created = parse_ts(archived["created_at"], field="created_at", row_id=old_id)
        updated = parse_ts(archived["updated_at"], field="updated_at", row_id=old_id)
        if created is None or updated is None:
            raise SystemExit(f"Archived user {old_id} is missing created_at/updated_at")

        id_map[old_id] = uuid.UUID(old_id)
        historical.append(
            HistoricalUser(
                id=uuid.UUID(old_id),
                email=email,
                name=archived["name"],
                hostel=archived["hostel"] or None,
                last_login_at=parse_ts(
                    archived["last_login_at"], field="last_login_at", row_id=old_id
                ),
                created_at=created,
                updated_at=updated,
            )
        )

    return id_map, historical


def remap_user(value: str, id_map: dict[str, uuid.UUID], row_id: str, field: str) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return id_map[value]
    except KeyError as exc:
        raise SystemExit(f"{row_id} has unmapped user {value!r} in {field}") from exc


def build_report_params(
    data: ArchiveData,
    id_map: dict[str, uuid.UUID],
) -> list[tuple]:
    rows: list[tuple] = []
    for row in data.reports:
        row_id = row["id"]
        submitted_by = remap_user(row["submitted_by"], id_map, row_id, "submitted_by")
        duty_warden_id = remap_user(row["duty_warden_id"], id_map, row_id, "duty_warden_id")
        if submitted_by is None or duty_warden_id is None:
            raise SystemExit(f"Report {row_id} is missing a required user link")
        security = row["kawalan_keselamatan"]
        created_at = parse_ts(row["created_at"], field="created_at", row_id=row_id)
        updated_at = parse_ts(row["updated_at"], field="updated_at", row_id=row_id)
        if created_at is None or updated_at is None:
            raise SystemExit(f"Report {row_id} is missing created_at/updated_at")

        rows.append(
            (
                uuid.UUID(row_id),
                parse_date(row["date"], field="date", row_id=row_id),
                row["hostel"],
                submitted_by,
                duty_warden_id,
                parse_bool(row["is_substitution"], field="is_substitution", row_id=row_id),
                parse_bool(row["is_late"], field="is_late", row_id=row_id),
                parse_time(row["inspection_time"], field="inspection_time", row_id=row_id),
                row["status"],
                parse_ts(row["submitted_at"], field="submitted_at", row_id=row_id),
                remap_user(row["reviewed_by"], id_map, row_id, "reviewed_by"),
                parse_ts(row["reviewed_at"], field="reviewed_at", row_id=row_id),
                remap_user(row["flagged_by"], id_map, row_id, "flagged_by"),
                parse_ts(row["flagged_at"], field="flagged_at", row_id=row_id),
                row["admin_note"],
                row["aduan_kerosakan"],
                row["murid_sakit"],
                int(security) if security != "" else None,
                row["catatan_tambahan"],
                created_at,
                updated_at,
            )
        )
    return rows


def build_rating_params(data: ArchiveData) -> list[tuple]:
    return [
        (
            uuid.UUID(row["id"]),
            uuid.UUID(row["report_id"]),
            row["section_id"],
            row["item_key"],
            row["rating"],
        )
        for row in data.ratings
    ]


def build_log_params(data: ArchiveData, id_map: dict[str, uuid.UUID]) -> list[tuple]:
    rows: list[tuple] = []
    for row in data.logs:
        row_id = row["id"]
        user_id = remap_user(row["user_id"], id_map, row_id, "user_id")
        if user_id is None:
            raise SystemExit(f"Approval log {row_id} is missing user_id")
        created_at = parse_ts(row["created_at"], field="created_at", row_id=row_id)
        if created_at is None:
            raise SystemExit(f"Approval log {row_id} is missing created_at")
        rows.append(
            (
                uuid.UUID(row_id),
                uuid.UUID(row["report_id"]),
                user_id,
                row["action"],
                row["note"] or None,
                created_at,
            )
        )
    return rows


async def restore(
    target: DbTarget,
    out: Path,
    manifest: dict,
    data: ArchiveData,
    *,
    execute: bool,
    confirm_host: str | None,
) -> None:
    if target.host != manifest.get("source", {}).get("host"):
        raise SystemExit(
            "Refusing: target host does not match the archive manifest.\n"
            f"  target:   {target.host}\n"
            f"  archived: {manifest.get('source', {}).get('host')}"
        )
    if execute and confirm_host != target.host:
        raise SystemExit(
            "Refusing: --execute requires --confirm-host with the exact target host.\n"
            f"  expected: {target.host}"
        )

    referenced = referenced_user_ids(data)
    conn = await asyncpg.connect(**target.dsn_kwargs())
    try:
        if not await has_archived_at(conn):
            raise SystemExit(
                "Refusing: users.archived_at is missing. Run `alembic upgrade head` first."
            )

        before = await table_counts(conn)
        live_users = await conn.fetch(
            "SELECT id, email, name, archived_at FROM users ORDER BY created_at"
        )
        id_map, historical_users = plan_users(data, referenced, live_users)
        reused = {
            old_id: target_id
            for old_id, target_id in id_map.items()
            if old_id != str(target_id)
        }

        report_params = build_report_params(data, id_map)
        rating_params = build_rating_params(data)
        log_params = build_log_params(data, id_map)

        existing_reports = await conn.fetch("SELECT id, date, hostel FROM reports")
        existing_report_ids = {row["id"] for row in existing_reports}
        archive_report_ids = {uuid.UUID(row["id"]) for row in data.reports}
        overlapping_ids = existing_report_ids & archive_report_ids
        existing_slots = {(row["date"], row["hostel"]) for row in existing_reports}
        archive_slots = {(date.fromisoformat(row["date"]), row["hostel"]) for row in data.reports}
        overlapping_slots = existing_slots & archive_slots

        archive_rating_ids = {uuid.UUID(row["id"]) for row in data.ratings}
        existing_rating_ids = {
            row["id"]
            for row in await conn.fetch(
                "SELECT id FROM report_ratings WHERE id = ANY($1::uuid[])",
                list(archive_rating_ids),
            )
        }
        archive_log_ids = {uuid.UUID(row["id"]) for row in data.logs}
        existing_log_ids = {
            row["id"]
            for row in await conn.fetch(
                "SELECT id FROM approval_log WHERE id = ANY($1::uuid[])",
                list(archive_log_ids),
            )
        }

        status_counts = Counter(row["status"] for row in data.reports)

        print()
        print(f"Target:  {target.public()}")
        print(f"Archive: {out}  (verified {manifest.get('verified_at')})")
        print()
        print("Before:")
        for table in REQUIRED_TABLES:
            print(f"  {table:<24} {before[table]:>6}")
        print()
        print("Users:")
        print(f"  historical rows to insert: {len(historical_users)}")
        for user in historical_users:
            print(f"    - {user.name} ({user.id})")
        print(f"  archived users remapped to live rows: {len(reused)}")
        for old_id, new_id in reused.items():
            print(f"    - {old_id} -> {new_id}")
        print()
        print("Planned inserts:")
        print(f"  reports          {len(report_params):>6}   {dict(sorted(status_counts.items()))}")
        print(f"  report_ratings   {len(rating_params):>6}")
        print(f"  approval_log     {len(log_params):>6}")
        print("  not restored: roster, roster_cycles, roster_cycle_entries, roster_defaults, unreferenced users")
        print()

        conflicts: list[str] = []
        if overlapping_ids:
            conflicts.append(f"report ids already present ({len(overlapping_ids)})")
        if overlapping_slots:
            conflicts.append(f"report date/hostel slots already present ({len(overlapping_slots)})")
        if existing_rating_ids:
            conflicts.append(f"rating ids already present ({len(existing_rating_ids)})")
        if existing_log_ids:
            conflicts.append(f"approval_log ids already present ({len(existing_log_ids)})")
        if conflicts:
            raise SystemExit("Refusing: " + "; ".join(conflicts))

        if not execute:
            print("DRY RUN -- nothing changed.")
            print(
                "To execute: uv run scripts/restore_reports.py --execute "
                f"--confirm-host {target.host}"
            )
            return

        now = datetime.now(timezone.utc)
        async with conn.transaction():
            if historical_users:
                await conn.executemany(
                    """
                    INSERT INTO users (
                        id, zitadel_sub, email, name, roles, role, is_admin,
                        email_verified, hostel, status, last_login_at,
                        archived_at, created_at, updated_at
                    )
                    VALUES (
                        $1, NULL, $2, $3, '[]'::jsonb, 'warden', false,
                        NULL, $4, 'revoked', $5, $6, $7, $8
                    )
                    """,
                    [
                        (
                            user.id,
                            user.email,
                            user.name,
                            user.hostel,
                            user.last_login_at,
                            now,
                            user.created_at,
                            user.updated_at,
                        )
                        for user in historical_users
                    ],
                )

            await conn.executemany(
                f"""
                INSERT INTO reports ({", ".join(REPORT_COLUMNS)})
                VALUES ({", ".join(f"${index}" for index in range(1, len(REPORT_COLUMNS) + 1))})
                """,
                report_params,
            )
            await conn.executemany(
                """
                INSERT INTO report_ratings (id, report_id, section_id, item_key, rating)
                VALUES ($1, $2, $3, $4, $5)
                """,
                rating_params,
            )
            await conn.executemany(
                """
                INSERT INTO approval_log (id, report_id, user_id, action, note, created_at)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                log_params,
            )

            after = await table_counts(conn)
            expected = {
                "users": before["users"] + len(historical_users),
                "reports": before["reports"] + len(report_params),
                "report_ratings": before["report_ratings"] + len(rating_params),
                "approval_log": before["approval_log"] + len(log_params),
            }
            if after != expected:
                raise RuntimeError(f"Post-insert count mismatch: {after} != {expected}")

            unresolved_reports = await conn.fetchval(
                """
                SELECT count(*)
                FROM reports r
                LEFT JOIN users s ON s.id = r.submitted_by
                LEFT JOIN users d ON d.id = r.duty_warden_id
                LEFT JOIN users rv ON rv.id = r.reviewed_by
                LEFT JOIN users fg ON fg.id = r.flagged_by
                WHERE s.id IS NULL OR d.id IS NULL
                   OR (r.reviewed_by IS NOT NULL AND rv.id IS NULL)
                   OR (r.flagged_by IS NOT NULL AND fg.id IS NULL)
                """
            )
            unresolved_logs = await conn.fetchval(
                """
                SELECT count(*)
                FROM approval_log a
                LEFT JOIN users u ON u.id = a.user_id
                WHERE u.id IS NULL
                """
            )
            if unresolved_reports or unresolved_logs:
                raise RuntimeError(
                    f"Unresolved user links: reports={unresolved_reports} logs={unresolved_logs}"
                )

            db_statuses = {
                row["status"]: row["count"]
                for row in await conn.fetch(
                    "SELECT status, count(*)::int AS count FROM reports GROUP BY status"
                )
            }
            for status, count in status_counts.items():
                if db_statuses.get(status) != count:
                    raise RuntimeError(
                        f"Status count mismatch for {status}: {db_statuses.get(status)} != {count}"
                    )

        for table in ("reports", "report_ratings", "approval_log"):
            await conn.execute(f'ANALYZE "{table}"')

        after = await table_counts(conn)
        log = {
            "restored_at": iso_now(),
            "source": {
                "archive": str(out),
                "manifest_exported_at": manifest.get("exported_at"),
                "manifest_verified_at": manifest.get("verified_at"),
            },
            "target": {
                "host": target.host,
                "database": target.database,
            },
            "before": before,
            "restored": {
                "reports": len(report_params),
                "report_ratings": len(rating_params),
                "approval_log": len(log_params),
                "historical_users": len(historical_users),
                "remapped_users": len(reused),
            },
            "status_counts": dict(sorted(status_counts.items())),
            "after": after,
        }
        write_json(out / "_restore_log.json", log)

        print("After:")
        for table in REQUIRED_TABLES:
            print(f"  {table:<24} {after[table]:>6}")
        print()
        print(
            f"Restored {len(report_params)} reports, {len(rating_params)} ratings, "
            f"{len(log_params)} approval-log rows."
        )
        print(f"Log: {out / '_restore_log.json'}")
    finally:
        await conn.close()


def main() -> None:
    enable_utf8_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-key", default="DATABASE_URL")
    parser.add_argument("--out", default=None)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--confirm-host", default=None)
    args = parser.parse_args()

    out = archive_out(args.out)
    manifest = require_verified(out)
    data = load_archive(out, manifest)
    target = current_target(args.env_key)

    asyncio.run(
        restore(
            target,
            out,
            manifest,
            data,
            execute=args.execute,
            confirm_host=args.confirm_host,
        )
    )


if __name__ == "__main__":
    main()
