from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import SQLAlchemyError

from backend.app.core.enum.permission import MemberPermission
from backend.app.core.exceptions import PermissionException
from backend.app.model import TimelineMembers, Voting, VotingOption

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
