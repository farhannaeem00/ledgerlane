import uuid

import pytest
from pydantic import ValidationError

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.schemas.auth import RegisterRequest


def test_password_hash_round_trip() -> None:
    hashed = hash_password("correct horse battery")
    assert hashed != "correct horse battery"
    assert verify_password("correct horse battery", hashed)


def test_wrong_password_is_rejected() -> None:
    hashed = hash_password("correct horse battery")
    assert not verify_password("wrong password", hashed)


def test_overlong_password_is_rejected() -> None:
    with pytest.raises(ValueError):
        hash_password("x" * 100)


def test_token_round_trip() -> None:
    user_id, org_id = uuid.uuid4(), uuid.uuid4()
    payload = decode_access_token(create_access_token(user_id, org_id))
    assert payload is not None
    assert payload["sub"] == str(user_id)
    assert payload["org"] == str(org_id)


def test_invalid_token_returns_none() -> None:
    assert decode_access_token("not-a-real-token") is None


def test_register_normalizes_email() -> None:
    request = RegisterRequest(
        organization_name="Acme Co",
        full_name="Sam Khan",
        email="  Sam@Example.COM ",
        password="longenough1",
    )
    assert request.email == "sam@example.com"


def test_register_rejects_bad_email() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(
            organization_name="Acme Co",
            full_name="Sam Khan",
            email="not-an-email",
            password="longenough1",
        )


def test_register_rejects_short_password() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(
            organization_name="Acme Co",
            full_name="Sam Khan",
            email="sam@example.com",
            password="short",
        )