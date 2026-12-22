"""Restore the archive dump into a throwaway Postgres container and compare.

This is the check that turns "we have a .dump file" into "the .dump restores".
Nothing touches Neon: it runs in a temporary Docker container that is removed
afterwards.

Usage:
    uv run scripts/test_restore.py
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _archive_common import (  # noqa: E402
    archive_out,
    enable_utf8_stdout,
    iso_now,
    write_json,
)

IMAGE = "postgres:18"
CONTAINER = "mits-archive-restore-test"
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


def run(command: list[str], timeout: int = 300, check: bool = True) -> subprocess.CompletedProcess:
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if check and result.returncode != 0:
        print("command failed:", " ".join(command))
        print(result.stdout[-2000:])
        print(result.stderr[-2000:])
        raise SystemExit(1)
    return result


def remove_container() -> None:
    subprocess.run(
        ["docker", "rm", "-f", CONTAINER],
        capture_output=True,
        text=True,
        timeout=60,
    )


def main() -> None:
    enable_utf8_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    out = archive_out(args.out)
    manifest = json.loads((out / "_manifest.json").read_text(encoding="utf-8"))
    dump_index = json.loads((out / "dump" / "dump_index.json").read_text(encoding="utf-8"))
    dump_name = dump_index["dump"]

    remove_container()
    print(f"starting {IMAGE} as {CONTAINER}...")
    run(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--name",
            CONTAINER,
            "-e",
            "POSTGRES_PASSWORD=test",
            "-e",
            "POSTGRES_DB=restore",
            "-v",
            f"{out.resolve()}:/out",
            IMAGE,
        ]
    )

    try:
        ready = False
        for _ in range(60):
            result = run(
                ["docker", "exec", CONTAINER, "pg_isready", "-U", "postgres", "-d", "restore"],
                timeout=30,
                check=False,
            )
            if result.returncode == 0:
                ready = True
                break
            time.sleep(1)
        if not ready:
            raise SystemExit("restore container never became ready")

        print("restoring dump...")
        run(
            [
                "docker",
                "exec",
                CONTAINER,
                "pg_restore",
                "-U",
                "postgres",
                "-d",
                "restore",
                "--no-owner",
                "--no-privileges",
                "--exit-on-error",
                f"/out/dump/{dump_name}",
            ],
            timeout=600,
        )

        counts = {}
        for table in TABLES:
            result = run(
                [
                    "docker",
                    "exec",
                    CONTAINER,
                    "psql",
                    "-U",
                    "postgres",
                    "-d",
                    "restore",
                    "-t",
                    "-A",
                    "-c",
                    f'SELECT count(*) FROM "{table}"',
                ]
            )
            counts[table] = int(result.stdout.strip())

        expected = manifest["counts"]
        mismatches = {
            table: {"expected": expected[table], "restored": counts[table]}
            for table in TABLES
            if expected[table] != counts[table]
        }

        payload = {
            "tested_at": iso_now(),
            "dump": dump_name,
            "image": IMAGE,
            "counts": counts,
            "expected": expected,
            "counts_match": not mismatches,
            "mismatches": mismatches,
            "passed": not mismatches,
        }
        write_json(out / "dump" / "restore_test.json", payload)

        print()
        for table in TABLES:
            print(f"  {table:<24} {counts[table]:>6}")
        print()
        if mismatches:
            print("RESTORE TEST FAILED:", mismatches)
            raise SystemExit(1)
        print("RESTORE TEST PASSED: all 8 table counts match the manifest.")
    finally:
        remove_container()


if __name__ == "__main__":
    main()
