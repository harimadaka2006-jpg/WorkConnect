
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.job import Job
from app.models.user import User

from app.repositories import (
    ApplicationRepository,
    JobRepository,
    NotificationRepository,
    IndexingTaskRepository,
)

from app.schemas.application import (
    ApplicationBase,
    ApplicationCreateRequest,
    ApplicationReviewRequest,
    ApplicationResponse,
    ApplicationListResponse,
    EmployerApplicationResponse,
    EmployerApplicationListResponse,
    ApplicationJobState,
    ApplicationStatus,
    RecruitmentSummaryResponse,
)

from app.schemas.job import JobPublicResponse

from app.services.training_data_service import mark_choice
from app.services.application_lifecycle import (
    ApplicationLifecycle,
)

from app.services.job_lifecycle import JobLifecycle

from app.services.job_content import (
    calculate_job_content_hash,
)

from app.services.email_verification_service import ensure_email_verified
from app.services.exceptions import (
    ApplicationNotFoundError,
    ApplicationJobNotFoundError,
    ApplicationAccountNotFoundError,
    ApplicationPermissionError,
    ApplicationInactiveAccountError,
    DuplicateApplicationError,
    SelfApplicationError,
    ApplicationUnavailableError,
    RecruitmentCapacityError,
)

from app.repositories.interaction_repository import (
    InteractionRepository,
)


class ApplicationService:

    def __init__(self, db: Session):

        self.db = db

        self.applications = ApplicationRepository(db)

        self.jobs = JobRepository(db)

        self.notifications = NotificationRepository(db)

        self.indexing = IndexingTaskRepository(db)

        self.interactions = InteractionRepository(db)
    # ========================================
    # Account and authorization helpers
    # ========================================

    def _get_account(
        self,
        user_id: int,
        *,
        for_update: bool = False,
    ) -> User:

        statement = (
            select(User)
            .where(User.id == user_id)
            .execution_options(
                populate_existing=True
            )
        )

        if for_update:

            statement = statement.with_for_update()

        user = self.db.scalar(statement)

        if user is None:

            raise ApplicationAccountNotFoundError(
                "Account not found"
            )

        return user

    @staticmethod
    def _ensure_active(user: User) -> None:

        if not user.is_active:

            raise ApplicationInactiveAccountError(
                "Account is inactive"
            )

    def _require_active_account(
        self,
        user_id: int,
    ) -> User:

        user = self._get_account(user_id)

        self._ensure_active(user)

        return user

    def _lock_accounts(
        self,
        *user_ids: int,
    ) -> dict[int, User]:

        # Lock account rows in ascending ID order
        # before acquiring job and application locks.

        return {
            user_id: self._get_account(
                user_id,
                for_update=True,
            )
            for user_id in sorted(set(user_ids))
        }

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

            raise ApplicationJobNotFoundError(
                "Job not found"
            )

        return job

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

            raise ApplicationJobNotFoundError(
                "Job not found"
            )

        return job

    def _require_application(
        self,
        application_id: int,
        *,
        for_update: bool = False,
    ) -> Application:

        application = self.applications.get_by_id(
            application_id,
            for_update=for_update,
        )

        if application is None:

            raise ApplicationNotFoundError(
                "Application not found"
            )

        return application

    @staticmethod
    def _ensure_applicant(
        application: Application,
        applicant_id: int,
    ) -> None:

        if application.applicant_id != applicant_id:

            raise ApplicationNotFoundError(
                "Application not found"
            )

    @staticmethod
    def _ensure_application_job(
        application: Application,
        job_id: int,
    ) -> None:

        if application.job_id != job_id:

            raise ApplicationNotFoundError(
                "Application not found"
            )

    # ========================================
    # Availability and response helpers
    # ========================================

    @staticmethod
    def _ensure_job_available(
        job: Job,
        employer: User,
    ) -> None:

        if not JobLifecycle.is_publicly_available(
            job,
            employer_is_active=employer.is_active,
        ):

            raise ApplicationUnavailableError(
                "This job is not currently "
                "accepting applications"
            )

    @staticmethod
    def _shared_phone(
        application: Application,
        user: User,
    ) -> str | None:

        # Phone numbers are exchanged between the
        # employer and the worker only after hiring.

        if application.status != "accepted":
            return None

        return user.phone

    @staticmethod
    def _job_state(job: Job) -> ApplicationJobState:

        if JobLifecycle.is_terminal(job):
            return job.status

        if JobLifecycle.is_publicly_available(
            job,
            employer_is_active=job.employer.is_active,
        ):
            return "open"

        if (
            job.status == "open"
            and JobLifecycle.is_expired(job)
        ):
            return "expired"

        return "unavailable"

    @staticmethod
    def _applicant_job(
        job: Job,
    ) -> JobPublicResponse | None:

        # Applicants keep seeing a job after it closes,
        # but never content that moderation has not
        # approved.

        if job.moderation_status != "approved":
            return None

        return JobPublicResponse.model_validate(job)

    @staticmethod
    def _base_fields(
        application: Application,
    ) -> dict:

        return ApplicationBase.model_validate(
            application
        ).model_dump()

    @classmethod
    def _response(
        cls,
        application: Application,
    ) -> ApplicationResponse:

        # Callers must check that the application
        # belongs to the requesting worker first.

        return ApplicationResponse(
            **cls._base_fields(application),
            employer_phone=cls._shared_phone(
                application,
                application.job.employer,
            ),
            job=cls._applicant_job(application.job),
            job_state=cls._job_state(application.job),
        )

    @classmethod
    def _list_response(
        cls,
        applications: list[Application],
        total: int,
        page: int,
        page_size: int,
    ) -> ApplicationListResponse:

        return ApplicationListResponse(
            items=[
                cls._response(application)
                for application in applications
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    @classmethod
    def _employer_response(
        cls,
        application: Application,
    ) -> EmployerApplicationResponse:

        # Callers must check job ownership first:
        # this response names the applicant, and
        # includes their phone number once accepted.

        return EmployerApplicationResponse(
            **cls._base_fields(application),
            applicant_name=application.applicant.full_name,
            applicant_phone=cls._shared_phone(
                application,
                application.applicant,
            ),
        )

    @staticmethod
    def _is_duplicate_error(
        error: IntegrityError,
    ) -> bool:

        args = getattr(
            error.orig,
            "args",
            (),
        )

        return bool(
            args and args[0] == 1062
        )

    # ========================================
    # Notification helpers
    # ========================================

    def _notify_received(
        self,
        application: Application,
        job: Job,
    ) -> None:

        self.notifications.create(
            user_id=job.employer_id,
            notification_type="application_received",
            title="New job application",
            message=(
                f"You received a new application "
                f"for {job.title}."
            ),
            payload={
                "job_id": job.id,
                "application_id": application.id,
                "applicant_id": application.applicant_id,
            },
        )

    def _notify_review(
        self,
        application: Application,
        job: Job,
    ) -> None:

        status = application.status

        titles = {
            "shortlisted": "Application shortlisted",
            "accepted": "Application accepted",
            "rejected": "Application rejected",
        }

        self.notifications.create(
            user_id=application.applicant_id,
            notification_type=f"application_{status}",
            title=titles[status],
            message=(
                f"Your application for {job.title} "
                f"has been {status}."
            ),
            payload={
                "job_id": job.id,
                "application_id": application.id,
                "status": status,
            },
        )

    def _notify_withdrawal(
        self,
        application: Application,
        job: Job,
    ) -> None:

        self.notifications.create(
            user_id=job.employer_id,
            notification_type="application_withdrawn",
            title="Application withdrawn",
            message=(
                f"An applicant withdrew their "
                f"application for {job.title}."
            ),
            payload={
                "job_id": job.id,
                "application_id": application.id,
            },
        )

    # ========================================
    # Worker applies for a job
    # ========================================

    def apply_for_job(
        self,
        applicant_id: int,
        job_id: int,
        request: ApplicationCreateRequest,
    ) -> ApplicationResponse:

        try:

            # Initial read identifies the employer.
            # Re-read using locks before validation.

            initial_job = self._require_job(job_id)

            accounts = self._lock_accounts(
                applicant_id,
                initial_job.employer_id,
            )

            applicant = accounts[applicant_id]

            self._ensure_active(applicant)

            ensure_email_verified(self.db, applicant)

            job = self._require_job(
                job_id,
                for_update=True,
            )

            employer = accounts[job.employer_id]

            if applicant_id == job.employer_id:

                raise SelfApplicationError(
                    "You cannot apply for your own job"
                )

            self._ensure_job_available(
                job,
                employer,
            )

            existing = (
                self.applications
                .get_by_job_and_applicant(
                    job.id,
                    applicant_id,
                    for_update=True,
                )
            )

            if existing is not None:

                raise DuplicateApplicationError(
                    "You have already applied "
                    "for this job"
                )

            accepted = (
                self.applications
                .count_accepted_for_update(job.id)
            )

            if accepted >= job.workers_required:

                raise RecruitmentCapacityError(
                    "All hiring positions are filled"
                )

            application = self.applications.create(
                job_id=job.id,
                applicant_id=applicant_id,
                cover_message=request.cover_message,
            )

            self._notify_received(
                application,
                job,
            )

            self.interactions.create(
                user_id=applicant_id,
                job_id=job.id,
                interaction_type="apply",
                source="application",
                event_metadata={
                    "application_id": application.id,
                },
            )

            mark_choice(
                self.db,
                user_id=applicant_id,
                shown_list_id=request.shown_list_id,
                job_id=job.id,
                choice="apply",
            )

            response = self._response(application)

            self.db.commit()

            return response

        except IntegrityError as error:

            self.db.rollback()

            if self._is_duplicate_error(error):

                raise DuplicateApplicationError(
                    "You have already applied "
                    "for this job"
                ) from error

            raise

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Worker application history
    # ========================================

    def list_my_applications(
        self,
        applicant_id: int,
        *,
        status: ApplicationStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> ApplicationListResponse:

        self._require_active_account(applicant_id)

        applications, total = (
            self.applications.list_by_applicant(
                applicant_id,
                status=status,
                page=page,
                page_size=page_size,
            )
        )

        return self._list_response(
            applications,
            total,
            page,
            page_size,
        )

    def get_my_application(
        self,
        applicant_id: int,
        application_id: int,
    ) -> ApplicationResponse:

        self._require_active_account(applicant_id)

        application = self._require_application(
            application_id
        )

        self._ensure_applicant(
            application,
            applicant_id,
        )

        return self._response(application)

    # ========================================
    # Withdraw application
    # ========================================

    def withdraw_application(
        self,
        applicant_id: int,
        application_id: int,
    ) -> ApplicationResponse:

        try:

            initial = self._require_application(
                application_id
            )

            self._ensure_applicant(
                initial,
                applicant_id,
            )

            initial_job = self._require_job(
                initial.job_id
            )

            accounts = self._lock_accounts(
                applicant_id,
                initial_job.employer_id,
            )

            self._ensure_active(
                accounts[applicant_id]
            )

            job = self._require_job(
                initial.job_id,
                for_update=True,
            )

            application = self._require_application(
                application_id,
                for_update=True,
            )

            self._ensure_applicant(
                application,
                applicant_id,
            )

            self._ensure_application_job(
                application,
                job.id,
            )

            ApplicationLifecycle.validate_withdrawal(
                application.status
            )

            self.applications.withdraw(application)

            self._notify_withdrawal(
                application,
                job,
            )

            self.interactions.create(
                user_id=applicant_id,
                job_id=job.id,
                interaction_type="withdraw",
                source="application",
                event_metadata={
                    "application_id": application.id,
                },
            )
            
            response = self._response(application)

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Employer applicant listings
    # ========================================

    def list_job_applications(
        self,
        employer_id: int,
        job_id: int,
        *,
        status: ApplicationStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> EmployerApplicationListResponse:

        self._require_active_account(employer_id)

        self._require_owned_job(
            employer_id,
            job_id,
        )

        applications, total = (
            self.applications.list_by_job(
                job_id,
                status=status,
                page=page,
                page_size=page_size,
            )
        )

        return EmployerApplicationListResponse(
            items=[
                self._employer_response(application)
                for application in applications
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_job_application(
        self,
        employer_id: int,
        job_id: int,
        application_id: int,
    ) -> EmployerApplicationResponse:

        self._require_active_account(employer_id)

        self._require_owned_job(
            employer_id,
            job_id,
        )

        application = self._require_application(
            application_id
        )

        self._ensure_application_job(
            application,
            job_id,
        )

        return self._employer_response(application)

    # ========================================
    # Automatically finish recruitment
    # ========================================

    def _finish_recruitment(
        self,
        job: Job,
    ) -> None:

        JobLifecycle.validate_transition(
            job.status,
            "filled",
        )

        self.jobs.update_lifecycle(
            job,
            {"status": "filled"},
        )

        # Remove job from future AI recommendations.

        self.indexing.enqueue(
            job_id=job.id,
            operation="delete",
            content_hash=calculate_job_content_hash(
                job
            ),
        )

        # Resolve remaining applications.
        # All positions are already occupied.

        unresolved = (
            self.applications
            .list_unresolved_for_update(job.id)
        )

        for application in unresolved:

            self.applications.update_review(
                application,
                status="rejected",
                employer_note=(
                    "All available positions "
                    "have been filled."
                ),
            )

            self._notify_review(
                application,
                job,
            )

        self.notifications.create(
            user_id=job.employer_id,
            notification_type="job_status",
            title="Recruitment completed",
            message=(
                f"All required workers have been "
                f"accepted for {job.title}."
            ),
            payload={
                "job_id": job.id,
                "status": "filled",
            },
        )

    # ========================================
    # Employer reviews an application
    # ========================================

    def review_application(
        self,
        employer_id: int,
        job_id: int,
        application_id: int,
        request: ApplicationReviewRequest,
    ) -> EmployerApplicationResponse:

        try:

            self._require_owned_job(
                employer_id,
                job_id,
            )

            initial = self._require_application(
                application_id
            )

            self._ensure_application_job(
                initial,
                job_id,
            )

            accounts = self._lock_accounts(
                employer_id,
                initial.applicant_id,
            )

            employer = accounts[employer_id]

            self._ensure_active(employer)

            job = self._require_owned_job(
                employer_id,
                job_id,
                for_update=True,
            )

            application = self._require_application(
                application_id,
                for_update=True,
            )

            self._ensure_application_job(
                application,
                job_id,
            )

            ApplicationLifecycle.validate_review(
                application.status,
                request.status,
            )

            # Rejection remains possible even when
            # recruitment is no longer open.
            #
            # Shortlisting and acceptance require
            # an eligible job and an active applicant.

            if request.status in {
                "shortlisted",
                "accepted",
            }:

                self._ensure_job_available(
                    job,
                    employer,
                )

                self._ensure_active(
                    accounts[application.applicant_id]
                )

            accepted_before = 0

            if request.status == "accepted":

                accepted_before = (
                    self.applications
                    .count_accepted_for_update(job.id)
                )

                if (
                    accepted_before
                    >= job.workers_required
                ):

                    raise RecruitmentCapacityError(
                        "All hiring positions are filled"
                    )

            self.applications.update_review(
                application,
                status=request.status,
                employer_note=request.employer_note,
            )

            self._notify_review(
                application,
                job,
            )

            if (
                request.status == "accepted"
                and accepted_before + 1
                == job.workers_required
            ):

                self._finish_recruitment(job)

            response = self._employer_response(application)

            self.db.commit()

            return response

        except Exception:

            self.db.rollback()

            raise

    # ========================================
    # Employer recruitment dashboard
    # ========================================

    def get_recruitment_summary(
        self,
        employer_id: int,
        job_id: int,
    ) -> RecruitmentSummaryResponse:

        self._require_active_account(employer_id)

        job = self._require_owned_job(
            employer_id,
            job_id,
        )

        counts = self.applications.count_by_status(
            job_id
        )

        remaining = max(
            0,
            job.workers_required - counts["accepted"],
        )

        return RecruitmentSummaryResponse(
            job_id=job.id,
            job_title=job.title,
            job_status=job.status,
            workers_required=job.workers_required,
            total_applications=sum(counts.values()),
            pending=counts["pending"],
            shortlisted=counts["shortlisted"],
            accepted=counts["accepted"],
            rejected=counts["rejected"],
            withdrawn=counts["withdrawn"],
            remaining_positions=remaining,
            hiring_complete=remaining == 0,
        )
