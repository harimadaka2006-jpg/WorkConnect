from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import verify_password

from app.models.account_code import EmailVerification, PasswordReset
from app.models.user import User

from app.repositories.user_repository import UserRepository

from app.schemas.auth import (
    ChangeEmailRequest,
    ConfirmEmailRequest,
    EmailVerificationStatus,
)

from app.services.exceptions import (
    DuplicateAccountError,
    EmailNotVerifiedError,
    EmailSendingOffError,
    IncorrectPasswordError,
    InvalidResetCodeError,
    UserNotFoundError,
)

from app.services.one_time_code import (
    check_code,
    issue_email_code,
)


def ensure_email_verified(db: Session, user: User) -> None:
    """Stop an account that must confirm its email first.

    Nobody is stopped while the site cannot send email.
    """

    if user.is_email_verified or not settings.email_enabled:
        return

    required = db.scalar(
        select(EmailVerification.required)
        .where(EmailVerification.user_id == user.id)
    )

    if required:
        raise EmailNotVerifiedError("Email not verified")


class EmailVerificationService:

    def __init__(self, db: Session):

        self.db = db
        self.users = UserRepository(db)

    def _lock(
        self,
        user_id: int,
    ) -> tuple[User, EmailVerification | None]:

        user = self.db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if user is None:
            raise UserNotFoundError("User not found")

        row = self.db.scalar(
            select(EmailVerification)
            .where(EmailVerification.user_id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        return user, row

    @staticmethod
    def _status(
        user: User,
        row: EmailVerification | None,
    ) -> EmailVerificationStatus:

        return EmailVerificationStatus(
            email=user.email,
            verified=user.is_email_verified,
            required=(
                settings.email_enabled
                and not user.is_email_verified
                and row is not None
                and row.required
            ),
            available=settings.email_enabled,
        )

    def status(self, user_id: int) -> EmailVerificationStatus:

        user = self.users.get_by_id(user_id)

        if user is None:
            raise UserNotFoundError("User not found")

        return self._status(
            user,
            self.db.get(EmailVerification, user_id),
        )

    def new_code(self, user_id: int) -> tuple[str, str] | None:
        """Return (email, code) to send, or None when nothing should be sent."""

        if not settings.email_enabled:
            raise EmailSendingOffError("Email sending is not set up")

        try:

            user, row = self._lock(user_id)

            code = None

            if not user.is_email_verified:

                if row is None:
                    row = EmailVerification(
                        user_id=user.id,
                        emails_in_window=0,
                    )
                    self.db.add(row)

                code = issue_email_code(row)

            message = (user.email, code) if code else None

            self.db.commit()

            return message

        except Exception:

            self.db.rollback()
            raise

    def confirm(
        self,
        user_id: int,
        request: ConfirmEmailRequest,
    ) -> EmailVerificationStatus:

        try:

            user, row = self._lock(user_id)

            if not user.is_email_verified:

                if not check_code(row, request.code.get_secret_value()):

                    # Keep the attempt count before reporting the failure.
                    self.db.commit()

                    raise InvalidResetCodeError("Invalid code")

                user.is_email_verified = True
                self.db.delete(row)
                row = None

            status = self._status(user, row)

            self.db.commit()

            return status

        except Exception:

            self.db.rollback()
            raise

    def waive(self, user_id: int) -> EmailVerificationStatus:
        """Let an account work without confirming. It stays unconfirmed."""

        try:

            user, row = self._lock(user_id)

            if row is not None:
                row.required = False

            status = self._status(user, row)

            self.db.commit()

            return status

        except Exception:

            self.db.rollback()
            raise

    def change_email(
        self,
        user_id: int,
        request: ChangeEmailRequest,
    ) -> EmailVerificationStatus:
        """Correct a mistyped address. Only possible before it is confirmed."""

        try:

            user, row = self._lock(user_id)

            # The password is needed because this address receives reset codes.
            if not verify_password(
                request.password.get_secret_value(),
                user.password_hash,
            ):
                raise IncorrectPasswordError("Incorrect password")

            if user.is_email_verified:
                raise DuplicateAccountError(
                    "This email is already confirmed"
                )

            if request.email != user.email:

                if self.users.email_exists(request.email):
                    raise DuplicateAccountError(
                        "An account already exists "
                        "with this email"
                    )

                user.email = request.email

                if row is not None:

                    # A code sent to the old address must not confirm the new
                    # one. The daily email limit still applies.
                    row.code_hash = None
                    row.code_expires_at = None
                    row.last_emailed_at = None

                # Nor may a reset code sent there change the password.
                self.db.execute(
                    delete(PasswordReset)
                    .where(PasswordReset.user_id == user.id)
                )

            status = self._status(user, row)

            self.db.commit()

            return status

        except IntegrityError as exc:

            self.db.rollback()

            raise DuplicateAccountError(
                "An account already exists "
                "with this email"
            ) from exc

        except Exception:

            self.db.rollback()
            raise
