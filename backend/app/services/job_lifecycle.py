
from __future__ import annotations

from dataclasses import dataclass, field

from datetime import datetime, timezone

from types import MappingProxyType

from typing import Any

from app.models.job import Job

from app.schemas.job import (
    JobPublishRequest,
    JobStatusUpdateRequest,
    JobUpdateRequest,
)

from app.services.exceptions import (
    JobInactiveEmployerError,
    JobInvalidTransitionError,
    JobNotApprovedError,
    JobExpiredError,
    JobNotEditableError,
    JobNotAvailableError,
    JobPublicationError,
)


# ========================================
# Lifecycle configuration
# ========================================

TERMINAL_JOB_STATUSES = frozenset({
    "closed",
    "cancelled",
    "filled",
})


EDITABLE_JOB_STATUSES = frozenset({
    "draft",
    "open",
})


ALLOWED_JOB_TRANSITIONS = MappingProxyType({

    "draft": frozenset({
        "open",
        "cancelled",
    }),

    "open": frozenset({
        "closed",
        "cancelled",
        "filled",
    }),

    "closed": frozenset(),

    "cancelled": frozenset(),

    "filled": frozenset(),

})


# ========================================
# Content update plan
# ========================================

@dataclass
class JobEditPlan:

    content_updates: dict[str, Any] = field(
        default_factory=dict
    )

    lifecycle_updates: dict[str, Any] = field(
        default_factory=dict
    )

    moderation_updates: dict[str, Any] = field(
        default_factory=dict
    )

    requires_remoderation: bool = False

    @property
    def has_changes(self) -> bool:

        return bool(
            self.content_updates
            or self.lifecycle_updates
            or self.moderation_updates
        )


# ========================================
# Job lifecycle rules
# ========================================

class JobLifecycle:

    # ====================================
    # Time utilities
    # ====================================

    @staticmethod
    def utc_now() -> datetime:

        return datetime.now(timezone.utc)

    @staticmethod
    def as_utc(
        value: datetime,
    ) -> datetime:

        # Existing MySQL DATETIME values are
        # interpreted as naive UTC timestamps.

        if (
            value.tzinfo is None
            or value.utcoffset() is None
        ):

            return value.replace(
                tzinfo=timezone.utc
            )

        return value.astimezone(
            timezone.utc
        )

    @classmethod
    def resolve_now(
        cls,
        now: datetime | None = None,
    ) -> datetime:

        if now is None:

            return cls.utc_now()

        return cls.as_utc(now)

    # ====================================
    # Status helpers
    # ====================================

    @staticmethod
    def is_terminal(job: Job) -> bool:

        return (
            job.status
            in TERMINAL_JOB_STATUSES
        )

    @staticmethod
    def is_editable(job: Job) -> bool:

        return (
            job.status
            in EDITABLE_JOB_STATUSES
        )

    @classmethod
    def is_expired(
        cls,
        job: Job,
        *,
        now: datetime | None = None,
    ) -> bool:

        if job.expires_at is None:

            return False

        current_time = cls.resolve_now(now)

        expiration = cls.as_utc(
            job.expires_at
        )

        return expiration <= current_time

    # ====================================
    # Validate status transition
    # ====================================

    @staticmethod
    def validate_transition(
        current_status: str,
        target_status: str,
    ) -> None:

        if current_status not in (
            ALLOWED_JOB_TRANSITIONS
        ):

            raise JobInvalidTransitionError(
                "Unknown current job status"
            )

        allowed = ALLOWED_JOB_TRANSITIONS[
            current_status
        ]

        if target_status not in allowed:

            raise JobInvalidTransitionError(
                f"Cannot transition job from "
                f"{current_status} to "
                f"{target_status}"
            )

    # ====================================
    # Public job eligibility
    # ====================================

    @classmethod
    def is_publicly_available(
        cls,
        job: Job,
        *,
        employer_is_active: bool,
        now: datetime | None = None,
    ) -> bool:

        current_time = cls.resolve_now(now)

        if not employer_is_active:

            return False

        if job.status != "open":

            return False

        if job.moderation_status != "approved":

            return False

        if job.published_at is None:

            return False

        published_at = cls.as_utc(
            job.published_at
        )

        if published_at > current_time:

            return False

        if cls.is_expired(
            job,
            now=current_time,
        ):

            return False

        return True

    # ====================================
    # Application eligibility
    # ====================================

    @classmethod
    def ensure_accepting_applications(
        cls,
        job: Job,
        *,
        employer_is_active: bool,
        now: datetime | None = None,
    ) -> None:

        if not cls.is_publicly_available(
            job,
            employer_is_active=employer_is_active,
            now=now,
        ):

            raise JobNotAvailableError(
                "This job is not currently "
                "accepting applications"
            )

    # ====================================
    # Publication rules
    # ====================================

    @classmethod
    def prepare_publication(
        cls,
        job: Job,
        request: JobPublishRequest,
        *,
        employer_is_active: bool,
        now: datetime | None = None,
    ) -> dict[str, Any]:

        current_time = cls.resolve_now(now)

        if not employer_is_active:

            raise JobInactiveEmployerError(
                "Inactive employers cannot "
                "publish jobs"
            )

        cls.validate_transition(
            job.status,
            "open",
        )

        if job.moderation_status != "approved":

            raise JobNotApprovedError(
                "Job must be approved "
                "before publication"
            )

        # An omitted expiration preserves
        # the current job expiration.
        #
        # Explicit null removes expiration.

        if "expires_at" in request.model_fields_set:

            expiration = request.expires_at

        else:

            expiration = job.expires_at

        if expiration is not None:

            expiration = cls.as_utc(
                expiration
            )

            # Existing MySQL DATETIME columns
            # have second-level precision.

            expiration = expiration.replace(
                microsecond=0
            )

            if expiration <= current_time:

                raise JobExpiredError(
                    "Job expiration must be "
                    "in the future"
                )

        return {
            "status": "open",

            "published_at": current_time.replace(
                microsecond=0
            ),

            "expires_at": expiration,
        }

    # ====================================
    # Employer status changes
    # ====================================

    @classmethod
    def prepare_status_change(
        cls,
        job: Job,
        request: JobStatusUpdateRequest,
        *,
        employer_is_active: bool,
    ) -> dict[str, Any]:

        if not employer_is_active:

            raise JobInactiveEmployerError(
                "Inactive employers cannot "
                "change job status"
            )

        target_status = request.status

        cls.validate_transition(
            job.status,
            target_status,
        )

        return {
            "status": target_status,
        }

    # ====================================
    # Job edit rules
    # ====================================

    @classmethod
    def prepare_content_edit(
        cls,
        job: Job,
        request: JobUpdateRequest,
        *,
        employer_is_active: bool,
        now: datetime | None = None,
    ) -> JobEditPlan:

        if not employer_is_active:

            raise JobInactiveEmployerError(
                "Inactive employers cannot "
                "edit jobs"
            )

        if not cls.is_editable(job):

            raise JobNotEditableError(
                f"Jobs with status "
                f"{job.status} cannot be edited"
            )

        current_time = cls.resolve_now(now)

        requested_updates = request.model_dump(
            exclude_unset=True
        )

        actual_updates = {}

        for name, new_value in (
            requested_updates.items()
        ):

            old_value = getattr(
                job,
                name,
            )

            if name == "expires_at":

                if new_value is not None:

                    new_value = cls.as_utc(
                        new_value
                    ).replace(microsecond=0)

                    if new_value <= current_time:

                        raise JobExpiredError(
                            "Job expiration must "
                            "be in the future"
                        )

                if old_value is not None:

                    old_value = cls.as_utc(
                        old_value
                    )

            # Ignore fields whose normalized
            # values have not changed.

            if old_value != new_value:

                actual_updates[name] = new_value

        if not actual_updates:

            return JobEditPlan()

        # Initial release policy:
        #
        # All meaningful content changes
        # require fresh moderation, including
        # wage, location and expiration changes.

        lifecycle_updates = {}

        moderation_updates = {
            "moderation_status": "pending",
            "risk_score": None,
            "risk_reason": None,
        }

        if job.status == "open":

            lifecycle_updates = {
                "status": "draft",
                "published_at": None,
            }

        return JobEditPlan(
            content_updates=actual_updates,

            lifecycle_updates=lifecycle_updates,

            moderation_updates=moderation_updates,

            requires_remoderation=True,
        )

    # ====================================
    # Moderation visibility changes
    # ====================================

    @staticmethod
    def prepare_moderation_lifecycle(
        job: Job,
        moderation_status: str,
    ) -> dict[str, Any]:

        valid_statuses = {
            "pending",
            "approved",
            "flagged",
            "rejected",
        }

        if moderation_status not in valid_statuses:

            raise JobPublicationError(
                "Invalid moderation status"
            )

        # A job that loses moderation approval
        # must be removed from public discovery.
        #
        # Approval alone must never publish
        # a draft job automatically.

        if (
            job.status == "open"
            and moderation_status != "approved"
        ):

            return {
                "status": "draft",
                "published_at": None,
            }

        return {}
