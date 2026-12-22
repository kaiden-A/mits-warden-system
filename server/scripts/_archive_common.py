"""Shared helpers for the 2026 archive / clean scripts.

These scripts intentionally do not import ``app.config``: loading the FastAPI
settings would validate the *application* environment and could pick up the
wrong database. Everything here reads ``server/.env`` explicitly and only ever
prints host / database / user -- never the password.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER_DIR = REPO_ROOT / "server"
ENV_FILE = SERVER_DIR / ".env"
DEFAULT_ARCHIVE = REPO_ROOT / "report-2026"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def enable_utf8_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass


@dataclass(frozen=True)
class DbTarget:
    key: str
    host: str
    port: int
    user: str
    password: str
    database: str

    @property
    def direct_host(self) -> str:
        """Neon's pooled endpoint cannot serve pg_dump reliably."""
        return self.host.replace("-pooler", "")

    def public(self) -> str:
        return f"{self.host}/{self.database} (user {self.user})"

    def dsn_kwargs(self) -> dict:
        return {
            "host": self.host,
            "port": self.port,
            "user": self.user,
            "password": self.password,
            "database": self.database,
            "ssl": "require",
        }


def load_env() -> dict[str, str]:
    if not ENV_FILE.exists():
        raise SystemExit(f"Missing env file: {ENV_FILE}")
    return {key: (value or "") for key, value in dotenv_values(ENV_FILE).items()}


def _parse_url(raw: str) -> tuple[str, int, str, str, str]:
    cleaned = raw.strip().strip('"').strip("'")
    if cleaned.startswith("postgresql+asyncpg://"):
        cleaned = cleaned.replace("postgresql+asyncpg://", "postgresql://", 1)
    parsed = urlparse(cleaned)
    if not parsed.hostname or not parsed.path or not parsed.username:
        raise SystemExit("Invalid database URL in .env (need host, user, database).")
    return (
        parsed.hostname,
        parsed.port or 5432,
        unquote(parsed.username),
        unquote(parsed.password or ""),
        parsed.path.lstrip("/"),
    )


def resolve_target(env_key: str = "DATABASE_URL_REAL", allow_same: bool = False) -> DbTarget:
    env = load_env()
    raw = env.get(env_key, "").strip()
    if not raw:
        raise SystemExit(f"{env_key} is empty in {ENV_FILE}")

    host, port, user, password, database = _parse_url(raw)

    if host.lower() in LOCAL_HOSTS:
        raise SystemExit(f"Refusing to run against a local database ({host}).")

    target = DbTarget(env_key, host, port, user, password, database)

    other_raw = env.get("DATABASE_URL", "").strip()
    if other_raw and not allow_same:
        other_host, _, _, _, other_db = _parse_url(other_raw)
        if other_host == host and other_db == database:
            raise SystemExit(
                f"Refusing: {env_key} points at the same database as DATABASE_URL "
                f"({host}/{database}).\n"
                "If this is intentional, pass --allow-same."
            )

    print(f"target: {env_key} -> {target.public()}")
    return target


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def git_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout.strip()
    except Exception:
        return ""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_entry(path: Path, base: Path) -> dict:
    return {
        "path": path.relative_to(base).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )


def guard_new_archive(out: Path) -> None:
    if not out.exists():
        return
    existing = [p for p in out.rglob("*") if p.is_file()]
    if existing:
        raise SystemExit(
            f"Refusing to overwrite existing archive data in {out}.\n"
            "Choose a fresh folder with --out, or move the old archive away first."
        )


def load_manifest(out: Path) -> dict:
    manifest_path = out / "_manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"Missing manifest: {manifest_path}")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def require_verified(out: Path) -> dict:
    manifest = load_manifest(out)
    if manifest.get("verified") is not True:
        raise SystemExit(
            "Refusing: the archive has not passed verification.\n"
            "Run scripts/verify_archive.py first and fix any failures."
        )
    return manifest


def archive_out(raw: str | None) -> Path:
    return Path(raw).resolve() if raw else DEFAULT_ARCHIVE


def print_header(title: str) -> None:
    print()
    print(title)
    print("=" * len(title))
