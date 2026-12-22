import httpx
import pytest

from app.services.iam import IamClient, IamError

BASE = "https://iam.example/api/delegated"


async def test_me_sends_bearer_token() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/delegated/me"
        assert request.headers["authorization"] == "Bearer user-token"
        return httpx.Response(
            200,
            json={
                "userId": "u1",
                "roles": ["ketua_warden"],
                "canAssign": ["warden"],
                "canRevoke": ["warden"],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await IamClient(BASE, http).me("user-token")
    assert result["canAssign"] == ["warden"]


async def test_search_users_passes_query_and_pagination() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/delegated/users"
        assert request.url.params["q"] == "aisyah"
        assert request.url.params["offset"] == "10"
        assert request.url.params["limit"] == "5"
        return httpx.Response(200, json={"users": [], "total": 0})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await IamClient(BASE, http).search_users(
            "user-token",
            query="aisyah",
            offset=10,
            limit=5,
        )
    assert result["total"] == 0


async def test_assign_and_revoke_use_additive_endpoints() -> None:
    calls: list[tuple[str, str]] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        return httpx.Response(
            200,
            json={"roles": ["guru_biasa", "warden"], "changed": True},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = IamClient(BASE, http)
        await client.assign("user-token", "user-1", "warden")
        await client.revoke("user-token", "user-1", "warden")

    assert calls == [
        ("POST", "/api/delegated/users/user-1/roles/warden"),
        ("DELETE", "/api/delegated/users/user-1/roles/warden"),
    ]


async def test_iam_error_keeps_the_malay_sentence() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={"error": "Aplikasi ini tidak dibenarkan mengurus jawatan."},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(IamError) as exc:
            await IamClient(BASE, http).assign("user-token", "user-1", "warden")

    assert exc.value.status == 403
    assert "tidak dibenarkan" in exc.value.message


async def test_transport_failure_maps_to_502() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(IamError) as exc:
            await IamClient(BASE, http).me("user-token")

    assert exc.value.status == 502
