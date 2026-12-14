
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
    SavedJobRepository,
    InteractionRepository,
)

from app.schemas import (
    JobCreateRequest,
    JobModerationRequest,
    JobPublishRequest,
)

from app.services import (
    JobService,
    EngagementService,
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
                    full_name="Engagement Concurrency User",
                    email=f"{uuid4().hex}@example.com",
                    password_hash="test-only-hash",
                )

                user.is_admin = admin

                user_id = user.id

                user_ids.append(user_id)

                return user_id

            employer_id = create_user()

            admin_id = create_user(admin=True)

            worker_id = create_user()

            db.commit()

            service = JobService(db)

            job = service.create_job(
                employer_id,

                JobCreateRequest(
                    title=(
                        f"Engagement-{uuid4().hex}"
                    ),

                    description=(
                        "Workers required for "
                        "seasonal agricultural work."
                    ),

                    wage_amount="600.00",

                    wage_type="daily",

                    location="Amaravati",
                ),
            )

            job_ids.append(job.id)

            service.moderate_job(
                admin_id,
                job.id,

                JobModerationRequest(
                    moderation_status="approved",
                    expected_content_hash=job.content_hash,
                ),
            )

            job = service.publish_job(
                employer_id,
                job.id,
                JobPublishRequest(),
            )

            return worker_id, job.id

    try:

        yield setup

    finally:

        with SessionLocal() as db:

            if job_ids:

                db.execute(
                    delete(IndexingTask).where(
                        IndexingTask.job_id.in_(job_ids)
                    )
                )

                # Saved jobs use ON DELETE CASCADE.
                # Interaction job IDs use ON DELETE SET NULL.

                db.execute(
                    delete(Job).where(
                        Job.id.in_(job_ids)
                    )
                )

            if user_ids:

                # Delete test users only.
                # Their interaction records cascade.

                db.execute(
                    delete(User).where(
                        User.id.in_(user_ids)
                    )
                )

            db.commit()


# ========================================
# Concurrent execution helper
# ========================================

def run_concurrently(operation):

    barrier = Barrier(
        2,
        timeout=10,
    )

    def execute():

        with SessionLocal() as db:

            barrier.wait()

            return operation(
                EngagementService(db)
            )

    with ThreadPoolExecutor(
        max_workers=2
    ) as executor:

        first = executor.submit(execute)

        second = executor.submit(execute)

        return (
            first.result(timeout=90),
            second.result(timeout=90),
        )


# ========================================
# Test 1: Concurrent duplicate save
# ========================================

def test_concurrent_save_job(records):

    worker_id, job_id = records()

    def save(service):

        response = service.save_job(
            worker_id,
            job_id,
        )

        assert response.saved is True

        return response.changed

    results = run_concurrently(save)

    assert sorted(results) == [
        False,
        True,
    ]

    with SessionLocal() as db:

        saved = SavedJobRepository(db).get(
            worker_id,
            job_id,
        )

        assert saved is not None

        events, total = (
            InteractionRepository(db).list_by_user(
                worker_id,
                interaction_type="save",
            )
        )

        assert total == 1

        assert events[0].job_id == job_id


# ========================================
# Test 2: Concurrent duplicate unsave
# ========================================

def test_concurrent_unsave_job(records):

    worker_id, job_id = records()

    with SessionLocal() as db:

        EngagementService(db).save_job(
            worker_id,
            job_id,
        )

    def unsave(service):

        response = service.unsave_job(
            worker_id,
            job_id,
        )

        assert response.saved is False

        return response.changed

    results = run_concurrently(unsave)

    assert sorted(results) == [
        False,
        True,
    ]

    with SessionLocal() as db:

        saved = SavedJobRepository(db).get(
            worker_id,
            job_id,
        )

        assert saved is None

        events, total = (
            InteractionRepository(db).list_by_user(
                worker_id,
                interaction_type="unsave",
            )
        )

        assert total == 1

        assert events[0].job_id == job_id
