
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from sqlalchemy import delete

from app.database.connection import SessionLocal

from app.models.user import User
from app.models.job import Job
from app.models.application import Application
from app.models.indexing_task import IndexingTask

from app.repositories import (
    UserRepository,
    ApplicationRepository,
    IndexingTaskRepository,
)

from app.schemas import (
    JobCreateRequest,
    JobModerationRequest,
    JobPublishRequest,
    ApplicationCreateRequest,
    ApplicationReviewRequest,
)

from app.services import (
    JobService,
    ApplicationService,
)

from app.services.exceptions import (
    DuplicateApplicationError,
    ApplicationInvalidTransitionError,
    ApplicationUnavailableError,
    RecruitmentCapacityError,
)


# ========================================
# Real committed database fixtures
# ========================================

@pytest.fixture
def records():

    user_ids = []

    job_ids = []

    def setup():

        with SessionLocal() as db:

            repository = UserRepository(db)

            def create_user(*, admin=False):

                user = repository.create(
                    full_name="Recruitment Concurrency User",
                    email=f"{uuid4().hex}@example.com",
                    password_hash="test-only-hash",
                )

                user.is_admin = admin

                user_id = user.id

                user_ids.append(user_id)

                return user_id

            employer_id = create_user()

            admin_id = create_user(admin=True)

            worker_one = create_user()

            worker_two = create_user()

            db.commit()

            service = JobService(db)

            job = service.create_job(
                employer_id,

                JobCreateRequest(
                    title=(
                        f"Recruitment-{uuid4().hex}"
                    ),

                    description=(
                        "Workers required for "
                        "seasonal harvesting work."
                    ),

                    wage_amount="600.00",

                    wage_type="daily",

                    location="Amaravati",

                    workers_required=1,
                ),
            )

            job_ids.append(job.id)

            service.moderate_job(
                admin_id,
                job.id,

                JobModerationRequest(
                    moderation_status="approved",
                    expected_content_hash=(
                        job.content_hash
                    ),
                ),
            )

            job = service.publish_job(
                employer_id,
                job.id,
                JobPublishRequest(),
            )

            return (
                employer_id,
                worker_one,
                worker_two,
                job.id,
            )

    try:

        yield setup

    finally:

        with SessionLocal() as db:

            # Delete only records created
            # by this test fixture.

            if job_ids:

                db.execute(
                    delete(Application).where(
                        Application.job_id.in_(
                            job_ids
                        )
                    )
                )

                db.execute(
                    delete(IndexingTask).where(
                        IndexingTask.job_id.in_(
                            job_ids
                        )
                    )
                )

                db.execute(
                    delete(Job).where(
                        Job.id.in_(job_ids)
                    )
                )

            if user_ids:

                # Notifications are removed through
                # their existing CASCADE foreign key.

                db.execute(
                    delete(User).where(
                        User.id.in_(user_ids)
                    )
                )

            db.commit()


# ========================================
# Concurrent execution helper
# ========================================

def run_concurrently(first, second):

    barrier = Barrier(
        2,
        timeout=10,
    )

    def execute(operation):

        with SessionLocal() as db:

            barrier.wait()

            try:

                return operation(
                    ApplicationService(db)
                )

            except Exception:

                db.rollback()

                raise

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        first_future = executor.submit(
            execute,
            first,
        )

        second_future = executor.submit(
            execute,
            second,
        )

        return (
            first_future.result(timeout=90),
            second_future.result(timeout=90),
        )


# ========================================
# Test 1: Concurrent duplicate application
# ========================================

def test_concurrent_duplicate_application(
    records,
):

    employer_id, worker_id, _, job_id = records()

    def apply(service):

        try:

            service.apply_for_job(
                worker_id,
                job_id,
                ApplicationCreateRequest(),
            )

            return "created"

        except DuplicateApplicationError:

            return "duplicate"

    results = run_concurrently(
        apply,
        apply,
    )

    assert sorted(results) == [
        "created",
        "duplicate",
    ]

    with SessionLocal() as db:

        repository = ApplicationRepository(db)

        applications, total = (
            repository.list_by_job(job_id)
        )

        assert total == 1

        assert applications[0].applicant_id == (
            worker_id
        )

        assert applications[0].status == "pending"


# ========================================
# Test 2: Concurrent final-slot acceptance
# ========================================

def test_concurrent_acceptance_capacity(
    records,
):

    (
        employer_id,
        worker_one,
        worker_two,
        job_id,
    ) = records()

    with SessionLocal() as db:

        service = ApplicationService(db)

        first_application = service.apply_for_job(
            worker_one,
            job_id,
            ApplicationCreateRequest(),
        )

        second_application = service.apply_for_job(
            worker_two,
            job_id,
            ApplicationCreateRequest(),
        )

    def accept(application_id):

        def operation(service):

            try:

                service.review_application(
                    employer_id,
                    job_id,
                    application_id,

                    ApplicationReviewRequest(
                        status="accepted"
                    ),
                )

                return "accepted"

            except (
                ApplicationInvalidTransitionError,
                ApplicationUnavailableError,
                RecruitmentCapacityError,
            ):

                return "conflict"

        return operation

    results = run_concurrently(
        accept(first_application.id),
        accept(second_application.id),
    )

    assert sorted(results) == [
        "accepted",
        "conflict",
    ]

    with SessionLocal() as db:

        service = ApplicationService(db)

        summary = service.get_recruitment_summary(
            employer_id,
            job_id,
        )

        assert summary.accepted == 1

        assert summary.rejected == 1

        assert summary.remaining_positions == 0

        assert summary.job_status == "filled"

        assert summary.hiring_complete is True

        tasks = IndexingTaskRepository(
            db
        ).list_by_job(job_id)

        pending_tasks = [
            task
            for task in tasks
            if task.status == "pending"
        ]

        assert len(pending_tasks) == 1

        assert pending_tasks[0].operation == "delete"
