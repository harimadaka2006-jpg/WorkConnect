
from __future__ import annotations

from datetime import datetime
import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    generate_token_family_id,
    get_refresh_token_expiry,
    utc_now,
)

from app.models.account_code import EmailVerification
from app.models.user import User

from app.repositories import (
    UserRepository,
    TokenRepository,
)

from app.schemas import (
    RegisterRequest,
    LoginRequest,
    RefreshTokenRequest,
    LogoutRequest,
    AuthResponse,
    TokenResponse,
    UserResponse,
    MessageResponse,
)

from app.services.exceptions import (
    DuplicateAccountError,
    InvalidCredentialsError,
    InactiveAccountError,
    InvalidRefreshTokenError,
    RefreshTokenReuseError,
    UserNotFoundError,
)


# Dummy hash reduces timing differences between
# nonexistent accounts and incorrect passwords.

DUMMY_PASSWORD_HASH = hash_password(
    secrets.token_urlsafe(24)[:settings.PASSWORD_MAX_LENGTH]
    .ljust(settings.PASSWORD_MIN_LENGTH, "x")
)


class AuthService:

    def __init__(self, db: Session):

        self.db = db

        self.users = UserRepository(db)

        self.tokens = TokenRepository(db)

    # ----------------------------------------
    # UTC datetime helper
    # ----------------------------------------

    @staticmethod
    def _now() -> datetime:

        return utc_now().replace(tzinfo=None)

    # ----------------------------------------
    # Lock and reload user
    # ----------------------------------------

    def _lock_user(
        self,
        user_id: int,
    ) -> User | None:

        statement = (
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(
                populate_existing=True
            )
        )

        return self.db.scalar(statement)

    # ----------------------------------------
    # Create authentication tokens
    # ----------------------------------------

    def _issue_tokens(
        self,
        user_id: int,
        *,
        family_id: str | None = None,
        expires_at: datetime | None = None,
    ) -> TokenResponse:

        access_token = create_access_token(
            user_id
        )

        refresh_token = generate_refresh_token()

        token_hash = hash_refresh_token(
            refresh_token
        )

        self.tokens.create(
            user_id=user_id,
            token_hash=token_hash,
            family_id=(
                family_id
                or generate_token_family_id()
            ),
            expires_at=(
                expires_at
                or get_refresh_token_expiry()
            ),
        )

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=(
                settings.ACCESS_TOKEN_EXPIRE_MINUTES
                * 60
            ),
        )

    # ----------------------------------------
    # Build authentication response
    # ----------------------------------------

    @staticmethod
    def _build_auth_response(
        user: User,
        tokens: TokenResponse,
    ) -> AuthResponse:

        return AuthResponse(
            access_token=tokens.access_token,
            refresh_token=tokens.refresh_token,
            token_type=tokens.token_type,
            expires_in=tokens.expires_in,
            user=UserResponse.model_validate(user),
        )

    # ========================================
    # User registration
    # ========================================

    def register(
        self,
        request: RegisterRequest,
    ) -> AuthResponse:

        try:

            if self.users.email_exists(
                request.email
            ):

                raise DuplicateAccountError(
                    "An account already exists "
                    "with this email"
                )

            if (
                request.phone is not None
                and self.users.phone_exists(
                    request.phone
                )
            ):

                raise DuplicateAccountError(
                    "An account already exists "
                    "with this phone number"
                )

            password_hash = hash_password(
                request.password.get_secret_value()
            )

            user = self.users.create(
                full_name=request.full_name,
                email=request.email,
                phone=request.phone,
                password_hash=password_hash,
            )

            self.users.create_profile(user.id)

            if settings.email_enabled:

                self.db.add(
                    EmailVerification(
                        user_id=user.id,
                        required=True,
                    )
                )

            tokens = self._issue_tokens(user.id)

            response = self._build_auth_response(
                user,
                tokens,
            )

            self.db.commit()

            return response

        except IntegrityError as exc:

            self.db.rollback()

            if exc.orig.args[0] == 1062:

                raise DuplicateAccountError(
                    "An account or unique record "
                    "already exists"
                ) from exc

            raise

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # User login
    # ========================================

    def login(
        self,
        request: LoginRequest,
    ) -> AuthResponse:

        try:

            password = (
                request.password.get_secret_value()
            )

            user = self.users.get_by_email(
                request.email
            )

            if user is None:

                verify_password(
                    password,
                    DUMMY_PASSWORD_HASH,
                )

                raise InvalidCredentialsError(
                    "Invalid email or password"
                )

            # Serialize session-changing operations
            # using the user's database row.

            user = self._lock_user(user.id)

            if user is None:

                verify_password(
                    password,
                    DUMMY_PASSWORD_HASH,
                )

                raise InvalidCredentialsError(
                    "Invalid email or password"
                )

            if not verify_password(
                password,
                user.password_hash,
            ):

                raise InvalidCredentialsError(
                    "Invalid email or password"
                )

            if not user.is_active:

                raise InactiveAccountError(
                    "This account is inactive"
                )

            tokens = self._issue_tokens(user.id)

            response = self._build_auth_response(
                user,
                tokens,
            )

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Refresh token rotation
    # ========================================

    def refresh(
        self,
        request: RefreshTokenRequest,
    ) -> TokenResponse:

        try:

            raw_token = (
                request.refresh_token.get_secret_value()
            )

            token_hash = hash_refresh_token(
                raw_token
            )

            existing_token = (
                self.tokens.get_by_hash(token_hash)
            )

            if existing_token is None:

                raise InvalidRefreshTokenError(
                    "Invalid refresh token"
                )

            # Always acquire the user lock before
            # acquiring the refresh token lock.

            user = self._lock_user(
                existing_token.user_id
            )

            if user is None:

                raise InvalidRefreshTokenError(
                    "Invalid refresh token"
                )

            token = self.tokens.get_by_hash(
                token_hash,
                for_update=True,
            )

            if token is None:

                raise InvalidRefreshTokenError(
                    "Invalid refresh token"
                )

            if not user.is_active:

                self.tokens.revoke_all_for_user(
                    user.id
                )

                self.db.commit()

                raise InactiveAccountError(
                    "This account is inactive"
                )

            if token.expires_at <= self._now():

                raise InvalidRefreshTokenError(
                    "Refresh token has expired"
                )

            # A previously revoked token has
            # been presented again.

            if token.revoked_at is not None:

                self.tokens.revoke_family(
                    user_id=user.id,
                    family_id=token.family_id,
                )

                # Persist revocation before
                # reporting token reuse.

                self.db.commit()

                raise RefreshTokenReuseError(
                    "Refresh token reuse detected. "
                    "Please log in again."
                )

            family_id = token.family_id

            expires_at = token.expires_at

            self.tokens.mark_used(token)

            self.tokens.revoke(token)

            # The replacement token retains
            # the original session expiry.

            response = self._issue_tokens(
                user.id,
                family_id=family_id,
                expires_at=expires_at,
            )

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Logout from current session
    # ========================================

    def logout(
        self,
        request: LogoutRequest,
    ) -> MessageResponse:

        try:

            token_hash = hash_refresh_token(
                request.refresh_token.get_secret_value()
            )

            existing_token = (
                self.tokens.get_by_hash(token_hash)
            )

            if existing_token is not None:

                user = self._lock_user(
                    existing_token.user_id
                )

                if user is not None:

                    token = self.tokens.get_by_hash(
                        token_hash,
                        for_update=True,
                    )

                    if token is not None:

                        self.tokens.revoke_family(
                            user_id=user.id,
                            family_id=token.family_id,
                        )

            self.db.commit()

            return MessageResponse(
                message="Logout successful"
            )

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Logout from all sessions
    # ========================================

    def logout_all(
        self,
        user_id: int,
    ) -> MessageResponse:

        try:

            user = self._lock_user(user_id)

            if user is None:

                raise UserNotFoundError(
                    "User not found"
                )

            self.tokens.revoke_all_for_user(
                user.id
            )

            self.db.commit()

            return MessageResponse(
                message=(
                    "Logged out from all sessions"
                )
            )

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Retrieve authenticated user
    # ========================================

    def get_current_user(
        self,
        user_id: int,
    ) -> UserResponse:

        user = self.users.get_by_id(user_id)

        if user is None:

            raise UserNotFoundError(
                "User not found"
            )

        if not user.is_active:

            raise InactiveAccountError(
                "This account is inactive"
            )

        return UserResponse.model_validate(user)
