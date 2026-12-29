
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.user import User

from app.repositories import (
    JobRepository,
    IndexingTaskRepository,
)

from app.schemas.job import (
    JobCreateRequest,
    JobUpdateRequest,
    JobPublishRequest,
    JobStatusUpdateRequest,
    JobSearchRequest,
    JobModerationRequest,
    JobScreeningResult,
    JobResponse,
    JobPublicResponse,
    JobListResponse,
    EmployerJobListResponse,
    JobStatus,
    ModerationStatus,
)

from app.services.job_content import (
    calculate_job_content_hash,
)

from app.services.job_lifecycle import JobLifecycle
from app.services.training_data_service import TrainingDataService

from app.services.email_verification_service import ensure_email_verified
from app.services.exceptions import (
    JobNotFoundError,
    JobPermissionError,
    JobEmployerNotFoundError,
    JobInactiveEmployerError,
    JobInvalidTransitionError,
    JobPublicationError,
    JobStaleContentError,
    JobModerationConflictError,
)

from app.repositories.application_repository import (
    ApplicationRepository,
)

from app.services.exceptions import (
    JobNotEditableError,
)

class JobService:

    def __init__(self, db: Session):

        self.db = db

        self.jobs = JobRepository(db)

        self.indexing = IndexingTaskRepository(db)

        self.applications = ApplicationRepository(db)
    # ========================================
    # Account authorization
    # ========================================

    def _require_active_employer(
        self,
        employer_id: int,
        *,
        for_update: bool = False,
    ) -> User:

        statement = (
            select(User)
            .where(User.id == employer_id)
            .execution_options(
                populate_existing=True
            )
        )

        if for_update:

            statement = statement.with_for_update()

        employer = self.db.scalar(statement)

        if employer is None:

            raise JobEmployerNotFoundError(
                "Account not found"
            )

        if not employer.is_active:

            raise JobInactiveEmployerError(
                "Account is inactive"
            )

        return employer

    def _require_admin(
        self,
        admin_id: int,
        *,
        for_update: bool = False,
    ) -> User:

        user = self._require_active_employer(
            admin_id,
            for_update=for_update,
        )

        if not user.is_admin:

            raise JobPermissionError(
                "Administrator privileges required"
            )

        return user

    # ========================================
    # Job retrieval and authorization
    # ========================================

    def _require_owned_job(
        self,
        employer_id: int,
        job_id: int,
        *,
        for_update: bool = False,
    ) -> Job:

        job = self.jobs.get_by_employer(
            employer_id,
            job_id,
            for_update=for_update,
        )

        if job is None:

            raise JobNotFoundError(
                "Job not found"
            )

        return job

    def _require_job(
        self,
        job_id: int,
        *,
        for_update: bool = False,
    ) -> Job:

        job = self.jobs.get_by_id(
            job_id,
            for_update=for_update,
        )

        if job is None:

            raise JobNotFoundError(
                "Job not found"
            )

        return job

    # ========================================
    # Response and fingerprint helpers
    # ========================================

    @staticmethod
    def _response(job: Job) -> JobResponse:

        response = JobResponse.model_validate(job)

        response.content_hash = (
            calculate_job_content_hash(job)
        )

        return response

    @staticmethod
    def _ensure_current_content(
        job: Job,
        expected_hash: str | None,
    ) -> None:

        current_hash = (
            calculate_job_content_hash(job)
        )

        if (
            expected_hash is None
            or expected_hash != current_hash
        ):

            raise JobStaleContentError(
                "Job content has changed or its "
                "content hash was not supplied. "
                "Retrieve the latest job and retry."
            )

    def _enqueue_indexing(
        self,
        job: Job,
        operation: str,
    ) -> None:

        self.indexing.enqueue(
            job_id=job.id,
            operation=operation,
            content_hash=(
                calculate_job_content_hash(job)
            ),
        )

    # ========================================
    # Create draft
    # ========================================

    def create_job(
        self,
        employer_id: int,
        request: JobCreateRequest,
    ) -> JobResponse:

        try:

            employer = self._require_active_employer(
                employer_id,
                for_update=True,
            )

            ensure_email_verified(self.db, employer)

            job = self.jobs.create(
                employer_id=employer_id,
                request=request,
            )

            response = self._response(job)

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Retrieve owned job
    # ========================================

    def get_job(
        self,
        employer_id: int,
        job_id: int,
    ) -> JobResponse:

        self._require_active_employer(
            employer_id
        )

        job = self._require_owned_job(
            employer_id,
            job_id,
        )

        return self._response(job)

    # ========================================
    # Update job
    # ========================================

    def update_job(
        self,
        employer_id: int,
        job_id: int,
        request: JobUpdateRequest,
    ) -> JobResponse:

        try:

            employer = self._require_active_employer(
                employer_id,
                for_update=True,
            )

            job = self._require_owned_job(
                employer_id,
                job_id,
                for_update=True,
            )

            was_open = job.status == "open"

            plan = JobLifecycle.prepare_content_edit(
                job,
                request,
                employer_is_active=employer.is_active,
            )

            if plan.has_changes:

                accepted_count = (
                    self.applications
                    .count_accepted_for_update(job.id)
                )

                if accepted_count > 0:
                    raise JobNotEditableError(
                        "Job content cannot be changed "
                        "after workers have been accepted"
                    )

                if plan.content_updates:

                    content_updates = dict(
                        plan.content_updates
                    )

                    # Preserve coordinate-pair validation
                    # when only one coordinate changed.

                    if (
                            "latitude" in content_updates
                            or "longitude" in content_updates
                    ):
                        content_updates["latitude"] = (
                            request.latitude
                        )

                        content_updates["longitude"] = (
                            request.longitude
                        )

                    validated = (
                        JobUpdateRequest.model_validate(
                            content_updates
                        )
                    )

                    self.jobs.update(
                        job,
                        validated,
                    )

                if plan.lifecycle_updates:
                    self.jobs.update_lifecycle(
                        job,
                        plan.lifecycle_updates,
                    )

                if plan.moderation_updates:
                    self.jobs.update_moderation(
                        job,
                        {
                            **plan.moderation_updates,
                            "moderation_reason": None,
                        },
                    )

                if was_open:
                    self._enqueue_indexing(
                        job,
                        "delete",
                    )

            response = self._response(job)

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Publish approved draft
    # ========================================

    def publish_job(
        self,
        employer_id: int,
        job_id: int,
        request: JobPublishRequest,
    ) -> JobResponse:

        try:

            employer = self._require_active_employer(
                employer_id,
                for_update=True,
            )

            job = self._require_owned_job(
                employer_id,
                job_id,
                for_update=True,
            )

            if (
                "expires_at"
                in request.model_fields_set
            ):

                requested = request.expires_at

                existing = job.expires_at

                if requested is not None:

                    requested = (
                        JobLifecycle.as_utc(requested)
                        .replace(microsecond=0)
                    )

                if existing is not None:

                    existing = (
                        JobLifecycle.as_utc(existing)
                        .replace(microsecond=0)
                    )

                if requested != existing:

                    raise JobPublicationError(
                        "Update the job expiration "
                        "and obtain fresh approval "
                        "before publication"
                    )

            updates = (
                JobLifecycle.prepare_publication(
                    job,
                    request,
                    employer_is_active=employer.is_active,
                )
            )

            self.jobs.update_lifecycle(
                job,
                updates,
            )

            self._enqueue_indexing(
                job,
                "upsert",
            )

            response = self._response(job)

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Close or cancel job
    # ========================================

    def change_job_status(
        self,
        employer_id: int,
        job_id: int,
        request: JobStatusUpdateRequest,
    ) -> JobResponse:

        try:

            employer = self._require_active_employer(
                employer_id,
                for_update=True,
            )

            job = self._require_owned_job(
                employer_id,
                job_id,
                for_update=True,
            )

            if request.status == "filled":

                raise JobInvalidTransitionError(
                    "Filled status requires "
                    "recruitment validation"
                )

            was_open = job.status == "open"

            updates = (
                JobLifecycle.prepare_status_change(
                    job,
                    request,
                    employer_is_active=employer.is_active,
                )
            )

            self.jobs.update_lifecycle(
                job,
                updates,
            )

            if was_open:

                self._enqueue_indexing(
                    job,
                    "delete",
                )

            response = self._response(job)

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Employer listings
    # ========================================

    def list_employer_jobs(
        self,
        employer_id: int,
        *,
        status: JobStatus | None = None,
        moderation_status: ModerationStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> EmployerJobListResponse:

        self._require_active_employer(
            employer_id
        )

        jobs, total = self.jobs.list_by_employer(
            employer_id,
            status=status,
            moderation_status=moderation_status,
            page=page,
            page_size=page_size,
        )

        return EmployerJobListResponse(
            items=[
                self._response(job)
                for job in jobs
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    # ========================================
    # Public job details
    # ========================================

    def get_public_job(
        self,
        job_id: int,
    ) -> JobPublicResponse:

        job = self.jobs.get_public_job(
            job_id
        )

        if job is None:

            raise JobNotFoundError(
                "Job not found"
            )

        return JobPublicResponse.model_validate(
            job
        )

    # ========================================
    # Public search
    # ========================================

    def list_public_jobs(
        self,
        request: JobSearchRequest,
        *,
        viewer_id: int | None = None,
    ) -> JobListResponse:

        jobs, total = self.jobs.list_public_jobs(
            request
        )

        result = JobListResponse(
            items=[
                JobPublicResponse.model_validate(job)
                for job in jobs
            ],
            total=total,
            page=request.page,
            page_size=request.page_size,
        )

        filters = request.model_dump(
            mode="json",
            exclude_none=True,
            exclude={"search", "sort_by", "page", "page_size"},
        )

        # The plain list of newest jobs is not a search.

        if viewer_id is not None and (request.search or filters):

            first = (request.page - 1) * request.page_size + 1

            result.shown_list_id = TrainingDataService(
                self.db
            ).record_list(
                viewer_id,
                kind="browse",
                query=request.search,
                filters={
                    **filters,
                    "sort_by": request.sort_by,
                    "page": request.page,
                },
                results=[
                    (position, job, None)
                    for position, job in enumerate(
                        result.items,
                        first,
                    )
                    if job.employer_id != viewer_id
                ],
                candidates=total,
            )

        return result

    # ========================================
    # Administrator job listings
    # ========================================

    def list_admin_jobs(
        self,
        admin_id: int,
        *,
        status: JobStatus | None = None,
        moderation_status: ModerationStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> EmployerJobListResponse:

        self._require_admin(admin_id)

        jobs, total = self.jobs.list_for_moderation(
            status=status,
            moderation_status=moderation_status,
            page=page,
            page_size=page_size,
        )

        return EmployerJobListResponse(
            items=[
                self._response(job)
                for job in jobs
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_admin_job(
        self,
        admin_id: int,
        job_id: int,
    ) -> JobResponse:

        self._require_admin(admin_id)

        return self._response(
            self._require_job(job_id)
        )

    # ========================================
    # Administrator moderation
    # ========================================

    def moderate_job(
        self,
        admin_id: int,
        job_id: int,
        request: JobModerationRequest,
    ) -> JobResponse:

        try:

            self._require_admin(
                admin_id,
                for_update=True,
            )

            job = self._require_job(
                job_id,
                for_update=True,
            )

            if JobLifecycle.is_terminal(job):

                raise JobModerationConflictError(
                    "Terminal jobs cannot be moderated"
                )

            self._ensure_current_content(
                job,
                request.expected_content_hash,
            )

            was_open = job.status == "open"

            lifecycle_updates = (
                JobLifecycle.prepare_moderation_lifecycle(
                    job,
                    request.moderation_status,
                )
            )

            self.jobs.update_moderation(
                job,
                {
                    "moderation_status": (
                        request.moderation_status
                    ),
                    "moderation_reason": request.reason,
                },
            )

            if lifecycle_updates:

                self.jobs.update_lifecycle(
                    job,
                    lifecycle_updates,
                )

            if was_open and job.status != "open":

                self._enqueue_indexing(
                    job,
                    "delete",
                )

            response = self._response(job)

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Internal AI screening result integration
    # ========================================

    def apply_screening_result(
        self,
        job_id: int,
        result: JobScreeningResult,
    ) -> JobResponse:

        try:

            job = self._require_job(
                job_id,
                for_update=True,
            )

            self._ensure_current_content(
                job,
                result.expected_content_hash,
            )

            # Background AI screening cannot
            # overwrite an administrator decision.

            if (
                job.status != "draft"
                or job.moderation_status != "pending"
            ):

                raise JobModerationConflictError(
                    "Job is no longer awaiting screening"
                )

            self.jobs.update_moderation(
                job,
                {
                    "risk_score": result.risk_score,

                    "risk_reason": result.risk_reason,

                    "moderation_status": (
                        "flagged"
                        if result.flagged
                        else "pending"
                    ),
                },
            )

            response = self._response(job)

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise
