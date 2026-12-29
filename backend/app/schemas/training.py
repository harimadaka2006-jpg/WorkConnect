from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


# A list of jobs this person was shown. Unknown or old numbers are ignored.

ShownListId = Annotated[int, Field(ge=1, le=9223372036854775807)]


class TrainingConsentResponse(BaseModel):

    allowed: bool

    # False until the person has answered for the current notice.

    answered: bool

    notice_version: str

    decided_at: datetime | None


class TrainingConsentRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )

    allowed: bool = Field(strict=True)

    # The notice the person was actually shown.

    notice_version: str = Field(min_length=1, max_length=20)

    language: Literal["en", "te", "hi"]
