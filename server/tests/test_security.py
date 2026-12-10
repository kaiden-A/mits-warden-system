import time

from app.services import security


def test_sign_and_unsign_roundtrip() -> None:
    payload = {"state": "abc", "iat": int(time.time())}
    value = security.sign_payload(payload, "secret")
    assert security.unsign_payload(value, "secret", max_age=600) == payload


def test_tampered_payload_is_rejected() -> None:
    payload = {"state": "abc", "iat": int(time.time())}
    value = security.sign_payload(payload, "secret")
    body, _, signature = value.partition(".")
    assert security.unsign_payload(f"{body}x.{signature}", "secret", max_age=600) is None


def test_expired_payload_is_rejected() -> None:
    payload = {"state": "abc", "iat": int(time.time()) - 3600}
    value = security.sign_payload(payload, "secret")
    assert security.unsign_payload(value, "secret", max_age=600) is None


def test_pkce_pair_is_s256() -> None:
    verifier, challenge = security.create_pkce_pair()
    assert len(verifier) >= 43
    assert len(challenge) >= 43
    assert verifier != challenge


def test_token_hash_is_stable() -> None:
    token = security.new_session_token()
    assert security.hash_token(token) == security.hash_token(token)
    assert security.token_matches(token, security.hash_token(token))
    assert not security.token_matches(token + "x", security.hash_token(token))


def test_encrypt_and_decrypt_roundtrip() -> None:
    encrypted = security.encrypt_secret("access-token", "secret")
    assert encrypted != "access-token"
    assert security.decrypt_secret(encrypted, "secret") == "access-token"
    assert security.decrypt_secret(encrypted, "other-secret") is None


def test_local_path_only_allows_same_site_paths() -> None:
    assert security.local_path("/reports?week=1") == "/reports?week=1"
    assert security.local_path("https://evil.example") == "/"
    assert security.local_path("//evil.example") == "/"
    assert security.local_path("/\\evil.example") == "/"
    assert security.local_path("/login?next=/x") == "/"
    assert security.local_path(None, default="/dashboard") == "/dashboard"
