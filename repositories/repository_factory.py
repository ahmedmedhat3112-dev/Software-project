
from repositories.user_repository import UserRepository


class RepositoryFactory:

    @staticmethod
    def get_repository(entity_type):

        if entity_type == "user":
            return UserRepository()

        raise ValueError("Unknown repository type")
