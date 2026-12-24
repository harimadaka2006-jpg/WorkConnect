
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from pydantic import ValidationError

from app.core.config import settings

from app.core.security import (
    generate_refresh_token,
)

from app.schemas import (
    RegisterRequest,
    LoginRequest,
    RefreshTokenRequest,
    LogoutRequest,
    UserResponse,
    TokenResponse,
    AuthResponse,
    MessageResponse,
)


TEST_PASSWORD = "MarketplaceTest123!"


def registration_data(**overrides):

    data = {
        "full_name": "Ravi Kumar",
        "email": "ravi@example.com",
        "phone": "9876543210",
        "password": TEST_PASSWORD,
    }

    data.update(overrides)

    return data


def sample_user():

    now = datetime.now(timezone.utc)

    return UserResponse(
        id=1,
        full_name="Ravi Kumar",
        email="ravi@example.com",
        phone="+919876543210",
        is_active=True,
        is_admin=False,
        is_email_verified=False,
        created_at=now,
        updated_at=now,
    )


# ----------------------------------------
# Registration tests
# ----------------------------------------

def test_valid_registration():

    request = RegisterRequest(
        **registration_data()
    )

    assert request.full_name == "Ravi Kumar"
    assert request.email == "ravi@example.com"


def test_registration_name_normalization():

    request = RegisterRequest(
        **registration_data(
            full_name="  Ravi   Kumar  "
        )
    )

    assert request.full_name == "Ravi Kumar"


def test_registration_email_normalization():

    request = RegisterRequest(
        **registration_data(
            email="  RAVI@EXAMPLE.COM  "
        )
    )

    assert request.email == "ravi@example.com"


def test_invalid_email_rejected():

    with pytest.raises(ValidationError):

        RegisterRequest(
            **registration_data(
                email="invalid-email"
            )
        )


def test_short_name_rejected():

    with pytest.raises(ValidationError):

        RegisterRequest(
            **registration_data(full_name="A")
        )


def test_whitespace_name_rejected():

    with pytest.raises(ValidationError):

        RegisterRequest(
            **registration_data(full_name="   ")
        )


def test_short_password_rejected():

    with pytest.raises(ValidationError):

        RegisterRequest(
            **registration_data(password="abc")
        )


def test_long_password_rejected():

    with pytest.raises(ValidationError):

        RegisterRequest(
            **registration_data(
                password="a" * (
                    settings.PASSWORD_MAX_LENGTH + 1
                )
            )
        )


def test_registration_password_masked():

    request = RegisterRequest(
        **registration_data()
    )

    assert TEST_PASSWORD not in repr(request)

    assert (
        request.password.get_secret_value()
        == TEST_PASSWORD
    )


def test_indian_phone_normalization():

    request = RegisterRequest(
        **registration_data(
            phone="9876543210"
        )
    )

    assert request.phone == "+919876543210"


def test_international_phone_normalization():

    request = RegisterRequest(
        **registration_data(
            phone="+91 98765-43210"
        )
    )

    assert request.phone == "+919876543210"


@pytest.mark.parametrize(
    "phone",
    [
        "12345",
        "987654321",
        "+91987654321",
        "98765432101",
        "+9198765432101",
        "5876543210",
        "+12025550123",
    ],
)
def test_invalid_phone_rejected(phone):

    with pytest.raises(
        ValidationError,
        match="valid 10-digit Indian mobile number",
    ):

        RegisterRequest(
            **registration_data(phone=phone)
        )


def test_optional_phone():

    request = RegisterRequest(
        **registration_data(phone=None)
    )

    assert request.phone is None


def test_empty_phone_normalization():

    request = RegisterRequest(
        **registration_data(phone="   ")
    )

    assert request.phone is None


def test_admin_self_assignment_rejected():

    with pytest.raises(ValidationError):

        RegisterRequest(
            **registration_data(is_admin=True)
        )


def test_password_hash_injection_rejected():

    with pytest.raises(ValidationError):

        RegisterRequest(
            **registration_data(
                password_hash="malicious-hash"
            )
        )


# ----------------------------------------
# Login tests
# ----------------------------------------

def test_valid_login():

    request = LoginRequest(
        email="ravi@example.com",
        password=TEST_PASSWORD,
    )

    assert request.email == "ravi@example.com"

    assert (
        request.password.get_secret_value()
        == TEST_PASSWORD
    )


def test_login_email_normalization():

    request = LoginRequest(
        email="  RAVI@EXAMPLE.COM  ",
        password=TEST_PASSWORD,
    )

    assert request.email == "ravi@example.com"


def test_empty_login_password_rejected():

    with pytest.raises(ValidationError):

        LoginRequest(
            email="ravi@example.com",
            password="",
        )


def test_long_login_password_rejected():

    with pytest.raises(ValidationError):

        LoginRequest(
            email="ravi@example.com",
            password="a" * (
                settings.PASSWORD_MAX_LENGTH + 1
            ),
        )


def test_login_extra_fields_rejected():

    with pytest.raises(ValidationError):

        LoginRequest(
            email="ravi@example.com",
            password=TEST_PASSWORD,
            is_admin=True,
        )


# ----------------------------------------
# Refresh and logout tests
# ----------------------------------------

def test_valid_refresh_request():

    token = generate_refresh_token()

    request = RefreshTokenRequest(
        refresh_token=token
    )

    assert (
        request.refresh_token.get_secret_value()
        == token
    )


def test_invalid_refresh_token_rejected():

    with pytest.raises(ValidationError):

        RefreshTokenRequest(
            refresh_token="invalid-token"
        )


def test_refresh_token_masked():

    token = generate_refresh_token()

    request = RefreshTokenRequest(
        refresh_token=token
    )

    assert token not in repr(request)


def test_valid_logout_request():

    token = generate_refresh_token()

    request = LogoutRequest(
        refresh_token=token
    )

    assert (
        request.refresh_token.get_secret_value()
        == token
    )


# ----------------------------------------
# Response schema tests
# ----------------------------------------

def test_user_response_excludes_password_hash():

    now = datetime.now(timezone.utc)

    user_object = SimpleNamespace(
        id=1,
        full_name="Ravi Kumar",
        email="ravi@example.com",
        phone=None,
        is_active=True,
        is_admin=False,
        is_email_verified=False,
        created_at=now,
        updated_at=now,
        password_hash="secret-password-hash",
    )

    response = UserResponse.model_validate(
        user_object
    )

    result = response.model_dump()

    assert "password_hash" not in result
    assert "password" not in result
    assert result["id"] == 1


def test_valid_token_response():

    response = TokenResponse(
        access_token="sample-access-token",
        refresh_token=generate_refresh_token(),
        expires_in=900,
    )

    assert response.token_type == "bearer"
    assert response.expires_in == 900


def test_invalid_token_expiry_rejected():

    with pytest.raises(ValidationError):

        TokenResponse(
            access_token="sample-token",
            refresh_token=generate_refresh_token(),
            expires_in=0,
        )


def test_auth_response():

    response = AuthResponse(
        access_token="sample-access-token",
        refresh_token=generate_refresh_token(),
        expires_in=900,
        user=sample_user(),
    )

    assert response.user.id == 1
    assert response.user.is_admin is False
    assert response.token_type == "bearer"


def test_message_response():

    response = MessageResponse(
        message="Logout successful"
    )

    assert response.message == "Logout successful"
