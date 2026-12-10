"""Async Zitadel OIDC client for the warden app.

The app is a public PKCE client. The code exchange happens on the server, so
the verifier never leaves the process. The app never holds a Zitadel
management token; only the user's own access token is kept, encrypted, for the
MITS IAM delegated API.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

SCOPE = "openid profile email offline_access"
ROLE_CLAIM = "urn:zitadel:iam:org:project:roles"
ORG_ROLE_CLAIM = "urn:zitadel:iam:org:roles"
CLOCK_SKEW_SECONDS = 60
CACHE_SECONDS = 3600

_discovery_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_jwks_cache: dict[str, tuple[float, dict[str, Any]]] = {}


class ZitadelError(RuntimeError):
    pass


async def _fetch_json(http: httpx.AsyncClient, url: str) -> dict[str, Any]:
    try:
        response = await http.get(url)
        response.raise_for_status()
        return dict(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise ZitadelError("The identity provider could not be reached.") from exc


async def _discovery(http: httpx.AsyncClient, issuer: str) -> dict[str, Any]:
    key = issuer.rstrip("/")
    cached = _discovery_cache.get(key)
    if cached and cached[0] > time.time():
        return cached[1]
    data = await _fetch_json(http, f"{key}/.well-known/openid-configuration")
    _discovery_cache[key] = (time.time() + CACHE_SECONDS, data)
    return data


async def _jwks(http: httpx.AsyncClient, issuer: str, *, force: bool = False) -> dict[str, Any]:
    key = issuer.rstrip("/")
    cached = _jwks_cache.get(key)
    if not force and cached and cached[0] > time.time():
        return cached[1]
    discovery = await _discovery(http, key)
    data = await _fetch_json(http, discovery["jwks_uri"])
    _jwks_cache[key] = (time.time() + CACHE_SECONDS, data)
    return data


def _role_keys(claims: dict[str, Any]) -> list[str]:
    roles: set[str] = set()
    for claim_name in (ROLE_CLAIM, ORG_ROLE_CLAIM):
        claim = claims.get(claim_name)
        if isinstance(claim, dict):
            roles.update(str(key) for key in claim)
        elif isinstance(claim, list):
            for item in claim:
                if isinstance(item, dict):
                    roles.update(str(key) for key in item)
    return sorted(roles)


@dataclass
class ZitadelClient:
    issuer: str
    client_id: str
    http: httpx.AsyncClient
    project_id: str = ""
    org_id: str = ""
    ui_locale: str = "ms"
    jwks: dict[str, Any] | None = None  # test seam: skip fetching the key set

    @property
    def scopes(self) -> str:
        scopes = [SCOPE]
        if self.project_id.strip():
            # Puts the project's role keys in the token.
            scopes.append(f"urn:zitadel:iam:org:project:id:{self.project_id.strip()}:aud")
        if self.org_id.strip():
            # Restricts the hosted login to the MITS organisation.
            scopes.append(f"urn:zitadel:iam:org:id:{self.org_id.strip()}")
        scopes.append("urn:zitadel:iam:user:resourceowner")
        return " ".join(scopes)

    async def discovery(self) -> dict[str, Any]:
        return await _discovery(self.http, self.issuer)

    async def authorize_url(
        self,
        *,
        state: str,
        nonce: str,
        code_challenge: str,
        redirect_uri: str,
        login_hint: str | None = None,
        prompt: str | None = None,
    ) -> str:
        discovery = await self.discovery()
        params: dict[str, str] = {
            "client_id": self.client_id,
            "response_type": "code",
            "scope": self.scopes,
            "redirect_uri": redirect_uri,
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        if self.ui_locale:
            params["ui_locales"] = self.ui_locale
        if login_hint:
            params["login_hint"] = login_hint
        if prompt:
            params["prompt"] = prompt
        return f"{discovery['authorization_endpoint']}?{urlencode(params)}"

    async def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> dict[str, Any]:
        discovery = await self.discovery()
        payload = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": self.client_id,
            "code_verifier": code_verifier,
        }
        try:
            response = await self.http.post(discovery["token_endpoint"], data=payload)
        except httpx.HTTPError as exc:
            raise ZitadelError("The identity provider could not be reached.") from exc
        if response.status_code >= 400:
            raise ZitadelError(f"token exchange failed ({response.status_code})")
        return dict(response.json())

    async def refresh_access_token(self, refresh_token: str) -> dict[str, Any]:
        discovery = await self.discovery()
        payload = {
            "grant_type": "refresh_token",
            "client_id": self.client_id,
            "refresh_token": refresh_token,
        }
        try:
            response = await self.http.post(discovery["token_endpoint"], data=payload)
        except httpx.HTTPError as exc:
            raise ZitadelError("The identity provider could not be reached.") from exc
        if response.status_code >= 400:
            raise ZitadelError(f"token refresh failed ({response.status_code})")
        return dict(response.json())

    async def _signing_key(self, token: str) -> tuple[Any, list[str]]:
        key_set = self.jwks if self.jwks is not None else await _jwks(self.http, self.issuer)
        try:
            kid = jwt.get_unverified_header(token).get("kid")
        except jwt.PyJWTError as exc:
            raise ZitadelError("Malformed token.") from exc

        try:
            parsed = jwt.PyJWKSet.from_dict(key_set)
        except jwt.PyJWTError as exc:
            raise ZitadelError("The identity provider keys are invalid.") from exc
        try:
            key = parsed[kid] if kid else parsed.keys[0]
        except (KeyError, IndexError):
            if self.jwks is not None:
                raise ZitadelError("Unknown signing key.")
            # Key rotation: refetch once, then retry.
            key_set = await _jwks(self.http, self.issuer, force=True)
            try:
                parsed = jwt.PyJWKSet.from_dict(key_set)
            except jwt.PyJWTError as exc:
                raise ZitadelError("The identity provider keys are invalid.") from exc
            try:
                key = parsed[kid] if kid else parsed.keys[0]
            except (KeyError, IndexError) as exc:
                raise ZitadelError("Unknown signing key.") from exc

        algorithms = (await self.discovery()).get("id_token_signing_alg_values_supported") or ["RS256"]
        usable = [alg for alg in algorithms if alg != "none"]
        if not usable:
            raise ZitadelError("The identity provider has no usable signing algorithm.")
        return key.key, usable

    async def _decode(self, token: str, *, verify_audience: bool) -> dict[str, Any]:
        key, algorithms = await self._signing_key(token)
        try:
            if verify_audience:
                return jwt.decode(
                    token,
                    key,
                    algorithms=algorithms,
                    audience=self.client_id,
                    issuer=self.issuer.rstrip("/"),
                    options={"require": ["exp", "iat", "sub", "aud", "iss"]},
                    leeway=CLOCK_SKEW_SECONDS,
                )
            return jwt.decode(
                token,
                key,
                algorithms=algorithms,
                issuer=self.issuer.rstrip("/"),
                options={"require": ["exp", "iat", "sub", "iss"], "verify_aud": False},
                leeway=CLOCK_SKEW_SECONDS,
            )
        except jwt.PyJWTError as exc:
            raise ZitadelError("Token rejected.") from exc

    async def verify_id_token(self, id_token: str, *, nonce: str) -> dict[str, Any]:
        claims = await self._decode(id_token, verify_audience=True)
        if claims.get("nonce") != nonce:
            raise ZitadelError("nonce mismatch")
        return claims

    async def verify_access_token(self, access_token: str) -> dict[str, Any]:
        return await self._decode(access_token, verify_audience=False)

    async def end_session_url(self, *, post_logout_redirect_uri: str | None = None) -> str:
        discovery = await self.discovery()
        params = {"client_id": self.client_id}
        if post_logout_redirect_uri:
            params["post_logout_redirect_uri"] = post_logout_redirect_uri
        return f"{discovery['end_session_endpoint']}?{urlencode(params)}"

    @staticmethod
    def roles_from_claims(claims: dict[str, Any]) -> list[str]:
        return _role_keys(claims)
