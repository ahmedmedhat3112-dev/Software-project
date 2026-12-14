from repositories.user_repository import UserRepository
from repositories.workspace_repository import WorkspaceRepository
from repositories.board_repository import BoardRepository


class RepositoryFactory:

    @staticmethod
    def get_repository(entity_type):

        if entity_type == "user":
            return UserRepository()

        elif entity_type == "workspace":
            return WorkspaceRepository()
        elif entity_type == "board":
           return BoardRepository()


        raise ValueError("Unknown repository type")

