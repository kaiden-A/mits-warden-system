import os

import httpx
import pytest
from sqlalchemy import delete, select

from app.config import settings
from app.database import get_session_maker
from app.dependencies import get_iam
from app.main import app
from app.models import Session, User
from app.services import auth_service

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="Set RUN_DB_TESTS=1 to run database-backed auth flow tests.",
)

KETUA_SUB = "iam-flow-ketua-sub"
KETUA_EMAIL = "codex-iam-ketua@example.com"
TARGET_SUB = "iam-flow-target-sub"
TARGET_EMAIL = "codex-iam-target@example.com"


class FakeIam:
    async def me(self, token):
        assert token == "fake-access-token"
        return {
            "userId": KETUA_SUB,
            "displayName": "Ketua Test",
            "email": KETUA_EMAIL,
            "roles": ["guru_biasa", "ketua_warden", "warden"],
            "canAssign": ["warden"],
            "canRevoke": ["warden"],
        }

    async def assign(self, token, user_id, role):
        assert token == "fake-access-token"
        assert user_id == TARGET_SUB
        assert role == "warden"
        return {
            "userId": user_id,
            "displayName": "Target Warden",
            "role": role,
            "assigned": True,
            "changed": True,
            "roles": ["guru_biasa", "warden"],
        }

    async def revoke(self, token, user_id, role):
        assert token == "fake-access-token"
        assert user_id == TARGET_SUB
        assert role == "warden"
        return {
            "userId": user_id,
            "displayName": "Target Warden",
            "role": role,
            "assigned": False,
            "changed": True,
            "roles": ["guru_biasa"],
        }

    async def search_users(self, token, *, query, offset=0, limit=25):
        return {
            "users": [
                {
                    "id": TARGET_SUB,
                    "displayName": "Target Warden",
                    "email": TARGET_EMAIL,
                    "state": "USER_STATE_ACTIVE",
                    "roles": ["guru_biasa"],
                }
            ],
            "total": 1,
            "offset": offset,
            "limit": limit,
        }


async def _cleanup() -> None:
    async with get_session_maker()() as db:
        for sub in (KETUA_SUB, TARGET_SUB):
            user = await db.scalar(select(User).where(User.zitadel_sub == sub))
            if user is not None:
                await db.execute(delete(Session).where(Session.user_id == user.id))
                await db.delete(user)
        await db.commit()


async def test_add_and_remove_warden_through_the_delegated_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "EMAIL_ENABLED", False)
    app.dependency_overrides[get_iam] = lambda: FakeIam()

    token: str | None = None
    target_id: str | None = None
    try:
        async with get_session_maker()() as db:
            ketua = await db.scalar(select(User).where(User.zitadel_sub == KETUA_SUB))
            if ketua is None:
                ketua = User(
                    zitadel_sub=KETUA_SUB,
                    email=KETUA_EMAIL,
                    name="Ketua Test",
                    roles=["guru_biasa", "ketua_warden", "warden"],
                    role="warden",
                    is_admin=True,
                    hostel="Asrama Putera",
                    status="active",
                )
                db.add(ketua)
                await db.commit()
                await db.refresh(ketua)
            token = await auth_service.create_session(
                db,
                ketua,
                settings=settings,
                tokens={"access_token": "fake-access-token", "expires_in": 3600},
            )

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            follow_redirects=False,
        ) as client:
            client.cookies.set(settings.SESSION_COOKIE_NAME, token)

            me = await client.get("/api/auth/me")
            assert me.status_code == 200
            assert me.json()["can_assign"] == ["warden"]

            created = await client.post(
                "/api/wardens",
                json={
                    "user_id": TARGET_SUB,
                    "name": "Target Warden",
                    "email": TARGET_EMAIL,
                    "state": "USER_STATE_ACTIVE",
                    "hostel": "Asrama Puteri",
                },
            )
            assert created.status_code == 201, created.text
            target_id = created.json()["id"]
            assert created.json()["is_warden"] is True
            assert created.json()["hostel"] == "Asrama Puteri"

            revoked = await client.patch(
                f"/api/wardens/{target_id}/status",
                json={"status": "revoked"},
            )
            assert revoked.status_code == 200, revoked.text
            assert revoked.json()["status"] == "revoked"

            reinstate = await client.patch(
                f"/api/wardens/{target_id}/status",
                json={"status": "active"},
            )
            assert reinstate.status_code == 200, reinstate.text
            assert reinstate.json()["status"] == "active"
    finally:
        app.dependency_overrides.clear()
        await _cleanup()
