from sqlalchemy.exc import SQLAlchemyError

from .base import BaseService
from backend.app.model import Voting, VotingOption, Vote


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