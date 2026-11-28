from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, FutureDatetime, StringConstraints

NonBlancText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

TimezoneFutureDatetime = Annotated[FutureDatetime, AwareDatetime]

class VotingCreateSchema(BaseModel):
    title: NonBlancText
    description: str | None = None
    ends_at: TimezoneFutureDatetime | None = None

    options: list[VotingOption] = Field(min_length=2)


class VotingOption(BaseModel):
    text: NonBlancText


class VotingResponseSchema(BaseModel):

    id: UUID
    title: str
    description: str | None

    created_at: datetime
    ends_at: datetime | None
    closed_at: datetime | None