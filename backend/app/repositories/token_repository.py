
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models.refresh_token import RefreshToken


class TokenRepository:

    def __init__(self, db: Session):

        self.db = db

    # ----------------------------------------
    # MySQL-compatible UTC datetime
    # ----------------------------------------

    @staticmethod
    def _now() -> datetime:

        return utc_now().replace(tzinfo=None)

    # ----------------------------------------
    # Create refresh token record
    # ----------------------------------------

    def create(
        self,
        *,
        user_id: int,
        token_hash: str,
        family_id: str,
        expires_at: datetime,
    ) -> RefreshToken:

        token = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            family_id=family_id,
            expires_at=expires_at,
        )

        self.db.add(token)

        self.db.flush()

        self.db.refresh(token)

        return token

    # ----------------------------------------
    # Retrieve refresh token by hash
    # ----------------------------------------

    def get_by_hash(
        self,
        token_hash: str,
        *,
        for_update: bool = False,
    ) -> RefreshToken | None:

        statement = select(RefreshToken).where(
            RefreshToken.token_hash == token_hash
        )

        if for_update:

            statement = (
                statement
                .with_for_update()
                .execution_options(
                    populate_existing=True
                )
            )

        return self.db.scalar(statement)

    # ----------------------------------------
    # Retrieve active user sessions
    # ----------------------------------------

    def get_active_by_user(
        self,
        user_id: int,
    ) -> list[RefreshToken]:

        statement = (
            select(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > self._now(),
            )
            .order_by(
                RefreshToken.expires_at.desc()
            )
        )

        return list(
            self.db.scalars(statement).all()
        )

    # ----------------------------------------
    # Record refresh token usage
    # ----------------------------------------

    def mark_used(
        self,
        token: RefreshToken,
    ) -> None:

        token.last_used_at = self._now()

        self.db.flush()

    # ----------------------------------------
    # Revoke individual refresh token
    # ----------------------------------------

    def revoke(
        self,
        token: RefreshToken,
    ) -> None:

        if token.revoked_at is None:

            token.revoked_at = self._now()

            self.db.flush()

    # ----------------------------------------
    # Revoke an entire token family
    # ----------------------------------------

    def revoke_family(
        self,
        *,
        user_id: int,
        family_id: str,
    ) -> int:

        statement = (
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.family_id == family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(
                revoked_at=self._now()
            )
            .execution_options(
                synchronize_session="fetch"
            )
        )

        result = self.db.execute(statement)

        self.db.flush()

        return result.rowcount

    # ----------------------------------------
    # Revoke all sessions for a user
    # ----------------------------------------

    def revoke_all_for_user(
        self,
        user_id: int,
    ) -> int:

        statement = (
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(
                revoked_at=self._now()
            )
            .execution_options(
                synchronize_session="fetch"
            )
        )

        result = self.db.execute(statement)

        self.db.flush()

        return result.rowcount
