"""Async client for the MITS IAM delegated role API.

The warden app never holds a Zitadel management token. Every call carries the
signed-in user's own access token; IAM resolves the calling app from the
token's ``azp`` claim and performs one additive role change at a time.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx


class IamError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class IamClient:
    def __init__(self, base_url: str, http: httpx.AsyncClient) -> None:
        self.base_url = base_url.rstrip("/")
        self.http = http

    async def _request(
        self,
        method: str,
        path: str,
        token: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.base_url:
            raise IamError(503, "Pengurusan warden belum dikonfigurasikan.")
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        try:
            response = await self.http.request(
                method,
                f"{self.base_url}{path}",
                headers=headers,
                params=params,
            )
        except httpx.HTTPError as exc:
            raise IamError(502, "MITS IAM tidak dapat dihubungi. Cuba lagi.") from exc

        if 200 <= response.status_code < 300:
            if not response.content:
                return {}
            try:
                return dict(response.json())
            except ValueError:
                return {}

        message = ""
        try:
            body = response.json()
            message = str(body.get("error") or body.get("detail") or "")
        except ValueError:
            message = ""
        if not message:
            message = "Permintaan kepada MITS IAM tidak berjaya."
        raise IamError(response.status_code, message)

    async def me(self, token: str) -> dict[str, Any]:
        return await self._request("GET", "/me", token)

    async def search_users(
        self,
        token: str,
        *,
        query: str,
        offset: int = 0,
        limit: int = 25,
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            "/users",
            token,
            params={"q": query, "offset": offset, "limit": limit},
        )

    async def assign(self, token: str, user_id: str, role: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/users/{quote(user_id, safe='')}/roles/{quote(role, safe='')}",
            token,
        )

    async def revoke(self, token: str, user_id: str, role: str) -> dict[str, Any]:
        return await self._request(
            "DELETE",
            f"/users/{quote(user_id, safe='')}/roles/{quote(role, safe='')}",
            token,
        )
