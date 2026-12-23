
import pyodbc
from config import Config


class DatabaseSingleton:

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def get_connection(self):

        connection_string = (
            f"DRIVER={{{Config.DB_DRIVER}}};"
            f"SERVER={Config.DB_SERVER};"
            f"DATABASE={Config.DB_NAME};"
        )

        if Config.DB_USER:
            # SQL Server login (used by Docker / Linux, no Windows auth there)
            connection_string += (
                f"UID={Config.DB_USER};PWD={Config.DB_PASSWORD};"
            )
        else:
            connection_string += "Trusted_Connection=yes;"

        connection_string += "TrustServerCertificate=yes;"

        return pyodbc.connect(connection_string)
