from __future__ import annotations

from sqlalchemy import select, func, and_
from sqlalchemy.orm import Session

from app.models.saved_job import SavedJob
from app.models.job import Job

from app.repositories.job_repository import (
    JobRepository,
)


class SavedJobRepository:

    def __init__(self, db: Session):
        self.db = db

    def get(
        self,
        user_id: int,
        job_id: int,
        *,
        for_update: bool = False,
    ) -> SavedJob | None:

        statement = select(SavedJob).where(
            SavedJob.user_id == user_id,
            SavedJob.job_id == job_id,
        )

        if for_update:
            statement = (
                statement.with_for_update()
                .execution_options(populate_existing=True)
            )

        return self.db.scalar(statement)

    def create(
        self,
        *,
        user_id: int,
        job_id: int,
    ) -> SavedJob:

        saved = SavedJob(
            user_id=user_id,
            job_id=job_id,
        )

        self.db.add(saved)
        self.db.flush()
        self.db.refresh(saved)

        return saved

    def remove(self, saved: SavedJob) -> None:

        self.db.delete(saved)
        self.db.flush()

    def list_by_user(
        self,
        user_id: int,
        *,
        available_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[SavedJob, Job | None]], int]:

        JobRepository.validate_pagination(
            page, page_size
        )

        now = JobRepository.utc_now()

        public_conditions = (
            JobRepository.public_conditions(now)
        )

        # Preserve bookmarks even when the
        # associated job becomes unavailable.
        #
        # Only join full job details when the
        # job is eligible for public discovery.

        join_condition = and_(
            SavedJob.job_id == Job.id,
            *public_conditions,
        )

        conditions = [
            SavedJob.user_id == user_id
        ]

        if available_only:
            conditions.append(Job.id.is_not(None))

        count_statement = (
            select(func.count())
            .select_from(SavedJob)
            .outerjoin(Job, join_condition)
            .where(*conditions)
        )

        total = self.db.scalar(
            count_statement
        ) or 0

        statement = (
            select(SavedJob, Job)
            .select_from(SavedJob)
            .outerjoin(Job, join_condition)
            .where(*conditions)
            .order_by(
                SavedJob.saved_at.desc(),
                SavedJob.job_id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        rows = self.db.execute(statement).all()

        return [
            (saved, job)
            for saved, job in rows
        ], total