from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    Field,
    FutureDatetime,
    StringConstraints,
    computed_field,
)

NonBlancText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

TimezoneFutureDatetime = Annotated[FutureDatetime, AwareDatetime]

class VotingCreateSchema(BaseModel):
    title: NonBlancText
    description: str | None = None
    ends_at: TimezoneFutureDatetime | None = None

    options: list[VotingOption] = Field(min_length=2)


class VotingOption(BaseModel):
    text: NonBlancText

class VotingOptionResponseSchema(VotingOption):
    id: UUID


class VotingResponseSchema(BaseModel):

    id: UUID
    title: str
    description: str | None

    created_at: datetime
    ends_at: datetime | None
    closed_at: datetime | None

    @computed_field
    @property
    def is_active(self) -> bool:
        if self.closed_at is not None:
            return False

        deadline = self.ends_at
        if deadline is None:
            return True
        if deadline.utcoffset() is None:
            deadline = deadline.replace(tzinfo=UTC)
        return deadline > datetime.now(UTC)

class VoteResponseSchema(BaseModel):
    voting_id: UUID
    voter_id: UUID
    option_id: UUID
    created_at: datetime


class VotingWithOptionsResponseSchema(VotingResponseSchema):

    options: list[VotingOptionResponseSchema]
