from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.job import JobPublicResponse
from app.schemas.training import ShownListId


InteractionType = Literal[
    "view", "click", "save", "unsave",
    "apply", "withdraw", "search",
    "voice_search", "dismiss",
]

ClientInteractionType = Literal[
    "view", "click", "search",
    "voice_search", "dismiss",
]

InteractionSource = Literal[
    "feed",
    "search",
    "voice_search",
    "recommendation",
    "saved_jobs",
    "job_details",
]

NotificationType = Literal[
    "application_received",
    "application_shortlisted",
    "application_accepted",
    "application_rejected",
    "application_withdrawn",
    "job_recommended",
    "job_status",
    "system",
]

PositiveId = Annotated[
    int,
    Field(strict=True, ge=1, le=9223372036854775807),
]


class EngagementRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )


class InteractionCreateRequest(EngagementRequest):

    interaction_type: ClientInteractionType

    job_id: PositiveId | None = None

    search_query: str | None = Field(
        default=None,
        max_length=500,
    )

    source: InteractionSource | None = None

    # The shown list this job was chosen from, if it was saved.
    shown_list_id: ShownListId | None = None

    duration_seconds: int | None = Field(
        default=None,
        strict=True,
        ge=0,
        le=86400,
    )

    @field_validator("search_query", mode="before")
    @classmethod
    def normalize_query(cls, value):
        if isinstance(value, str):
            return " ".join(value.split()) or None
        return value

    @model_validator(mode="after")
    def validate_event(self):

        if self.interaction_type in {
            "search", "voice_search"
        }:
            if not self.search_query:
                raise ValueError(
                    "Search query is required"
                )

            if self.job_id is not None:
                raise ValueError(
                    "Search events cannot contain a job ID"
                )

            if self.shown_list_id is not None:
                raise ValueError(
                    "Search events cannot contain a shown list"
                )

        else:
            if self.job_id is None:
                raise ValueError(
                    "Job ID is required"
                )

            if self.search_query is not None:
                raise ValueError(
                    "Search query is not allowed "
                    "for this event"
                )

        if (
            self.duration_seconds is not None
            and self.interaction_type != "view"
        ):
            raise ValueError(
                "Duration is only allowed for view events"
            )

        return self


class SavedJobResponse(BaseModel):

    job_id: int

    saved_at: datetime

    available: bool

    job: JobPublicResponse | None


class SavedJobListResponse(BaseModel):

    items: list[SavedJobResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(ge=1, le=100)


class SavedJobStateResponse(BaseModel):

    job_id: int

    saved: bool

    changed: bool


class InteractionResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: int

    job_id: int | None

    interaction_type: InteractionType

    search_query: str | None

    source: str | None

    duration_seconds: int | None

    created_at: datetime


class InteractionListResponse(BaseModel):

    items: list[InteractionResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(ge=1, le=100)


class NotificationResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
    )

    id: int

    notification_type: NotificationType

    title: str

    message: str

    payload: dict | None

    is_read: bool

    read_at: datetime | None

    created_at: datetime


class NotificationListResponse(BaseModel):

    items: list[NotificationResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    page_size: int = Field(ge=1, le=100)


class NotificationReadRequest(EngagementRequest):

    is_read: bool = Field(strict=True)


class UnreadCountResponse(BaseModel):

    unread_count: int = Field(ge=0)


class NotificationBulkReadResponse(BaseModel):

    updated_count: int = Field(ge=0)