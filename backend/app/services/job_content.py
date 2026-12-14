from __future__ import annotations

import hashlib
import json

from datetime import datetime, timezone
from decimal import Decimal

from app.models.job import Job


CONTENT_FIELDS = (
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
    "location",
    "city",
    "state",
    "country",
    "latitude",
    "longitude",
    "language",
    "expires_at",
)


def normalize_content_value(value):

    if isinstance(value, Decimal):

        return format(value.normalize(), "f")

    if isinstance(value, datetime):

        if value.tzinfo is None:

            value = value.replace(
                tzinfo=timezone.utc
            )

        return value.astimezone(
            timezone.utc
        ).isoformat()

    return value


def get_job_content(job: Job) -> dict:

    return {
        name: normalize_content_value(
            getattr(job, name)
        )
        for name in CONTENT_FIELDS
    }


def calculate_job_content_hash(job: Job) -> str:

    payload = json.dumps(
        get_job_content(job),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()