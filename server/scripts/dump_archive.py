"""Create a restorable pg_dump of the production database.

Writes into the archive folder:

    dump/neondb-<timestamp>.dump   custom-format dump (pg_restore)
    dump/schema.sql                schema only (readable / portable)
    dump/restore-list.txt          pg_restore --list output
    dump/dump_index.json           hashes + provenance

Uses Docker so no local PostgreSQL client is needed. Runs against the direct
Neon host (pg_dump is not reliable through the pooler).

Usage:
    uv run scripts/dump_archive.py
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _archive_common import (  # noqa: E402
    DbTarget,
    archive_out,
    enable_utf8_stdout,
    file_entry,
    iso_now,
    resolve_target,
    write_json,
)

IMAGE = "postgres:18"
EXPECTED_TABLES = {
    "users",
    "roster",
    "roster_cycles",
    "roster_cycle_entries",
    "roster_defaults",
    "reports",
    "report_ratings",
    "approval_log",
}


def run(command: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    print("  $ " + " ".join(part if "PGPASSWORD" not in part else "PGPASSWORD=***" for part in command))
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout)


def docker_ready() -> bool:
    try:
        result = run(["docker", "info"], timeout=30)
    except FileNotFoundError:
        print("Docker was not found on PATH.")
        return False
    except subprocess.TimeoutExpired:
        print("Docker did not respond (is Docker Desktop running?).")
        return False
    if result.returncode != 0:
        print("Docker is not ready:")
        print(result.stderr.strip()[:800])
        return False
    return True


def dump(target: DbTarget, out: Path) -> None:
    dump_dir = out / "dump"
    dump_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dump_name = f"neondb-{stamp}.dump"
    mount = f"{out.resolve()}:/out"

    base = [
        "docker",
        "run",
        "--rm",
        "-v",
        mount,
        "-e",
        f"PGPASSWORD={target.password}",
        IMAGE,
    ]
    connection = [
        "-h",
        target.direct_host,
        "-p",
        str(target.port),
        "-U",
        target.user,
        "-d",
        target.database,
    ]

    print()
    print(f"Dumping {target.direct_host}/{target.database} ({target.user})")
    print("  image:", IMAGE)

    result = run(
        base
        + [
            "pg_dump",
            *connection,
            "--format=custom",
            "--no-owner",
            "--no-privileges",
            f"--file=/out/dump/{dump_name}",
        ]
    )
    if result.returncode != 0:
        print("pg_dump failed:")
        print(result.stderr.strip()[:2000])
        raise SystemExit(1)

    print("  custom dump written")

    result = run(
        base
        + [
            "pg_dump",
            *connection,
            "--schema-only",
            "--no-owner",
            "--no-privileges",
            "--file=/out/dump/schema.sql",
        ]
    )
    if result.returncode != 0:
        print("schema dump failed:")
        print(result.stderr.strip()[:2000])
        raise SystemExit(1)
    print("  schema written")

    result = run(base + ["pg_restore", "--list", f"/out/dump/{dump_name}"], timeout=120)
    if result.returncode != 0:
        print("pg_restore --list failed:")
        print(result.stderr.strip()[:2000])
        raise SystemExit(1)

    listing = result.stdout
    (dump_dir / "restore-list.txt").write_text(listing, encoding="utf-8")

    found = {
        table
        for table in EXPECTED_TABLES
        if f"TABLE public {table} " in listing or f"TABLE public {table}\n" in listing
    }
    missing = EXPECTED_TABLES - found
    if missing:
        print("WARNING: restore list is missing tables:", ", ".join(sorted(missing)))

    dump_path = dump_dir / dump_name
    files = [
        file_entry(dump_path, out),
        file_entry(dump_dir / "schema.sql", out),
        file_entry(dump_dir / "restore-list.txt", out),
    ]

    index = {
        "created_at": iso_now(),
        "source": {
            "host": target.direct_host,
            "pooled_host": target.host,
            "database": target.database,
            "user": target.user,
        },
        "image": IMAGE,
        "dump": dump_name,
        "files": files,
        "tables_found": sorted(found),
        "tables_missing": sorted(missing),
        "pg_restore_list_ok": True,
    }
    write_json(dump_dir / "dump_index.json", index)

    print()
    print(f"Dump:      {dump_path}")
    print(f"Size:      {dump_path.stat().st_size:,} bytes")
    print(f"Tables:    {len(found)}/{len(EXPECTED_TABLES)} found in restore list")
    print("Next:      render the PDFs (client/scripts/render_report_pdfs.ts)")


def main() -> None:
    enable_utf8_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-key", default="DATABASE_URL_REAL")
    parser.add_argument("--out", default=None)
    parser.add_argument("--allow-same", action="store_true")
    args = parser.parse_args()

    out = archive_out(args.out)
    if not (out / "_manifest.json").exists():
        raise SystemExit(f"Run export_archive.py first; no manifest in {out}")

    target = resolve_target(args.env_key, allow_same=args.allow_same)

    if not docker_ready():
        raise SystemExit(1)

    dump(target, out)


if __name__ == "__main__":
    main()
