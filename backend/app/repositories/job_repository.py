
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    select,
    func,
    or_,
)

from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.user import User

from app.schemas.job import (
    JobCreateRequest,
    JobUpdateRequest,
    JobSearchRequest,
    JobStatus,
    ModerationStatus,
)


class JobRepository:

    CONTENT_FIELDS = frozenset({
        "title",
        "description",
        "category",
        "subcategory",
        "wage_amount",
        "wage_type",
        "currency",
        "workers_required",
        "experience_required",
        "required_skills",
        "location",
        "city",
        "state",
        "country",
        "latitude",
        "longitude",
        "language",
        "expires_at",
    })

    LIFECYCLE_FIELDS = frozenset({
        "status",
        "published_at",
        "expires_at",
    })

    MODERATION_FIELDS = frozenset({
        "moderation_status",
        "risk_score",
        "risk_reason",
        "moderation_reason",
    })

    VALID_STATUSES = frozenset({
        "draft",
        "open",
        "closed",
        "cancelled",
        "filled",
    })

    VALID_MODERATION_STATUSES = frozenset({
        "pending",
        "approved",
        "flagged",
        "rejected",
    })

    def __init__(self, db: Session):

        self.db = db

    # ========================================
    # Date and time utilities
    # ========================================

    @staticmethod
    def utc_now() -> datetime:

        return datetime.now(
            timezone.utc
        ).replace(tzinfo=None)

    @staticmethod
    def to_naive_utc(
        value: datetime | None,
    ) -> datetime | None:

        if value is None:
            return None

        if (
            value.tzinfo is None
            or value.utcoffset() is None
        ):

            raise ValueError(
                "Timezone-aware datetime required"
            )

        return value.astimezone(
            timezone.utc
        ).replace(tzinfo=None)

    # ========================================
    # Pagination validation
    # ========================================

    @staticmethod
    def validate_pagination(
        page: int,
        page_size: int,
    ) -> None:

        if type(page) is not int:

            raise ValueError(
                "Page must be an integer"
            )

        if type(page_size) is not int:

            raise ValueError(
                "Page size must be an integer"
            )

        if not 1 <= page <= 1_000_000:

            raise ValueError(
                "Page must be between 1 and 1000000"
            )

        if not 1 <= page_size <= 100:

            raise ValueError(
                "Page size must be between 1 and 100"
            )

    # ========================================
    # Create a draft job
    # ========================================

    def create(
        self,
        *,
        employer_id: int,
        request: JobCreateRequest,
    ) -> Job:

        data = request.model_dump()

        data["expires_at"] = self.to_naive_utc(
            data.get("expires_at")
        )

        job = Job(
            employer_id=employer_id,
            **data,
            status="draft",
            moderation_status="pending",
            risk_score=None,
            risk_reason=None,
            published_at=None,
        )

        self.db.add(job)

        self.db.flush()

        self.db.refresh(job)

        return job

    # ========================================
    # Retrieve job by ID
    # ========================================

    def get_by_id(
        self,
        job_id: int,
        *,
        for_update: bool = False,
    ) -> Job | None:

        statement = select(Job).where(
            Job.id == job_id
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

    # ========================================
    # Retrieve an employer-owned job
    # ========================================

    def get_by_employer(
        self,
        employer_id: int,
        job_id: int,
        *,
        for_update: bool = False,
    ) -> Job | None:

        statement = select(Job).where(
            Job.id == job_id,
            Job.employer_id == employer_id,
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

    # ========================================
    # Shared public eligibility conditions
    # ========================================

    @classmethod
    def public_conditions(
        cls,
        now: datetime,
    ) -> tuple:

        return (
            Job.status == "open",

            Job.moderation_status == "approved",

            Job.published_at.is_not(None),

            Job.published_at <= now,

            or_(
                Job.expires_at.is_(None),
                Job.expires_at > now,
            ),

            Job.employer.has(
                User.is_active.is_(True)
            ),
        )

    # ========================================
    # Retrieve a discoverable public job
    # ========================================

    def get_public_job(
        self,
        job_id: int,
    ) -> Job | None:

        now = self.utc_now()

        statement = select(Job).where(
            Job.id == job_id,
            *self.public_conditions(now),
        )

        return self.db.scalar(statement)

    # ========================================
    # Apply validated field changes
    # ========================================

    def _apply_updates(
        self,
        job: Job,
        updates: dict,
        *,
        allowed_fields: frozenset[str],
    ) -> Job:

        invalid_fields = (
            set(updates) - allowed_fields
        )

        if invalid_fields:

            raise ValueError(
                "Unsupported job fields: "
                + ", ".join(sorted(invalid_fields))
            )

        if not updates:

            return job

        for field, value in updates.items():

            setattr(
                job,
                field,
                value,
            )

        self.db.flush()

        self.db.refresh(job)

        return job

    # ========================================
    # Update ordinary job content
    # ========================================

    def update(
        self,
        job: Job,
        request: JobUpdateRequest,
    ) -> Job:

        updates = request.model_dump(
            exclude_unset=True
        )

        if "expires_at" in updates:

            updates["expires_at"] = (
                self.to_naive_utc(
                    updates["expires_at"]
                )
            )

        return self._apply_updates(
            job,
            updates,
            allowed_fields=self.CONTENT_FIELDS,
        )

    # ========================================
    # Internal lifecycle persistence
    # ========================================

    def update_lifecycle(
        self,
        job: Job,
        updates: dict,
    ) -> Job:

        updates = dict(updates)

        if "status" in updates:

            if (
                updates["status"]
                not in self.VALID_STATUSES
            ):

                raise ValueError(
                    "Invalid job status"
                )

        for field in (
            "published_at",
            "expires_at",
        ):

            if field in updates:

                updates[field] = (
                    self.to_naive_utc(
                        updates[field]
                    )
                )

        return self._apply_updates(
            job,
            updates,
            allowed_fields=(
                self.LIFECYCLE_FIELDS
            ),
        )

    # ========================================
    # Internal moderation persistence
    # ========================================

    def update_moderation(
        self,
        job: Job,
        updates: dict,
    ) -> Job:

        if "moderation_status" in updates:

            if (
                updates["moderation_status"]
                not in self.VALID_MODERATION_STATUSES
            ):

                raise ValueError(
                    "Invalid moderation status"
                )

        return self._apply_updates(
            job,
            updates,
            allowed_fields=(
                self.MODERATION_FIELDS
            ),
        )

    # ========================================
    # List employer-owned jobs
    # ========================================

    def list_by_employer(
        self,
        employer_id: int,
        *,
        status: JobStatus | None = None,
        moderation_status: (
            ModerationStatus | None
        ) = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Job], int]:

        self.validate_pagination(
            page,
            page_size,
        )

        conditions = [
            Job.employer_id == employer_id
        ]

        if status is not None:

            if status not in self.VALID_STATUSES:

                raise ValueError(
                    "Invalid job status"
                )

            conditions.append(
                Job.status == status
            )

        if moderation_status is not None:

            if (
                moderation_status
                not in self.VALID_MODERATION_STATUSES
            ):

                raise ValueError(
                    "Invalid moderation status"
                )

            conditions.append(
                Job.moderation_status
                == moderation_status
            )

        count_statement = (
            select(func.count())
            .select_from(Job)
            .where(*conditions)
        )

        total = (
            self.db.scalar(count_statement)
            or 0
        )

        statement = (
            select(Job)
            .where(*conditions)
            .order_by(
                Job.created_at.desc(),
                Job.id.desc(),
            )
            .offset(
                (page - 1) * page_size
            )
            .limit(page_size)
        )

        jobs = list(
            self.db.scalars(statement).all()
        )

        return jobs, total

    # ========================================
    # Count employer-owned jobs
    # ========================================

    def count_by_employer(
        self,
        employer_id: int,
    ) -> int:

        statement = (
            select(func.count())
            .select_from(Job)
            .where(
                Job.employer_id == employer_id
            )
        )

        return self.db.scalar(statement) or 0

    # ========================================
    # Search and filter public jobs
    # ========================================

    def list_public_jobs(
        self,
        request: JobSearchRequest,
    ) -> tuple[list[Job], int]:

        now = self.utc_now()

        conditions = list(
            self.public_conditions(now)
        )

        # Keyword matching.

        if request.search:

            search = request.search.lower()

            conditions.append(
                or_(
                    func.lower(
                        Job.title
                    ).contains(
                        search,
                        autoescape=True,
                    ),

                    func.lower(
                        Job.description
                    ).contains(
                        search,
                        autoescape=True,
                    ),

                    func.lower(
                        Job.category
                    ).contains(
                        search,
                        autoescape=True,
                    ),

                    func.lower(
                        Job.subcategory
                    ).contains(
                        search,
                        autoescape=True,
                    ),

                    func.lower(
                        Job.required_skills
                    ).contains(
                        search,
                        autoescape=True,
                    ),
                )
            )

        # Structured text filters.

        text_filters = {
            "category": Job.category,
            "subcategory": Job.subcategory,
            "city": Job.city,
            "state": Job.state,
        }

        for field, column in (
            text_filters.items()
        ):

            value = getattr(
                request,
                field,
            )

            if value is not None:

                conditions.append(
                    func.lower(column)
                    == value.lower()
                )

        # Wage unit filter.

        if request.wage_type is not None:

            conditions.append(
                Job.wage_type
                == request.wage_type
            )

            # Initial marketplace supports INR.

            conditions.append(
                Job.currency == "INR"
            )

        # Wage amount filters.

        if request.min_wage is not None:

            conditions.append(
                Job.wage_amount
                >= request.min_wage
            )

        if request.max_wage is not None:

            conditions.append(
                Job.wage_amount
                <= request.max_wage
            )

        # Experience filter.

        if (
            request.max_experience_required
            is not None
        ):

            conditions.append(
                Job.experience_required
                <= request.max_experience_required
            )

        # Language filter.

        if request.language is not None:

            conditions.append(
                Job.language == request.language
            )

        # Deterministic sorting.

        ordering = {
            "newest": (
                Job.published_at.desc(),
                Job.id.desc(),
            ),

            "oldest": (
                Job.published_at.asc(),
                Job.id.asc(),
            ),

            "wage_high": (
                Job.wage_amount.desc(),
                Job.id.desc(),
            ),

            "wage_low": (
                Job.wage_amount.asc(),
                Job.id.asc(),
            ),
        }

        # Count all matching jobs before pagination.

        count_statement = (
            select(func.count())
            .select_from(Job)
            .where(*conditions)
        )

        total = (
            self.db.scalar(count_statement)
            or 0
        )

        # Retrieve the requested page.

        statement = (
            select(Job)
            .where(*conditions)
            .order_by(
                *ordering[request.sort_by]
            )
            .offset(
                (request.page - 1)
                * request.page_size
            )
            .limit(request.page_size)
        )

        jobs = list(
            self.db.scalars(statement).all()
        )

        return jobs, total
    def list_for_moderation(
        self,
        *,
        moderation_status: ModerationStatus | None = None,
        status: JobStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Job], int]:

        self.validate_pagination(
            page,
            page_size,
        )

        conditions = []

        if moderation_status is not None:

            if (
                moderation_status
                not in self.VALID_MODERATION_STATUSES
            ):

                raise ValueError(
                    "Invalid moderation status"
                )

            conditions.append(
                Job.moderation_status
                == moderation_status
            )

        if status is not None:

            if status not in self.VALID_STATUSES:

                raise ValueError(
                    "Invalid job status"
                )

            conditions.append(
                Job.status == status
            )

        count_statement = (
            select(func.count())
            .select_from(Job)
            .where(*conditions)
        )

        total = (
            self.db.scalar(count_statement)
            or 0
        )

        statement = (
            select(Job)
            .where(*conditions)
            .order_by(
                Job.created_at.desc(),
                Job.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        return (
            list(self.db.scalars(statement).all()),
            total,
        )