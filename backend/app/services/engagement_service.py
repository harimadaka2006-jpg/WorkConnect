
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.job import Job

from app.repositories import (
    JobRepository,
    SavedJobRepository,
    InteractionRepository,
    NotificationRepository,
)

from app.schemas.job import JobPublicResponse

from app.schemas.engagement import (
    InteractionCreateRequest,
    InteractionType,
    InteractionResponse,
    InteractionListResponse,
    SavedJobResponse,
    SavedJobListResponse,
    SavedJobStateResponse,
    NotificationType,
    NotificationResponse,
    NotificationListResponse,
    UnreadCountResponse,
    NotificationBulkReadResponse,
)

from app.services.job_lifecycle import JobLifecycle
from app.services.training_data_service import mark_choice

from app.services.exceptions import (
    EngagementAccountNotFoundError,
    EngagementInactiveAccountError,
    EngagementJobNotFoundError,
    NotificationNotFoundError,
    EngagementPermissionError,
    InvalidInteractionError,
)


class EngagementService:

    CLIENT_EVENT_TYPES = frozenset({
        "view",
        "click",
        "search",
        "voice_search",
        "dismiss",
    })

    def __init__(self, db: Session):

        self.db = db

        self.jobs = JobRepository(db)

        self.saved_jobs = SavedJobRepository(db)

        self.interactions = InteractionRepository(db)

        self.notifications = NotificationRepository(db)

    # ========================================
    # Authorization helpers
    # ========================================

    def _require_active_user(
        self,
        user_id: int,
        *,
        for_update: bool = False,
    ) -> User:

        statement = (
            select(User)
            .where(User.id == user_id)
            .execution_options(populate_existing=True)
        )

        if for_update:
            statement = statement.with_for_update()

        user = self.db.scalar(statement)

        if user is None:
            raise EngagementAccountNotFoundError(
                "Account not found"
            )

        if not user.is_active:
            raise EngagementInactiveAccountError(
                "Account is inactive"
            )

        return user

    def _lock_public_job(
        self,
        user_id: int,
        job_id: int,
    ) -> Job:

        # Discover the employer first, then lock
        # accounts in ascending order before the job.
        # This follows the recruitment lock order.

        initial_job = self.jobs.get_by_id(job_id)

        if initial_job is None:
            raise EngagementJobNotFoundError(
                "Job not found"
            )

        accounts = {}

        for account_id in sorted({
            user_id,
            initial_job.employer_id,
        }):
            statement = (
                select(User)
                .where(User.id == account_id)
                .with_for_update()
                .execution_options(
                    populate_existing=True
                )
            )

            account = self.db.scalar(statement)

            if account is None:
                if account_id == user_id:
                    raise EngagementAccountNotFoundError(
                        "Account not found"
                    )

                raise EngagementJobNotFoundError(
                    "Job not found"
                )

            accounts[account_id] = account

        if not accounts[user_id].is_active:
            raise EngagementInactiveAccountError(
                "Account is inactive"
            )

        job = self.jobs.get_by_id(
            job_id,
            for_update=True,
        )

        if (
            job is None
            or job.employer_id not in accounts
        ):
            raise EngagementJobNotFoundError(
                "Job not found"
            )

        employer = accounts[job.employer_id]

        if not JobLifecycle.is_publicly_available(
            job,
            employer_is_active=employer.is_active,
        ):
            raise EngagementJobNotFoundError(
                "Job not found"
            )

        return job

    # ========================================
    # Save a job
    # ========================================

    def save_job(
        self,
        user_id: int,
        job_id: int,
        shown_list_id: int | None = None,
    ) -> SavedJobStateResponse:

        try:

            job = self._lock_public_job(
                user_id, job_id
            )

            if job.employer_id == user_id:
                raise EngagementPermissionError(
                    "You cannot save your own job"
                )

            existing = self.saved_jobs.get(
                user_id,
                job_id,
                for_update=True,
            )

            changed = existing is None

            if changed:

                self.saved_jobs.create(
                    user_id=user_id,
                    job_id=job_id,
                )

                self.interactions.create(
                    user_id=user_id,
                    job_id=job_id,
                    interaction_type="save",
                    source="bookmark",
                )

                mark_choice(
                    self.db,
                    user_id=user_id,
                    shown_list_id=shown_list_id,
                    job_id=job_id,
                    choice="save",
                )

            response = SavedJobStateResponse(
                job_id=job_id,
                saved=True,
                changed=changed,
            )

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Unsave a job
    # ========================================

    def unsave_job(
        self,
        user_id: int,
        job_id: int,
    ) -> SavedJobStateResponse:

        try:

            # Unsave does not require a publicly
            # available job.

            self._require_active_user(
                user_id,
                for_update=True,
            )

            existing = self.saved_jobs.get(
                user_id,
                job_id,
                for_update=True,
            )

            changed = existing is not None

            if changed:

                self.saved_jobs.remove(existing)

                self.interactions.create(
                    user_id=user_id,
                    job_id=job_id,
                    interaction_type="unsave",
                    source="bookmark",
                )

            response = SavedJobStateResponse(
                job_id=job_id,
                saved=False,
                changed=changed,
            )

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Bookmark state
    # ========================================

    def get_saved_state(
        self,
        user_id: int,
        job_id: int,
    ) -> SavedJobStateResponse:

        self._require_active_user(user_id)

        saved = self.saved_jobs.get(
            user_id, job_id
        )

        return SavedJobStateResponse(
            job_id=job_id,
            saved=saved is not None,
            changed=False,
        )

    # ========================================
    # Saved jobs dashboard
    # ========================================

    def list_saved_jobs(
        self,
        user_id: int,
        *,
        available_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> SavedJobListResponse:

        self._require_active_user(user_id)

        rows, total = self.saved_jobs.list_by_user(
            user_id,
            available_only=available_only,
            page=page,
            page_size=page_size,
        )

        items = [
            SavedJobResponse(
                job_id=saved.job_id,
                saved_at=saved.saved_at,
                available=job is not None,
                job=(
                    JobPublicResponse.model_validate(job)
                    if job is not None else None
                ),
            )
            for saved, job in rows
        ]

        return SavedJobListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    # ========================================
    # Record client interaction
    # ========================================

    def record_interaction(
        self,
        user_id: int,
        request: InteractionCreateRequest,
    ) -> InteractionResponse:

        try:

            if (
                request.interaction_type
                not in self.CLIENT_EVENT_TYPES
            ):
                raise InvalidInteractionError(
                    "This interaction is server-managed"
                )

            if request.job_id is not None:

                job = self._lock_public_job(
                    user_id,
                    request.job_id,
                )

                if job.employer_id == user_id:
                    raise EngagementPermissionError(
                        "Cannot record worker interactions "
                        "for your own job"
                    )

            else:

                self._require_active_user(
                    user_id,
                    for_update=True,
                )

            interaction = self.interactions.create(
                user_id=user_id,
                job_id=request.job_id,
                interaction_type=(
                    request.interaction_type
                ),
                search_query=request.search_query,
                source=request.source,
                duration_seconds=(
                    request.duration_seconds
                ),
                event_metadata={
                    "origin": "client",
                },
            )

            mark_choice(
                self.db,
                user_id=user_id,
                shown_list_id=request.shown_list_id,
                job_id=request.job_id,
                choice=request.interaction_type,
                seconds=request.duration_seconds,
            )

            response = (
                InteractionResponse.model_validate(
                    interaction
                )
            )

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Interaction and search history
    # ========================================

    def list_interactions(
        self,
        user_id: int,
        *,
        interaction_type: InteractionType | None = None,
        searches_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> InteractionListResponse:

        self._require_active_user(user_id)

        events, total = self.interactions.list_by_user(
            user_id,
            interaction_type=interaction_type,
            searches_only=searches_only,
            page=page,
            page_size=page_size,
        )

        return InteractionListResponse(
            items=[
                InteractionResponse.model_validate(event)
                for event in events
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    # ========================================
    # Notifications
    # ========================================

    def list_notifications(
        self,
        user_id: int,
        *,
        unread_only: bool = False,
        notification_type: NotificationType | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> NotificationListResponse:

        self._require_active_user(user_id)

        notifications, total = (
            self.notifications.list_by_user(
                user_id,
                unread_only=unread_only,
                notification_type=notification_type,
                page=page,
                page_size=page_size,
            )
        )

        return NotificationListResponse(
            items=[
                NotificationResponse.model_validate(item)
                for item in notifications
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_notification(
        self,
        user_id: int,
        notification_id: int,
    ) -> NotificationResponse:

        self._require_active_user(user_id)

        notification = self.notifications.get_by_user(
            user_id,
            notification_id,
        )

        if notification is None:
            raise NotificationNotFoundError(
                "Notification not found"
            )

        return NotificationResponse.model_validate(
            notification
        )

    def get_unread_count(
        self,
        user_id: int,
    ) -> UnreadCountResponse:

        self._require_active_user(user_id)

        return UnreadCountResponse(
            unread_count=(
                self.notifications.count_unread(user_id)
            ),
        )

    # ========================================
    # Mark notification read or unread
    # ========================================

    def set_notification_read_state(
        self,
        user_id: int,
        notification_id: int,
        *,
        is_read: bool,
    ) -> NotificationResponse:

        try:

            self._require_active_user(
                user_id,
                for_update=True,
            )

            notification = (
                self.notifications.get_by_user(
                    user_id,
                    notification_id,
                    for_update=True,
                )
            )

            if notification is None:
                raise NotificationNotFoundError(
                    "Notification not found"
                )

            self.notifications.set_read_state(
                notification,
                is_read=is_read,
            )

            response = (
                NotificationResponse.model_validate(
                    notification
                )
            )

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Mark all notifications read
    # ========================================

    def mark_all_notifications_read(
        self,
        user_id: int,
    ) -> NotificationBulkReadResponse:

        try:

            self._require_active_user(
                user_id,
                for_update=True,
            )

            updated = self.notifications.mark_all_read(
                user_id
            )

            response = NotificationBulkReadResponse(
                updated_count=updated,
            )

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise
