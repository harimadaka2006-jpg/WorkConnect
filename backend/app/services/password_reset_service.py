from __future__ import annotations

import logging

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password

from app.models.account_code import PasswordReset
from app.models.user import User

from app.repositories import (
    TokenRepository,
    UserRepository,
)

from app.schemas import (
    ForgotPasswordRequest,
    MessageResponse,
    PasswordResetCodeResponse,
    PasswordResetItem,
    PasswordResetListResponse,
    ResetPasswordRequest,
)

from app.services.exceptions import (
    InvalidResetCodeError,
    PasswordResetNotFoundError,
)

from app.services.one_time_code import (
    check_code,
    issue_code,
    issue_email_code,
    now,
)


logger = logging.getLogger(__name__)

ADMIN_CODE_LIFETIME = timedelta(hours=24)
REQUEST_LIFETIME = timedelta(days=7)
MAX_LISTED_REQUESTS = 50


class PasswordResetService:
    """Password reset with a one-time code.

    The code is emailed when the site can send email. An administrator can
    also hand one over, for people whose email does not work.

    Administrator accounts are excluded: one administrator must not be able to
    take over another. They use app.scripts.reset_admin_password instead.
    """

    def __init__(self, db: Session):

        self.db = db
        self.users = UserRepository(db)
        self.tokens = TokenRepository(db)

    def _lock_user(self, user_id: int) -> User | None:

        # The user row is always locked first, as in AuthService.
        return self.db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def _get_reset(self, user_id: int) -> PasswordReset | None:

        return self.db.scalar(
            select(PasswordReset)
            .where(PasswordReset.user_id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    @staticmethod
    def _eligible(user: User | None) -> bool:

        return (
            user is not None
            and user.is_active
            and not user.is_admin
        )

    # ========================================
    # Visitor: ask for a reset
    # ========================================

    def request_reset(
        self,
        request: ForgotPasswordRequest,
    ) -> tuple[str, str] | None:
        """Record the request. Return (email, code) when a code must be sent."""

        try:

            message = None

            user = self.users.get_by_email(request.email)

            if user is not None:
                user = self._lock_user(user.id)

            if self._eligible(user):

                reset = self._get_reset(user.id)

                if reset is None:

                    reset = PasswordReset(
                        user_id=user.id,
                        emails_in_window=0,
                    )
                    self.db.add(reset)

                reset.requested_at = now()

                if settings.email_enabled:

                    code = issue_email_code(reset)

                    if code is not None:
                        message = (user.email, code)

            self.db.commit()

            return message

        except Exception:

            self.db.rollback()
            raise

    # ========================================
    # Visitor: use the code
    # ========================================

    def reset_password(
        self,
        request: ResetPasswordRequest,
    ) -> MessageResponse:

        try:

            code = request.code.get_secret_value()

            user = self.users.get_by_email(request.email)

            if user is not None:
                user = self._lock_user(user.id)

            reset = (
                self._get_reset(user.id)
                if self._eligible(user)
                else None
            )

            if not check_code(reset, code):

                # Keep the attempt count before reporting the failure.
                self.db.commit()

                raise InvalidResetCodeError("Invalid reset code")

            self.users.update_password_hash(
                user,
                hash_password(
                    request.new_password.get_secret_value()
                ),
            )

            self.tokens.revoke_all_for_user(user.id)

            self.db.delete(reset)

            self.db.commit()

            logger.info("password_reset_completed user_id=%d", user.id)

            return MessageResponse(message="Password changed")

        except Exception:

            self.db.rollback()
            raise

    # ========================================
    # Administrator: waiting requests
    # ========================================

    def list_requests(self) -> PasswordResetListResponse:

        current = now()

        rows = self.db.execute(
            select(PasswordReset, User)
            .join(User, User.id == PasswordReset.user_id)
            .where(
                PasswordReset.requested_at > current - REQUEST_LIFETIME,
                User.is_active.is_(True),
                User.is_admin.is_(False),
            )
            .order_by(
                PasswordReset.requested_at.desc(),
                PasswordReset.user_id.desc(),
            )
            .limit(MAX_LISTED_REQUESTS)
        ).all()

        return PasswordResetListResponse(
            items=[
                PasswordResetItem(
                    user_id=user.id,
                    full_name=user.full_name,
                    email=user.email,
                    phone=user.phone,
                    requested_at=reset.requested_at,
                    code_expires_at=(
                        reset.code_expires_at
                        if reset.code_expires_at is not None
                        and reset.code_expires_at > current
                        else None
                    ),
                )
                for reset, user in rows
            ]
        )

    # ========================================
    # Administrator: issue a one-time code
    # ========================================

    def issue_code(
        self,
        admin_id: int,
        user_id: int,
    ) -> PasswordResetCodeResponse:

        try:

            user = self._lock_user(user_id)

            reset = (
                self._get_reset(user_id)
                if self._eligible(user)
                else None
            )

            if (
                reset is None
                or reset.requested_at
                <= now() - REQUEST_LIFETIME
            ):

                raise PasswordResetNotFoundError(
                    "Password reset request not found"
                )

            code = issue_code(reset, ADMIN_CODE_LIFETIME)

            self.db.commit()

            logger.info(
                "password_reset_code_issued admin_id=%d user_id=%d",
                admin_id,
                user_id,
            )

            return PasswordResetCodeResponse(
                code=code,
                expires_at=reset.code_expires_at,
            )

        except Exception:

            self.db.rollback()
            raise
