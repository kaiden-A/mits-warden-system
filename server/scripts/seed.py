"""Create local demo rows for UI development.

Real users come from MITS Account / Zitadel. These demo rows have no
``zitadel_sub``; they only make the local admin/warden screens render with
data. A later real login with the same email adopts the row.

Usage:
    uv run scripts/seed.py --name "Name" --email "email@example.com" --roles warden --hostel "Asrama Putera"
    uv run scripts/seed.py --wardens
"""

import argparse
import asyncio

from sqlalchemy import select

from app.config import settings
from app.database import get_session_maker
from app.models import User
from app.services.auth_service import role_projection

DEMO_WARDENS = [
    ("Ahmad Fauzi", "warden.putera1@example.com", "Asrama Putera"),
    ("Muhammad Faiz", "warden.putera2@example.com", "Asrama Putera"),
    ("Ridzuan Hakim", "warden.putera3@example.com", "Asrama Putera"),
    ("Nurul Aisyah", "warden.puteri1@example.com", "Asrama Puteri"),
    ("Siti Maisarah", "warden.puteri2@example.com", "Asrama Puteri"),
    ("Aina Balqis", "warden.puteri3@example.com", "Asrama Puteri"),
]


async def _create(
    *,
    name: str,
    email: str,
    roles: list[str],
    hostel: str | None,
) -> None:
    email = email.strip().lower()
    role, is_admin, _ = role_projection(roles, settings)
    async_session = get_session_maker()
    async with async_session() as db:
        existing = await db.scalar(select(User).where(User.email == email))
        if existing is not None:
            print(f"User '{email}' already exists. Skipping.")
            return
        db.add(
            User(
                zitadel_sub=None,
                email=email,
                name=name,
                roles=sorted(set(roles)),
                role=role,
                is_admin=is_admin,
                hostel=hostel,
                status="active",
            )
        )
        await db.commit()
        print(f"Created demo user: {name} <{email}> ({', '.join(roles)})")


async def seed_wardens() -> None:
    for name, email, hostel in DEMO_WARDENS:
        await _create(
            name=name,
            email=email,
            roles=["guru_biasa", "warden"],
            hostel=hostel,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed local demo users")
    parser.add_argument("--name", help="Full name")
    parser.add_argument("--email", help="Email address")
    parser.add_argument("--roles", default="warden", help="Comma-separated roles")
    parser.add_argument("--hostel", choices=["Asrama Putera", "Asrama Puteri"])
    parser.add_argument("--wardens", action="store_true", help="Seed demo wardens")
    args = parser.parse_args()

    if args.wardens:
        asyncio.run(seed_wardens())
    if args.name and args.email:
        roles = [role.strip() for role in args.roles.split(",") if role.strip()]
        asyncio.run(
            _create(
                name=args.name,
                email=args.email,
                roles=roles,
                hostel=args.hostel,
            )
        )
