from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from backend.app.model import Vote, Voting, VotingOption

from .base import BaseService


class VotingService(BaseService):
    model = Voting

    async def create_voting(self, data: dict):
        try:
            voting_options_data = data.pop("options")
            voting = Voting(**data)
            self.session.add(voting)
            await self.session.flush()
            voting_options_list = []
            for pos, value in enumerate(voting_options_data):
                value["voting_id"] = voting.id
                value["position"] = pos
                voting_option = VotingOption(**value)
                voting_options_list.append(voting_option)
            self.session.add_all(voting_options_list)
            await self.session.commit()
            return voting
        except SQLAlchemyError:
            raise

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
        chosen_option_query = (
            select(VotingOption.id, self.model.ends_at)
            .join(self.model)
            .where(
                self.model.id == voting_id,
                self.model.timeline_id == timeline_id,
                VotingOption.id == voting_option_id,
                self.model.closed_at.is_(None),
            )
            .with_for_update(read=True, of=self.model)
        )
        result = await self.session.execute(chosen_option_query)
        chosen_option = result.one_or_none()
        if chosen_option is None:
            return None
        if chosen_option.ends_at is not None and chosen_option.ends_at <= datetime.now(UTC):
            return None

        insert_vote = (
            insert(Vote)
            .values(
                option_id=chosen_option.id,
                voting_id=voting_id,
                voter_id=user_id,
            )
            .on_conflict_do_nothing(index_elements=[Vote.voting_id, Vote.voter_id])
            .returning(Vote)
        )
        user_vote = await self.session.scalar(insert_vote)
        if user_vote is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You already voted",
            )

        await self.session.commit()
        return user_vote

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

