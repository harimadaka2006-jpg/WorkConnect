"""Keeps search results and choices for improving the AI, with permission only.

Nothing is saved for people who have not said yes. Turning the permission off
deletes what was saved. Saving never makes a search fail.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, exists, func, select, update
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import Session

from app.ai.client import MODEL_VERSION

from app.models.profile import Profile
from app.models.training import (
    JobSnapshot,
    ShownJob,
    ShownList,
    TrainingConsent,
)
from app.models.user import User

from app.schemas.job import JobPublicResponse
from app.schemas.training import (
    TrainingConsentRequest,
    TrainingConsentResponse,
)


logger = logging.getLogger("marketplace.training")

# Change this together with NOTICE_VERSION in the website's PrivacyPage.tsx
# whenever the notice text changes in meaning. People are then asked again.
NOTICE_VERSION = "2026-12"

# The notice promises "up to 2 years".
KEEP_DAYS = 730

# Reloading a page shows the same list again; that is not a new search.
SAME_LIST_MINUTES = 30

SNAPSHOT_FIELDS = (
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
    "city",
    "state",
    "country",
    "language",
)

# Exact coordinates are never kept, only that "near me" was used and its radius.
UNSAVED_FILTERS = frozenset({"query", "top_k", "latitude", "longitude"})

EMAIL_OR_UPI = re.compile(r"[^\s@]+@[^\s@]+")
INDIAN_MOBILE = re.compile(
    r"(?<!\d)(?:\+?91[ -]?|0)?[6-9౬-౯६-९]\d{4}[ -]?\d{5}(?!\d)"
)


def utc_now() -> datetime:

    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def hide_contacts(value):
    """Replace phone numbers, email addresses and UPI IDs in text."""

    if not isinstance(value, str):
        return value

    return INDIAN_MOBILE.sub("[phone]", EMAIL_OR_UPI.sub("[email]", value))


def snapshot(job: JobPublicResponse) -> tuple[str, dict]:

    values = job.model_dump(mode="json", include=set(SNAPSHOT_FIELDS))

    content = {
        name: hide_contacts(values[name])
        for name in SNAPSHOT_FIELDS
    }

    payload = json.dumps(content, ensure_ascii=False, sort_keys=True)

    return hashlib.sha256(payload.encode("utf-8")).hexdigest(), content


def saved_scores(scores: dict | None) -> dict | None:

    if scores is None:
        return None

    kept = {k: v for k, v in scores.items() if v is not None}

    # Exact distances to several jobs would reveal where the person was.
    if "distance_km" in kept:
        kept["distance_km"] = round(kept["distance_km"])

    return kept


def mark_choice(
    db: Session,
    *,
    user_id: int,
    shown_list_id: int | None,
    job_id: int | None,
    choice: str,
    seconds: int | None = None,
) -> None:
    """Note what the person did with a job from a list they were shown.

    Runs in the caller's transaction. A list that is not theirs, or that has
    been deleted, matches nothing.
    """

    if shown_list_id is None or job_id is None:
        return

    now = utc_now()

    if choice == "view":
        values = {
            "opened_at": func.coalesce(ShownJob.opened_at, now),
            "view_seconds": func.greatest(
                func.coalesce(ShownJob.view_seconds, 0),
                seconds or 0,
            ),
        }
    else:
        column = {
            "click": "opened_at",
            "save": "saved_at",
            "dismiss": "dismissed_at",
            "apply": "applied_at",
        }[choice]
        values = {column: func.coalesce(getattr(ShownJob, column), now)}

    db.execute(
        update(ShownJob)
        .where(
            ShownJob.list_id == shown_list_id,
            ShownJob.job_id == job_id,
            exists().where(
                ShownList.id == ShownJob.list_id,
                ShownList.user_id == user_id,
            ),
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )


class TrainingDataService:

    def __init__(self, db: Session):

        self.db = db

    # ========================================
    # Permission
    # ========================================

    def _latest(self, user_id: int) -> TrainingConsent | None:

        return self.db.scalar(
            select(TrainingConsent)
            .where(TrainingConsent.user_id == user_id)
            .order_by(TrainingConsent.id.desc())
            .limit(1)
        )

    @staticmethod
    def _allows(row: TrainingConsent | None) -> bool:

        return (
            row is not None
            and row.allowed
            and row.notice_version == NOTICE_VERSION
        )

    def _response(
        self,
        row: TrainingConsent | None,
    ) -> TrainingConsentResponse:

        allowed = self._allows(row)

        return TrainingConsentResponse(
            allowed=allowed,
            # A "no" is never asked again. A "yes" counts only for the
            # notice it was given for.
            answered=allowed or (row is not None and not row.allowed),
            notice_version=NOTICE_VERSION,
            decided_at=row.created_at if row is not None else None,
        )

    def _lock_user(self, user_id: int) -> bool:
        """Saving and turning off wait for each other, so nothing is left behind."""

        return self.db.scalar(
            select(User.is_active)
            .where(User.id == user_id)
            .with_for_update()
        ) is True

    def get_consent(self, user_id: int) -> TrainingConsentResponse:

        return self._response(self._latest(user_id))

    def set_consent(
        self,
        user_id: int,
        request: TrainingConsentRequest,
    ) -> TrainingConsentResponse | None:
        """Returns None when the person was shown an outdated notice."""

        # Saying no always works, whichever notice was on screen.
        if request.allowed and request.notice_version != NOTICE_VERSION:
            return None

        try:
            # A new transaction, so the reads below see the latest answer.
            self.db.rollback()
            self._lock_user(user_id)

            row = self._latest(user_id)

            if row is None or (row.allowed, row.notice_version) != (
                request.allowed,
                request.notice_version,
            ):
                row = TrainingConsent(
                    user_id=user_id,
                    allowed=request.allowed,
                    notice_version=request.notice_version,
                    language=request.language,
                    created_at=utc_now(),
                )
                self.db.add(row)
                self.db.flush()

            if not request.allowed:
                self.db.execute(
                    delete(ShownList)
                    .where(ShownList.user_id == user_id)
                    .execution_options(synchronize_session=False)
                )

            response = self._response(row)
            self.db.commit()

            return response

        except Exception:
            self.db.rollback()
            raise

    # ========================================
    # Save a shown list
    # ========================================

    def record_list(
        self,
        user_id: int,
        *,
        kind: str,
        filters: dict,
        results: list[tuple[int, JobPublicResponse, dict | None]],
        candidates: int,
        query: str | None = None,
        normalized_query: str | None = None,
        language: str | None = None,
    ) -> int | None:
        """Save (position, job, scores) rows. Call after the main commit."""

        try:
            self.db.rollback()

            if not self._lock_user(user_id) or not self._allows(
                self._latest(user_id)
            ):
                self.db.rollback()
                return None

            list_id = self._save(
                user_id,
                kind=kind,
                filters={
                    k: v for k, v in filters.items()
                    if v is not None and k not in UNSAVED_FILTERS
                },
                results=results,
                candidates=candidates,
                query=hide_contacts(query),
                normalized_query=hide_contacts(normalized_query),
                language=language,
            )
            self.db.commit()

            return list_id

        except Exception as error:
            self.db.rollback()
            # The error text could contain what the person searched for.
            logger.error(
                "Shown list was not saved (%s)",
                type(error).__name__,
            )
            return None

    def _save(
        self,
        user_id,
        *,
        kind,
        filters,
        results,
        candidates,
        query,
        normalized_query,
        language,
    ) -> int:

        now = utc_now()

        last = self.db.scalar(
            select(ShownList)
            .where(
                ShownList.user_id == user_id,
                ShownList.kind == kind,
                ShownList.created_at
                >= now - timedelta(minutes=SAME_LIST_MINUTES),
            )
            .order_by(ShownList.id.desc())
            .limit(1)
        )

        if last is not None and (last.query_text, last.filters) == (
            query,
            filters,
        ):
            shown = self.db.execute(
                select(ShownJob.position, ShownJob.job_id)
                .where(ShownJob.list_id == last.id)
                .order_by(ShownJob.position)
            ).all()

            if [tuple(row) for row in shown] == [
                (position, job.id) for position, job, _ in results
            ]:
                return last.id

        if language is None:
            language = self.db.scalar(
                select(Profile.preferred_language)
                .where(Profile.user_id == user_id)
            )

        shown_list = ShownList(
            user_id=user_id,
            kind=kind,
            query_text=query,
            normalized_query=normalized_query,
            language=language,
            filters=filters,
            model_version=None if kind == "browse" else MODEL_VERSION,
            candidates=candidates,
            created_at=now,
        )
        self.db.add(shown_list)
        self.db.flush()

        if results:
            rows, snapshots = [], {}

            for position, job, scores in results:
                content_hash, content = snapshot(job)
                snapshots[content_hash] = content
                rows.append(
                    ShownJob(
                        list_id=shown_list.id,
                        position=position,
                        job_id=job.id,
                        content_hash=content_hash,
                        scores=saved_scores(scores),
                    )
                )

            # Sorted, so two searches never wait for each other in a circle.
            self.db.execute(
                insert(JobSnapshot).prefix_with("IGNORE"),
                [
                    {"content_hash": key, "content": snapshots[key]}
                    for key in sorted(snapshots)
                ],
            )
            self.db.add_all(rows)
            self.db.flush()

        return shown_list.id


def purge_expired(session_factory, *, now=None, batch: int = 500) -> int:
    """Delete lists past the promised time, then job texts nothing uses."""

    cutoff = (now or utc_now()) - timedelta(days=KEEP_DAYS)
    unused = ~exists().where(
        ShownJob.content_hash == JobSnapshot.content_hash
    )
    deleted = 0

    for key, condition, counts in (
        (ShownList.id, ShownList.created_at < cutoff, True),
        (JobSnapshot.content_hash, unused, False),
    ):
        while True:
            with session_factory() as db:
                ids = list(
                    db.scalars(select(key).where(condition).limit(batch))
                )
                if ids:
                    db.execute(
                        delete(key.class_)
                        .where(key.in_(ids), condition)
                        .execution_options(synchronize_session=False)
                    )
                    db.commit()

            if counts:
                deleted += len(ids)

            if len(ids) < batch:
                break

    return deleted
