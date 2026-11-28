"""Tests for password hashing and JWT."""
from app.core.security import get_password_hash, verify_password, create_access_token, decode_access_token


def test_password_hash_and_verify():
    h = get_password_hash("TestPassword123!")
    assert h != "TestPassword123!"
    assert verify_password("TestPassword123!", h)
    assert not verify_password("wrong", h)


def test_jwt_roundtrip():
    token = create_access_token(subject=42, extra_claims={"role": "administrator"})
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "42"
    assert payload.get("role") == "administrator"


def test_jwt_invalid():
    assert decode_access_token("not.a.token") is None
