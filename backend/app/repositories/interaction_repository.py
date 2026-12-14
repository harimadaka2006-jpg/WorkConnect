from __future__ import annotations

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models.interaction import Interaction
from app.repositories.job_repository import JobRepository


class InteractionRepository:

    VALID_TYPES = frozenset({
        "view", "click", "save", "unsave",
        "apply", "withdraw", "search",
        "voice_search", "dismiss",
    })

    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        *,
        user_id: int,
        interaction_type: str,
        job_id: int | None = None,
        search_query: str | None = None,
        source: str | None = None,
        duration_seconds: int | None = None,
        event_metadata: dict | None = None,
    ) -> Interaction:

        if interaction_type not in self.VALID_TYPES:
            raise ValueError(
                "Invalid interaction type"
            )

        if interaction_type in {
            "search", "voice_search"
        }:
            if job_id is not None or not search_query:
                raise ValueError(
                    "Invalid search interaction"
                )
        elif job_id is None:
            raise ValueError(
                "Job interaction requires a job ID"
            )

        if search_query is not None:
            if len(search_query) > 500:
                raise ValueError(
                    "Search query is too long"
                )

        if source is not None and len(source) > 50:
            raise ValueError("Invalid interaction source")

        if duration_seconds is not None:
            if (
                type(duration_seconds) is not int
                or not 0 <= duration_seconds <= 86400
            ):
                raise ValueError("Invalid duration")

        interaction = Interaction(
            user_id=user_id,
            job_id=job_id,
            interaction_type=interaction_type,
            search_query=search_query,
            source=source,
            duration_seconds=duration_seconds,
            event_metadata=event_metadata,
        )

        self.db.add(interaction)
        self.db.flush()
        self.db.refresh(interaction)

        return interaction

    def list_by_user(
        self,
        user_id: int,
        *,
        interaction_type: str | None = None,
        searches_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Interaction], int]:

        JobRepository.validate_pagination(
            page, page_size
        )

        conditions = [
            Interaction.user_id == user_id
        ]

        if interaction_type is not None:

            if interaction_type not in self.VALID_TYPES:
                raise ValueError(
                    "Invalid interaction type"
                )

            conditions.append(
                Interaction.interaction_type
                == interaction_type
            )

        if searches_only:
            conditions.append(
                Interaction.interaction_type.in_(
                    ["search", "voice_search"]
                )
            )

        count_statement = (
            select(func.count())
            .select_from(Interaction)
            .where(*conditions)
        )

        total = self.db.scalar(
            count_statement
        ) or 0

        statement = (
            select(Interaction)
            .where(*conditions)
            .order_by(
                Interaction.created_at.desc(),
                Interaction.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        return (
            list(self.db.scalars(statement).all()),
            total,
        )