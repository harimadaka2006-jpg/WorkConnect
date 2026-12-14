
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.notification import Notification

from datetime import datetime, timezone

from sqlalchemy import select, func, update

from app.repositories.job_repository import JobRepository

class NotificationRepository:

    VALID_TYPES = frozenset({
        "application_received",
        "application_shortlisted",
        "application_accepted",
        "application_rejected",
        "application_withdrawn",
        "job_recommended",
        "job_status",
        "system",
    })

    def __init__(self, db: Session):

        self.db = db

    def create(
        self,
        *,
        user_id: int,
        notification_type: str,
        title: str,
        message: str,
        payload: dict | None = None,
    ) -> Notification:

        if notification_type not in self.VALID_TYPES:

            raise ValueError(
                "Invalid notification type"
            )

        title = title.strip()

        message = message.strip()

        if not title or len(title) > 255:

            raise ValueError(
                "Invalid notification title"
            )

        if not message or len(message) > 10000:

            raise ValueError(
                "Invalid notification message"
            )

        notification = Notification(
            user_id=user_id,
            notification_type=notification_type,
            title=title,
            message=message,
            payload=payload,
            is_read=False,
            read_at=None,
        )

        self.db.add(notification)

        self.db.flush()

        return notification
    def get_by_user(
        self,
        user_id: int,
        notification_id: int,
        *,
        for_update: bool = False,
    ) -> Notification | None:

        statement = select(Notification).where(
            Notification.user_id == user_id,
            Notification.id == notification_id,
        )

        if for_update:
            statement = (
                statement.with_for_update()
                .execution_options(populate_existing=True)
            )

        return self.db.scalar(statement)

    def list_by_user(
        self,
        user_id: int,
        *,
        unread_only: bool = False,
        notification_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Notification], int]:

        JobRepository.validate_pagination(
            page, page_size
        )

        conditions = [
            Notification.user_id == user_id
        ]

        if unread_only:
            conditions.append(
                Notification.is_read.is_(False)
            )

        if notification_type is not None:
            if notification_type not in self.VALID_TYPES:
                raise ValueError(
                    "Invalid notification type"
                )

            conditions.append(
                Notification.notification_type
                == notification_type
            )

        count_statement = (
            select(func.count())
            .select_from(Notification)
            .where(*conditions)
        )

        total = self.db.scalar(
            count_statement
        ) or 0

        statement = (
            select(Notification)
            .where(*conditions)
            .order_by(
                Notification.created_at.desc(),
                Notification.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        return (
            list(self.db.scalars(statement).all()),
            total,
        )

    def count_unread(self, user_id: int) -> int:

        statement = (
            select(func.count())
            .select_from(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )

        return self.db.scalar(statement) or 0

    def set_read_state(
        self,
        notification: Notification,
        *,
        is_read: bool,
    ) -> Notification:

        if notification.is_read == is_read:
            return notification

        notification.is_read = is_read

        notification.read_at = (
            datetime.now(timezone.utc).replace(
                tzinfo=None,
                microsecond=0,
            )
            if is_read else None
        )

        self.db.flush()
        self.db.refresh(notification)

        return notification

    def mark_all_read(self, user_id: int) -> int:

        now = datetime.now(timezone.utc).replace(
            tzinfo=None,
            microsecond=0,
        )

        statement = (
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
            .values(
                is_read=True,
                read_at=now,
            )
            .execution_options(
                synchronize_session="fetch"
            )
        )

        result = self.db.execute(statement)

        return result.rowcount or 0