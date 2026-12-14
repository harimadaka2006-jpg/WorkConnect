
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from sqlalchemy import delete

from app.database.connection import SessionLocal

from app.models.user import User
from app.models.job import Job
from app.models.indexing_task import IndexingTask

from app.repositories import (
    UserRepository,
    IndexingTaskRepository,
)

from app.schemas import (
    JobCreateRequest,
    JobUpdateRequest,
    JobPublishRequest,
    JobModerationRequest,
)

from app.services import JobService

from app.services.exceptions import (
    JobInvalidTransitionError,
    JobNotApprovedError,
    JobStaleContentError,
)


# ========================================
# Real committed fixtures
# ========================================

@pytest.fixture
def records():

    user_ids = []

    job_ids = []

    def setup(*, approved=True):

        with SessionLocal() as db:

            users = UserRepository(db)

            employer = users.create(
                full_name="Job Concurrency Employer",
                email=f"{uuid4().hex}@example.com",
                password_hash="test-only-hash",
            )

            admin = users.create(
                full_name="Job Concurrency Admin",
                email=f"{uuid4().hex}@example.com",
                password_hash="test-only-hash",
            )

            admin.is_admin = True

            employer_id = employer.id

            admin_id = admin.id

            user_ids.extend([
                employer_id,
                admin_id,
            ])

            db.commit()

            service = JobService(db)

            job = service.create_job(
                employer_id,

                JobCreateRequest(
                    title=(
                        f"Concurrency-{uuid4().hex}"
                    ),

                    description=(
                        "Agricultural workers required "
                        "for seasonal harvesting."
                    ),

                    wage_amount="600.00",

                    wage_type="daily",

                    location="Amaravati",
                ),
            )

            job_ids.append(job.id)

            if approved:

                job = service.moderate_job(
                    admin_id,
                    job.id,

                    JobModerationRequest(
                        moderation_status="approved",
                        expected_content_hash=(
                            job.content_hash
                        ),
                    ),
                )

            return (
                employer_id,
                admin_id,
                job,
            )

    try:

        yield setup

    finally:

        with SessionLocal() as db:

            # Delete only test-created records.

            if job_ids:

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
                    JobService(db)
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
# Test 1: Concurrent publication
# ========================================

def test_concurrent_publication(records):

    employer_id, _, job = records()

    def publish(service):

        try:

            service.publish_job(
                employer_id,
                job.id,
                JobPublishRequest(),
            )

            return "published"

        except JobInvalidTransitionError:

            return "conflict"

    results = run_concurrently(
        publish,
        publish,
    )

    assert sorted(results) == [
        "conflict",
        "published",
    ]

    with SessionLocal() as db:

        stored = JobService(db).get_job(
            employer_id,
            job.id,
        )

        assert stored.status == "open"

        tasks = IndexingTaskRepository(
            db
        ).list_by_job(job.id)

        assert len(tasks) == 1

        assert tasks[0].operation == "upsert"


# ========================================
# Test 2: Concurrent publication and edit
# ========================================

def test_concurrent_publish_and_edit(
    records,
):

    employer_id, _, job = records()

    def publish(service):

        try:

            service.publish_job(
                employer_id,
                job.id,
                JobPublishRequest(),
            )

            return "published"

        except JobNotApprovedError:

            return "not_approved"

    def edit(service):

        service.update_job(
            employer_id,
            job.id,

            JobUpdateRequest(
                wage_amount="900.00",
            ),
        )

        return "edited"

    publication, editing = run_concurrently(
        publish,
        edit,
    )

    assert publication in {
        "published",
        "not_approved",
    }

    assert editing == "edited"

    with SessionLocal() as db:

        stored = JobService(db).get_job(
            employer_id,
            job.id,
        )

        assert stored.status == "draft"

        assert stored.moderation_status == "pending"

        tasks = IndexingTaskRepository(
            db
        ).list_by_job(job.id)

        pending = [
            task
            for task in tasks
            if task.status == "pending"
        ]

        assert all(
            task.operation == "delete"
            for task in pending
        )

        if publication == "published":

            assert len(tasks) == 2

            assert tasks[0].status == "cancelled"

            assert tasks[1].operation == "delete"

        else:

            assert tasks == []


# ========================================
# Test 3: Concurrent moderation and edit
# ========================================

def test_concurrent_moderation_and_edit(
    records,
):

    employer_id, admin_id, job = records(
        approved=False
    )

    def approve(service):

        try:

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

            return "approved"

        except JobStaleContentError:

            return "stale"

    def edit(service):

        service.update_job(
            employer_id,
            job.id,

            JobUpdateRequest(
                description=(
                    "Updated requirements for "
                    "agricultural workers."
                )
            ),
        )

        return "edited"

    moderation, editing = run_concurrently(
        approve,
        edit,
    )

    assert moderation in {
        "approved",
        "stale",
    }

    assert editing == "edited"

    with SessionLocal() as db:

        stored = JobService(db).get_job(
            employer_id,
            job.id,
        )

        assert stored.status == "draft"

        assert stored.moderation_status == "pending"

        assert stored.content_hash != (
            job.content_hash
        )
