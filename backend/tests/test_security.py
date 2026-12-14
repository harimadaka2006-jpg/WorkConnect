
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
import pytest

from app.core.config import settings

from app.core.security import (
    PasswordValidationError,
    AccessTokenError,
    validate_password,
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    get_token_user_id,
    generate_refresh_token,
    hash_refresh_token,
    get_refresh_token_expiry,
    generate_token_family_id,
)


TEST_PASSWORD = "MarketplaceTest123!"


# ----------------------------------------
# Password tests
# ----------------------------------------

def test_valid_password():

    validate_password(TEST_PASSWORD)


def test_short_password_rejected():

    with pytest.raises(PasswordValidationError):

        validate_password(
            "a" * (settings.PASSWORD_MIN_LENGTH - 1)
        )


def test_long_password_rejected():

    with pytest.raises(PasswordValidationError):

        validate_password(
            "a" * (settings.PASSWORD_MAX_LENGTH + 1)
        )


def test_whitespace_password_rejected():

    with pytest.raises(PasswordValidationError):

        validate_password(
            " " * settings.PASSWORD_MIN_LENGTH
        )


def test_argon2id_password_hash():

    hashed = hash_password(TEST_PASSWORD)

    assert hashed != TEST_PASSWORD
    assert hashed.startswith("$argon2id$")


def test_correct_password_verification():

    hashed = hash_password(TEST_PASSWORD)

    assert verify_password(TEST_PASSWORD, hashed)


def test_wrong_password_rejected():

    hashed = hash_password(TEST_PASSWORD)

    assert not verify_password(
        "WrongPassword123!",
        hashed,
    )


def test_password_hash_uses_random_salt():

    first_hash = hash_password(TEST_PASSWORD)
    second_hash = hash_password(TEST_PASSWORD)

    assert first_hash != second_hash

    assert verify_password(TEST_PASSWORD, first_hash)
    assert verify_password(TEST_PASSWORD, second_hash)


def test_invalid_password_hash_rejected():

    assert not verify_password(
        TEST_PASSWORD,
        "invalid-password-hash",
    )


# ----------------------------------------
# JWT access token tests
# ----------------------------------------

def test_create_access_token():

    token = create_access_token(1)

    assert isinstance(token, str)
    assert len(token.split(".")) == 3


def test_decode_access_token():

    token = create_access_token(25)

    payload = decode_access_token(token)

    assert payload["sub"] == "25"
    assert payload["type"] == "access"
    assert payload["iss"] == settings.JWT_ISSUER
    assert payload["aud"] == settings.JWT_AUDIENCE

    assert payload["exp"] - payload["iat"] == (
        settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    )


def test_get_token_user_id():

    token = create_access_token(123)

    assert get_token_user_id(token) == 123


def test_access_tokens_are_unique():

    first_token = create_access_token(1)
    second_token = create_access_token(1)

    assert first_token != second_token


def test_invalid_user_id_rejected():

    with pytest.raises(ValueError):

        create_access_token(0)


def test_invalid_access_token_rejected():

    with pytest.raises(AccessTokenError):

        decode_access_token("invalid-token")


def test_wrong_signature_rejected():

    token = create_access_token(1)

    payload = decode_access_token(token)

    forged_token = jwt.encode(
        payload,
        "different-secret-key-" * 5,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(AccessTokenError):

        decode_access_token(forged_token)


def test_expired_access_token_rejected():

    token = create_access_token(1)

    payload = decode_access_token(token)

    now = datetime.now(timezone.utc)

    payload["iat"] = now - timedelta(hours=2)
    payload["nbf"] = now - timedelta(hours=2)
    payload["exp"] = now - timedelta(hours=1)

    expired_token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(AccessTokenError):

        decode_access_token(expired_token)


def test_wrong_token_type_rejected():

    token = create_access_token(1)

    payload = decode_access_token(token)

    payload["type"] = "refresh"

    invalid_token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(AccessTokenError):

        decode_access_token(invalid_token)


def test_wrong_audience_rejected():

    payload = decode_access_token(
        create_access_token(1)
    )

    payload["aud"] = "different-application"

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(AccessTokenError):

        decode_access_token(token)


def test_missing_required_claim_rejected():

    payload = decode_access_token(
        create_access_token(1)
    )

    del payload["exp"]

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    with pytest.raises(AccessTokenError):

        decode_access_token(token)


# ----------------------------------------
# Refresh token tests
# ----------------------------------------

def test_generate_refresh_token():

    token = generate_refresh_token()

    assert isinstance(token, str)
    assert len(token) >= 64


def test_refresh_tokens_are_unique():

    assert (
        generate_refresh_token()
        != generate_refresh_token()
    )


def test_refresh_token_hash():

    token = generate_refresh_token()

    hashed = hash_refresh_token(token)

    assert len(hashed) == 64
    assert hashed != token

    assert int(hashed, 16) >= 0


def test_refresh_token_hash_consistency():

    token = generate_refresh_token()

    assert (
        hash_refresh_token(token)
        == hash_refresh_token(token)
    )


def test_refresh_token_expiration():

    before = datetime.now(timezone.utc).replace(
        tzinfo=None
    )

    expires_at = get_refresh_token_expiry()

    after = datetime.now(timezone.utc).replace(
        tzinfo=None
    )

    lifetime = timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )

    assert before + lifetime <= expires_at
    assert expires_at <= after + lifetime

    assert expires_at.tzinfo is None


def test_token_family_id():

    family_id = generate_token_family_id()

    assert len(family_id) == 36
    assert str(UUID(family_id)) == family_id


def test_token_family_ids_are_unique():

    assert (
        generate_token_family_id()
        != generate_token_family_id()
    )
