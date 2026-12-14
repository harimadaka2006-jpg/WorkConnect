from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import select, update, delete
from sqlalchemy.orm import Session

from app.models.indexing_task import IndexingTask
from app.models.job_embedding import JobEmbedding


IndexOperation = Literal["upsert", "delete"]


class IndexingTaskRepository:

    def __init__(self, db: Session):

        self.db = db

    @staticmethod
    def utc_now() -> datetime:
        return datetime.now(
            timezone.utc
        ).replace(
            tzinfo=None,
            microsecond=0,
        )

    def get_by_id(
        self,
        task_id: int,
        *,
        for_update: bool = False,
    ) -> IndexingTask | None:

        statement = select(IndexingTask).where(
            IndexingTask.id == task_id
        )

        if for_update:

            statement = (
                statement.with_for_update()
                .execution_options(
                    populate_existing=True
                )
            )

        return self.db.scalar(statement)

    def list_by_job(
        self,
        job_id: int,
    ) -> list[IndexingTask]:

        statement = (
            select(IndexingTask)
            .where(IndexingTask.job_id == job_id)
            .order_by(IndexingTask.id.asc())
        )

        return list(
            self.db.scalars(statement).all()
        )

    def cancel_pending(
        self,
        job_id: int,
    ) -> int:

        statement = (
            update(IndexingTask)
            .where(
                IndexingTask.job_id == job_id,
                IndexingTask.status == "pending",
            )
            .values(
                status="cancelled",
                completed_at=self.utc_now(),
            )
            .execution_options(
                synchronize_session="fetch"
            )
        )

        result = self.db.execute(statement)

        return result.rowcount or 0

    def invalidate_embeddings(
        self,
        job_id: int,
    ) -> None:

        self.db.execute(
            delete(JobEmbedding).where(
                JobEmbedding.job_id == job_id
            )
        )

    def enqueue(
        self,
        *,
        job_id: int,
        operation: IndexOperation,
        content_hash: str,
    ) -> IndexingTask:

        if operation not in {"upsert", "delete"}:

            raise ValueError(
                "Invalid indexing operation"
            )

        if (
            len(content_hash) != 64
            or any(
                character not in "0123456789abcdef"
                for character in content_hash
            )
        ):

            raise ValueError(
                "Invalid content hash"
            )

        # The service must hold the job row lock
        # before calling this method.

        self.cancel_pending(job_id)

        if operation == "delete":

            self.invalidate_embeddings(job_id)

        task = IndexingTask(
            job_id=job_id,
            operation=operation,
            status="pending",
            content_hash=content_hash,
            attempts=0,
            max_attempts=3,
            available_at=self.utc_now(),
        )

        self.db.add(task)

        self.db.flush()

        self.db.refresh(task)

        return task