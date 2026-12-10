import json
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

import app.services.zitadel as zitadel_module
from app.services.zitadel import ZitadelClient, ZitadelError

ISSUER = "https://issuer.example"
CLIENT_ID = "client-id"


@pytest.fixture(scope="module")
def signing_keys():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private.public_key()))
    jwk.update({"kid": "test-key", "use": "sig", "alg": "RS256"})
    return private, {"keys": [jwk]}


@pytest.fixture(autouse=True)
def discovery_cache():
    zitadel_module._discovery_cache[ISSUER] = (
        time.time() + 3600,
        {"id_token_signing_alg_values_supported": ["RS256"]},
    )
    yield
    zitadel_module._discovery_cache.pop(ISSUER, None)


def _client(signing_keys) -> ZitadelClient:
    return ZitadelClient(
        issuer=ISSUER,
        client_id=CLIENT_ID,
        http=httpx.AsyncClient(),
        jwks=signing_keys[1],
    )


def _token(private_key, **overrides) -> str:
    now = int(time.time())
    claims = {
        "sub": "user-1",
        "iss": ISSUER,
        "aud": CLIENT_ID,
        "exp": now + 300,
        "iat": now,
        "nonce": "nonce-1",
        "name": "Test User",
    }
    claims.update(overrides)
    return jwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )


async def test_verify_id_token(signing_keys) -> None:
    client = _client(signing_keys)
    claims = await client.verify_id_token(_token(signing_keys[0]), nonce="nonce-1")
    assert claims["sub"] == "user-1"
    await client.http.aclose()


async def test_nonce_mismatch_is_rejected(signing_keys) -> None:
    client = _client(signing_keys)
    with pytest.raises(ZitadelError):
        await client.verify_id_token(_token(signing_keys[0]), nonce="different")
    await client.http.aclose()


async def test_wrong_audience_is_rejected(signing_keys) -> None:
    client = _client(signing_keys)
    with pytest.raises(ZitadelError):
        await client.verify_id_token(
            _token(signing_keys[0], aud="another-client"),
            nonce="nonce-1",
        )
    await client.http.aclose()


def test_roles_from_claims() -> None:
    assert ZitadelClient.roles_from_claims(
        {"urn:zitadel:iam:org:project:roles": {"warden": {"org": "MITS"}}}
    ) == ["warden"]
    assert ZitadelClient.roles_from_claims(
        {
            "urn:zitadel:iam:org:project:roles": [
                {"warden": {}},
                {"ketua_warden": {}},
            ]
        }
    ) == ["ketua_warden", "warden"]
    assert ZitadelClient.roles_from_claims({}) == []
