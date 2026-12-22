"""Verify the 2026 archive before anything is deleted.

Checks:
  - every table row count matches the live database
  - every report id in report_index.csv still exists (no new/changed rows)
  - every CSV row count matches the manifest
  - every PDF exists, has the recorded hash, opens, and contains its date/hostel
  - the custom dump lists all expected tables
  - renders three sample pages to PNG for a human look

Only when every check passes does it set ``verified: true`` in the manifest.

Usage:
    uv run --with pypdf --with pypdfium2 --with pillow \
        python scripts/verify_archive.py
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from pathlib import Path

import asyncpg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _archive_common import (  # noqa: E402
    archive_out,
    enable_utf8_stdout,
    iso_now,
    resolve_target,
    sha256_file,
    write_json,
)

EXPECTED_TABLES = [
    "users",
    "roster",
    "roster_cycles",
    "roster_cycle_entries",
    "roster_defaults",
    "reports",
    "report_ratings",
    "approval_log",
]


class Checks:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.items.append({"check": name, "ok": ok, "detail": detail})
        mark = "PASS" if ok else "FAIL"
        print(f"  [{mark}] {name}" + (f" -- {detail}" if detail else ""))

    @property
    def ok(self) -> bool:
        return all(item["ok"] for item in self.items)


def read_csv_rows(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


async def db_state(target) -> dict:
    conn = await asyncpg.connect(**target.dsn_kwargs())
    try:
        counts = {}
        for table in EXPECTED_TABLES:
            counts[table] = await conn.fetchval(f'SELECT count(*) FROM "{table}"')
        ids = [str(row["id"]) for row in await conn.fetch("SELECT id FROM reports ORDER BY id")]
        alembic = await conn.fetchval(
            "SELECT version_num FROM alembic_version"
        ) if await conn.fetchval(
            "SELECT to_regclass('public.alembic_version') IS NOT NULL"
        ) else None
        return {"counts": counts, "report_ids": ids, "alembic": alembic}
    finally:
        await conn.close()


def render_samples(out: Path, pdf_index: list[dict], manifest: dict) -> list[dict]:
    import pypdfium2 as pdfium

    samples_dir = out / "samples"
    samples_dir.mkdir(exist_ok=True)

    picks: list[dict] = []
    if pdf_index:
        picks.append(pdf_index[0])
        picks.append(pdf_index[len(pdf_index) // 2])
        flagged = next((item for item in pdf_index if item["status"] == "flagged"), None)
        picks.append(flagged or pdf_index[-1])

    seen: set[str] = set()
    written: list[dict] = []
    for item in picks:
        if item["report_id"] in seen:
            continue
        seen.add(item["report_id"])

        pdf_path = out / item["file"]
        document = pdfium.PdfDocument(str(pdf_path))
        try:
            page = document[0]
            bitmap = page.render(scale=2)
            image = bitmap.to_pil()
            name = f"{Path(item['file']).stem}.png"
            target = samples_dir / name
            image.save(target)
            written.append(
                {
                    "report": item["report_id"],
                    "date": item["date"],
                    "hostel": item["hostel"],
                    "status": item["status"],
                    "file": f"samples/{name}",
                }
            )
        finally:
            document.close()
    return written


async def verify(out: Path, env_key: str, make_samples: bool) -> int:
    manifest_path = out / "_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    # Never keep a previous "verified" flag if this run fails halfway.
    manifest["verified"] = False
    write_json(manifest_path, manifest)

    checks = Checks()
    target = resolve_target(env_key, allow_same=True)

    checks.add(
        "target matches manifest",
        target.host == manifest.get("source", {}).get("host"),
        f"{target.host} vs {manifest.get('source', {}).get('host')}",
    )

    state = await db_state(target)
    for table in EXPECTED_TABLES:
        expected = manifest["counts"].get(table)
        actual = state["counts"].get(table)
        checks.add(f"row count {table}", expected == actual, f"manifest={expected} db={actual}")

    checks.add(
        "alembic revision unchanged",
        state["alembic"] == manifest.get("source", {}).get("alembic_revision"),
        f"now={state['alembic']}",
    )

    index_rows = read_csv_rows(out / "data" / "report_index.csv")
    index_ids = {row["report_id"] for row in index_rows}
    checks.add(
        "report ids match database",
        index_ids == set(state["report_ids"]),
        f"index={len(index_ids)} db={len(state['report_ids'])}",
    )

    bundle = json.loads((out / "data" / "reports.json").read_text(encoding="utf-8"))
    checks.add(
        "reports.json count",
        bundle.get("count") == manifest["counts"]["reports"] == len(bundle.get("reports", [])),
        f"bundle={bundle.get('count')}",
    )

    table_files = {
        "users": "users.csv",
        "roster": "roster.csv",
        "roster_cycles": "roster_cycles.csv",
        "roster_cycle_entries": "roster_cycle_entries.csv",
        "roster_defaults": "roster_defaults.csv",
        "reports": "reports.csv",
        "report_ratings": "report_ratings.csv",
        "approval_log": "approval_log.csv",
    }
    for table, filename in table_files.items():
        rows = read_csv_rows(out / "data" / filename)
        checks.add(
            f"csv rows {filename}",
            len(rows) == manifest["counts"][table],
            f"csv={len(rows)} manifest={manifest['counts'][table]}",
        )

    for entry in manifest.get("files", []):
        path = out / entry["path"]
        checks.add(
            f"hash {entry['path']}",
            path.exists() and sha256_file(path) == entry["sha256"],
        )

    pdf_index_path = out / "data" / "pdf_index.json"
    if not pdf_index_path.exists():
        checks.add("pdf index present", False, "run render_report_pdfs.ts first")
        pdf_index = []
    else:
        pdf_index_doc = json.loads(pdf_index_path.read_text(encoding="utf-8"))
        pdf_index = pdf_index_doc.get("pdfs", [])
        checks.add(
            "pdf count",
            len(pdf_index) == manifest["counts"]["reports"] and not pdf_index_doc.get("partial"),
            f"pdfs={len(pdf_index)} reports={manifest['counts']['reports']}",
        )

    from pypdf import PdfReader

    pdf_errors: list[str] = []
    total_pages = 0
    for item in pdf_index:
        pdf_path = out / item["file"]
        name = Path(item["file"]).name
        if not pdf_path.exists():
            pdf_errors.append(f"{name}: missing")
            continue
        if pdf_path.stat().st_size != item["bytes"]:
            pdf_errors.append(f"{name}: size mismatch")
        if sha256_file(pdf_path) != item["sha256"]:
            pdf_errors.append(f"{name}: hash mismatch")
        try:
            reader = PdfReader(str(pdf_path))
            total_pages += len(reader.pages)
            if len(reader.pages) != item["pages"]:
                pdf_errors.append(f"{name}: page count mismatch")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            if item["date"] not in text or item["hostel"] not in text:
                pdf_errors.append(f"{name}: missing date/hostel text")
        except Exception as error:  # noqa: BLE001 - report the real PDF error
            pdf_errors.append(f"{name}: {str(error)[:120]}")

    checks.add(
        "pdfs verified",
        not pdf_errors and len(pdf_index) == manifest["counts"]["reports"],
        f"{len(pdf_index)} files, {total_pages} pages"
        + (f", {len(pdf_errors)} errors" if pdf_errors else ""),
    )
    for error in pdf_errors[:10]:
        print(f"        {error}")

    dump_index_path = out / "dump" / "dump_index.json"
    if not dump_index_path.exists():
        checks.add("dump index present", False, "run dump_archive.py first")
    else:
        dump_index = json.loads(dump_index_path.read_text(encoding="utf-8"))
        checks.add("pg_restore list ok", dump_index.get("pg_restore_list_ok") is True)
        checks.add(
            "dump tables complete",
            not dump_index.get("tables_missing"),
            f"missing={dump_index.get('tables_missing')}",
        )
        dump_errors = []
        for entry in dump_index.get("files", []):
            path = out / entry["path"]
            if not path.exists() or sha256_file(path) != entry["sha256"]:
                dump_errors.append(Path(entry["path"]).name)
        checks.add("dump files match", not dump_errors, ", ".join(dump_errors))
        listing = (out / "dump" / "restore-list.txt").read_text(encoding="utf-8")
        missing_tables = [
            table for table in EXPECTED_TABLES if f"TABLE public {table} " not in listing
        ]
        checks.add("dump has all tables", not missing_tables, ", ".join(missing_tables))

    restore_test_path = out / "dump" / "restore_test.json"
    if restore_test_path.exists():
        restore_test = json.loads(restore_test_path.read_text(encoding="utf-8"))
        checks.add(
            "dump restores with matching counts",
            restore_test.get("passed") is True and restore_test.get("counts_match") is True,
            f"tested_at={restore_test.get('tested_at')}",
        )
    else:
        checks.add("dump restores with matching counts", False, "run scripts/test_restore.py")

    samples = []
    if checks.ok and make_samples and pdf_index:
        samples = render_samples(out, pdf_index, manifest)
        checks.add("sample renders", len(samples) >= 1, f"{len(samples)} png")

    manifest["verified"] = checks.ok
    manifest["verified_at"] = iso_now() if checks.ok else None
    manifest["verification"] = {
        "checked_at": iso_now(),
        "passed": checks.ok,
        "checks": checks.items,
        "pdf_count": len(pdf_index),
        "samples": samples,
        "command": "uv run --with pypdf --with pypdfium2 --with pillow python scripts/verify_archive.py",
    }
    write_json(manifest_path, manifest)

    print()
    if checks.ok:
        print(f"VERIFIED: {len(checks.items)} checks passed.")
        print(f"Manifest: {manifest_path}")
        print("Next:     uv run scripts/clean_reports.py   (dry-run, then --execute)")
        return 0

    failed = [item for item in checks.items if not item["ok"]]
    print(f"NOT VERIFIED: {len(failed)} of {len(checks.items)} checks failed.")
    for item in failed:
        print(f"  - {item['check']}: {item['detail']}")
    return 1


def main() -> None:
    enable_utf8_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-key", default="DATABASE_URL_REAL")
    parser.add_argument("--out", default=None)
    parser.add_argument("--no-samples", action="store_true")
    args = parser.parse_args()

    out = archive_out(args.out)
    code = asyncio.run(verify(out, args.env_key, not args.no_samples))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
