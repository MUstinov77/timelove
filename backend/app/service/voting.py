from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from backend.app.model import Vote, Voting, VotingOption
from backend.app.schema.voting import VotingStatus, VotingUpdateSchema

from .base import BaseService


class VotingService(BaseService):
    model = Voting

    async def create_voting(self, data: dict) -> Voting:
        options = data.pop("options")
        voting = Voting(**data)
        self.session.add(voting)
        await self.session.flush()
        self._add_voting_options(voting.id, (option["text"] for option in options))
        await self.session.commit()
        return voting

    async def list_votings(
        self, timeline_id: int, voting_status: VotingStatus | None = None
    ) -> Sequence[Voting]:
        query = select(Voting).where(Voting.timeline_id == timeline_id)
        if voting_status is not None:
            active = and_(
                Voting.closed_at.is_(None),
                or_(Voting.ends_at.is_(None), Voting.ends_at > datetime.now(UTC)),
            )
            query = query.where(active if voting_status == "active" else ~active)
        query = query.order_by(Voting.created_at.desc(), Voting.id.desc())
        return (await self.session.scalars(query)).all()

    async def close_voting(
        self,
        timeline_id: int,
        voting_id: UUID
    ) -> Voting | None:
        query = (
            update(self.model)
            .where(
                self.model.id == voting_id,
                self.model.timeline_id == timeline_id,
            )
            .values(closed_at=func.current_timestamp())
            .returning(self.model)
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def make_vote(
        self,
        timeline_id: int,
        voting_id: UUID,
        voting_option_id: UUID,
        user_id: UUID,
    ) -> Vote | None:
        if not await self._can_vote_on(timeline_id, voting_id, voting_option_id):
            return None

        insert_vote = (
            insert(Vote)
            .values(
                option_id=voting_option_id,
                voting_id=voting_id,
                voter_id=user_id,
            )
            .on_conflict_do_update(
                index_elements=[Vote.voting_id, Vote.voter_id],
                set_={
                    "option_id": voting_option_id,
                    "created_at": func.current_timestamp(),
                    "withdrawn_at": None,
                },
                where=Vote.withdrawn_at.is_not(None),
            )
            .returning(Vote)
        )
        user_vote = await self.session.scalar(insert_vote.execution_options(populate_existing=True))
        if user_vote is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You already voted",
            )

        await self.session.commit()
        return user_vote

    async def change_vote(
        self, timeline_id: int, voting_id: UUID, option_id: UUID, user_id: UUID
    ) -> Vote | None:
        if not await self._can_vote_on(timeline_id, voting_id, option_id):
            return None

        query = (
            update(Vote)
            .where(*self._user_vote_conditions(voting_id, user_id))
            .values(option_id=option_id)
            .returning(Vote)
        )
        user_vote = await self.session.scalar(query)
        if user_vote is not None:
            await self.session.commit()
        return user_vote

    async def withdraw_vote(self, timeline_id: int, voting_id: UUID, user_id: UUID) -> bool:
        if not await self._can_vote_on(timeline_id, voting_id):
            return False

        query = (
            update(Vote)
            .where(*self._user_vote_conditions(voting_id, user_id))
            .values(withdrawn_at=func.current_timestamp())
            .returning(Vote.option_id)
        )
        if await self.session.scalar(query) is None:
            return False
        await self.session.commit()
        return True

    async def retrieve_voting(self, timeline_id: int, voting_id: UUID) -> Voting | None:
        query = (
            select(self.model)
            .where(
                self.model.id == voting_id,
                self.model.timeline_id == timeline_id,
            )
            .options(selectinload(self.model.options))
        )
        return await self.session.scalar(query)

    async def retrieve_user_option(self, voting_id: UUID, user_id: UUID) -> UUID | None:
        query = select(Vote.option_id).where(*self._user_vote_conditions(voting_id, user_id))
        return await self.session.scalar(query)

    async def retrieve_results(self, timeline_id: int, voting_id: UUID) -> list[RowMapping] | None:
        query = (
            select(
                VotingOption.id,
                VotingOption.text,
                VotingOption.position,
                func.count(Vote.voter_id).label("votes_count"),
            )
            .select_from(Voting)
            .outerjoin(VotingOption, VotingOption.voting_id == Voting.id)
            .outerjoin(
                Vote,
                and_(
                    Vote.voting_id == VotingOption.voting_id,
                    Vote.option_id == VotingOption.id,
                    Vote.withdrawn_at.is_(None),
                ),
            )
            .where(Voting.id == voting_id, Voting.timeline_id == timeline_id)
            .group_by(VotingOption.id, VotingOption.text, VotingOption.position)
            .order_by(VotingOption.position)
        )
        rows = (await self.session.execute(query)).mappings().all()
        if not rows:
            return None
        return [row for row in rows if row["id"] is not None]

    async def update_voting(
        self, timeline_id: int, voting_id: UUID, changes: VotingUpdateSchema
    ) -> Voting | None:
        voting = await self._lock_voting(timeline_id, voting_id, shared=False)
        if voting is None:
            return None

        now = datetime.now(UTC)
        if not self._is_open(voting, now):
            raise HTTPException(status.HTTP_409_CONFLICT, "Voting is closed")
        if changes.ends_at is not None and changes.ends_at <= now:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Voting deadline must be in the future"
            )

        if changes.options is not None:
            has_votes = select(Vote.voting_id).where(Vote.voting_id == voting_id).exists()
            if await self.session.scalar(select(has_votes)):
                raise HTTPException(
                    status.HTTP_409_CONFLICT, "Options cannot be changed after the first vote"
                )
            await self.session.execute(delete(VotingOption).where(VotingOption.voting_id == voting_id))
            self._add_voting_options(voting_id, (option.text for option in changes.options))

        for field, value in changes.model_dump(exclude_unset=True, exclude={"options"}).items():
            setattr(voting, field, value)

        await self.session.flush()
        await self.session.refresh(voting, attribute_names=["options"])
        await self.session.commit()
        return voting

    async def delete_voting(self, timeline_id: int, voting_id: UUID):
        try:
            query = (
                delete(self.model)
                .where(
                    self.model.id == voting_id,
                    self.model.timeline_id == timeline_id
                )
                .returning(self.model.id)
            )
            result = await self.session.scalar(query)
            await self.session.commit()
        except SQLAlchemyError:
            await self.session.rollback()
            return None
        return result

    def _add_voting_options(self, voting_id: UUID, texts: Iterable[str]) -> None:
        self.session.add_all(
            VotingOption(voting_id=voting_id, text=text, position=position)
            for position, text in enumerate(texts)
        )

    async def _lock_voting(
        self, timeline_id: int, voting_id: UUID, *, shared: bool
    ) -> Voting | None:
        query = (
            select(Voting)
            .where(Voting.id == voting_id, Voting.timeline_id == timeline_id)
            .with_for_update(read=shared, of=Voting)
            .execution_options(populate_existing=True)
        )
        return await self.session.scalar(query)

    async def _can_vote_on(
        self, timeline_id: int, voting_id: UUID, option_id: UUID | None = None
    ) -> bool:
        voting = await self._lock_voting(timeline_id, voting_id, shared=True)
        if voting is None or not self._is_open(voting, datetime.now(UTC)):
            return False
        if option_id is None:
            return True

        # An edit that held the voting lock may have replaced the options.
        query = select(VotingOption.id).where(
            VotingOption.id == option_id, VotingOption.voting_id == voting_id,
        )
        return await self.session.scalar(query) is not None

    @staticmethod
    def _is_open(voting: Voting, now: datetime) -> bool:
        return voting.closed_at is None and (voting.ends_at is None or voting.ends_at > now)

    @staticmethod
    def _user_vote_conditions(voting_id: UUID, user_id: UUID) -> tuple:
        return Vote.voting_id == voting_id, Vote.voter_id == user_id, Vote.withdrawn_at.is_(None)

