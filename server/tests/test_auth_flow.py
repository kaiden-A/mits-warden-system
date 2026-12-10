import os
import time

import httpx
import pytest
from sqlalchemy import delete, select

from app.config import settings
from app.database import get_session_maker
from app.dependencies import get_iam, get_zitadel
from app.main import app
from app.models import Session, User
from app.services import security

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1",
    reason="Set RUN_DB_TESTS=1 to run database-backed auth flow tests.",
)

SUB = "auth-flow-test-sub"
EMAIL = "codex-auth-flow@example.com"


class FakeZitadel:
    claims: dict

    async def exchange_code(self, *, code, code_verifier, redirect_uri):
        assert code == "code-1"
        assert code_verifier == "verifier-1"
        return {
            "id_token": "fake-id-token",
            "access_token": "fake-access-token",
            "refresh_token": "fake-refresh-token",
            "expires_in": 3600,
            "scope": "openid profile email",
        }

    async def verify_id_token(self, id_token, *, nonce):
        assert id_token == "fake-id-token"
        assert nonce == "nonce-1"
        return self.claims

    async def verify_access_token(self, access_token):
        return self.claims

    async def end_session_url(self, *, post_logout_redirect_uri=None):
        return "https://idp.example/logout"


class FakeIam:
    async def me(self, token):
        assert token == "fake-access-token"
        return {
            "userId": SUB,
            "displayName": "Auth Flow Test",
            "email": EMAIL,
            "roles": ["guru_biasa", "warden"],
            "canAssign": [],
            "canRevoke": [],
        }


async def _cleanup() -> None:
    async with get_session_maker()() as db:
        user = await db.scalar(select(User).where(User.zitadel_sub == SUB))
        if user is not None:
            await db.execute(delete(Session).where(Session.user_id == user.id))
            await db.delete(user)
            await db.commit()


async def test_callback_creates_a_session_and_me_reads_it() -> None:
    fake_zitadel = FakeZitadel()
    fake_zitadel.claims = {
        "sub": SUB,
        "email": EMAIL,
        "email_verified": True,
        "name": "Auth Flow Test",
        "urn:zitadel:iam:org:project:roles": {"warden": {}},
        "urn:zitadel:iam:user:resourceowner:id": settings.ZITADEL_ORG_ID,
    }
    app.dependency_overrides[get_zitadel] = lambda: fake_zitadel
    app.dependency_overrides[get_iam] = lambda: FakeIam()

    payload = {
        "state": "state-1",
        "nonce": "nonce-1",
        "code_verifier": "verifier-1",
        "next": "/dashboard",
        "iat": int(time.time()),
    }
    oauth_cookie = security.sign_payload(payload, settings.APP_SECRET)

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
            follow_redirects=False,
        ) as client:
            client.cookies.set(security.OAUTH_COOKIE, oauth_cookie)
            response = await client.get(
                "/api/auth/callback?code=code-1&state=state-1"
            )
            assert response.status_code == 302
            assert response.headers["location"] == "/dashboard"
            assert settings.SESSION_COOKIE_NAME in client.cookies

            me = await client.get("/api/auth/me")
            assert me.status_code == 200
            body = me.json()
            assert body["email"] == EMAIL
            assert body["is_warden"] is True
            assert body["is_admin"] is False
            assert body["iam_ready"] is True

            wardens = await client.get("/api/wardens")
            assert wardens.status_code == 403
    finally:
        app.dependency_overrides.clear()
        await _cleanup()
