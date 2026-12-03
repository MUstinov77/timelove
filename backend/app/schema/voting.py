from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    Field,
    FutureDatetime,
    StringConstraints,
    computed_field,
    field_validator,
)
from pydantic.json_schema import SkipJsonSchema

NonBlancText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
TimezoneFutureDatetime = Annotated[FutureDatetime, AwareDatetime]
VotingStatus = Literal["active", "closed"]


class VotingOption(BaseModel):
    text: NonBlancText


class VotingOptionResponseSchema(VotingOption):
    id: UUID


VotingOptions = Annotated[list[VotingOption], Field(min_length=2)]


class VotingCreateSchema(BaseModel):
    title: NonBlancText
    description: str | None = None
    ends_at: TimezoneFutureDatetime | None = None
    options: VotingOptions


class VotingUpdateSchema(BaseModel):
    title: NonBlancText | SkipJsonSchema[None] = None
    description: str | None = None
    ends_at: TimezoneFutureDatetime | None = None
    options: VotingOptions | SkipJsonSchema[None] = None

    @field_validator("title", "options")
    @classmethod
    def reject_explicit_null(cls, value: str | list[VotingOption] | None):
        if value is None:
            raise ValueError("Field cannot be null")
        return value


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


class VoteUpdateSchema(BaseModel):
    option_id: UUID


class VoteResponseSchema(BaseModel):
    voting_id: UUID
    voter_id: UUID
    option_id: UUID
    created_at: datetime


class VotingWithOptionsResponseSchema(VotingResponseSchema):

    options: list[VotingOptionResponseSchema]


class VotingDetailsResponseSchema(VotingWithOptionsResponseSchema):
    my_option_id: UUID | None = None


class VotingOptionResultSchema(VotingOptionResponseSchema):
    position: int
    votes_count: int


class VotingResultsResponseSchema(BaseModel):
    voting_id: UUID
    total_votes: int
    options: list[VotingOptionResultSchema]
