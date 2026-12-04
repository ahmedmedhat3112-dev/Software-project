
from repositories.user_repository import UserRepository
from repositories.workspace_repository import WorkspaceRepository


class RepositoryFactory:

    @staticmethod
    def get_repository(entity_type):

        if entity_type == "user":
            return UserRepository()

        elif entity_type == "workspace":
            return WorkspaceRepository()

        raise ValueError("Unknown repository type")
