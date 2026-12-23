
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import select, func
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.sql.base import ExecutableOption

from app.models.application import Application
from app.models.job import Job
from app.models.user import User

from app.repositories.job_repository import JobRepository

from app.schemas.application import (
    ApplicationStatus,
)


class ApplicationRepository:

    def __init__(self, db: Session):

        self.db = db

    @staticmethod
    def utc_now() -> datetime:

        return datetime.now(timezone.utc).replace(
            tzinfo=None,
            microsecond=0,
        )

    def create(
        self,
        *,
        job_id: int,
        applicant_id: int,
        cover_message: str | None = None,
    ) -> Application:

        application = Application(
            job_id=job_id,
            applicant_id=applicant_id,
            cover_message=cover_message,
            status="pending",
            employer_note=None,
            reviewed_at=None,
        )

        self.db.add(application)
        self.db.flush()
        self.db.refresh(application)

        return application

    def get_by_id(
        self,
        application_id: int,
        *,
        for_update: bool = False,
    ) -> Application | None:

        statement = select(Application).where(
            Application.id == application_id
        )

        if for_update:

            statement = (
                statement.with_for_update()
                .execution_options(
                    populate_existing=True
                )
            )

        return self.db.scalar(statement)

    def get_by_job_and_applicant(
        self,
        job_id: int,
        applicant_id: int,
        *,
        for_update: bool = False,
    ) -> Application | None:

        statement = select(Application).where(
            Application.job_id == job_id,
            Application.applicant_id == applicant_id,
        )

        if for_update:

            statement = (
                statement.with_for_update()
                .execution_options(
                    populate_existing=True
                )
            )

        return self.db.scalar(statement)

    def update_review(
        self,
        application: Application,
        *,
        status: str,
        employer_note: str | None,
    ) -> Application:

        if status not in {
            "shortlisted",
            "accepted",
            "rejected",
        }:

            raise ValueError(
                "Invalid employer review status"
            )

        application.status = status

        application.employer_note = employer_note

        application.reviewed_at = self.utc_now()

        self.db.flush()
        self.db.refresh(application)

        return application

    def withdraw(
        self,
        application: Application,
    ) -> Application:

        application.status = "withdrawn"

        self.db.flush()
        self.db.refresh(application)

        return application

    def list_by_applicant(
        self,
        applicant_id: int,
        *,
        status: ApplicationStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Application], int]:

        conditions = [
            Application.applicant_id == applicant_id
        ]

        if status is not None:

            conditions.append(
                Application.status == status
            )

        return self._paginate(
            conditions,
            page=page,
            page_size=page_size,
            options=[
                joinedload(
                    Application.job,
                    innerjoin=True,
                )
                .joinedload(
                    Job.employer,
                    innerjoin=True,
                )
                .load_only(
                    User.phone,
                    User.is_active,
                )
            ],
        )

    def list_by_job(
        self,
        job_id: int,
        *,
        status: ApplicationStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Application], int]:

        conditions = [
            Application.job_id == job_id
        ]

        if status is not None:

            conditions.append(
                Application.status == status
            )

        return self._paginate(
            conditions,
            page=page,
            page_size=page_size,
            options=[
                joinedload(
                    Application.applicant,
                    innerjoin=True,
                ).load_only(
                    User.full_name,
                    User.phone,
                )
            ],
        )

    def _paginate(
        self,
        conditions: list,
        *,
        page: int,
        page_size: int,
        options: Sequence[ExecutableOption] = (),
    ) -> tuple[list[Application], int]:

        JobRepository.validate_pagination(
            page,
            page_size,
        )

        count_statement = (
            select(func.count())
            .select_from(Application)
            .where(*conditions)
        )

        total = self.db.scalar(
            count_statement
        ) or 0

        statement = (
            select(Application)
            .where(*conditions)
            .options(*options)
            .order_by(
                Application.created_at.desc(),
                Application.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        return (
            list(self.db.scalars(statement).all()),
            total,
        )

    def count_accepted_for_update(
        self,
        job_id: int,
    ) -> int:

        # Caller must already hold the job row lock.
        #
        # Use a locking read instead of a snapshot
        # count to see the current committed state.

        statement = (
            select(Application.id)
            .where(
                Application.job_id == job_id,
                Application.status == "accepted",
            )
            .order_by(Application.id)
            .with_for_update()
        )

        return len(
            self.db.scalars(statement).all()
        )

    def list_unresolved_for_update(
        self,
        job_id: int,
    ) -> list[Application]:

        # Caller must already hold the job row lock.

        statement = (
            select(Application)
            .where(
                Application.job_id == job_id,
                Application.status.in_(
                    ["pending", "shortlisted"]
                ),
            )
            .order_by(Application.id)
            .with_for_update()
            .execution_options(
                populate_existing=True
            )
        )

        return list(
            self.db.scalars(statement).all()
        )

    def count_by_status(
        self,
        job_id: int,
    ) -> dict[str, int]:

        counts = {
            "pending": 0,
            "shortlisted": 0,
            "accepted": 0,
            "rejected": 0,
            "withdrawn": 0,
        }

        statement = (
            select(
                Application.status,
                func.count(Application.id),
            )
            .where(
                Application.job_id == job_id
            )
            .group_by(Application.status)
        )

        for status, count in self.db.execute(statement):

            counts[status] = count

        return counts
