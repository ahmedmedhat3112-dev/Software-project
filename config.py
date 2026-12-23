
import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    DB_SERVER = os.getenv("DB_SERVER")
    DB_NAME = os.getenv("DB_NAME", "TaskHarbor_Merged")
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")
    DB_DRIVER = os.getenv(
        "DB_DRIVER",
        "ODBC Driver 18 for SQL Server"
    )
    DB_TRUSTED_CONNECTION = os.getenv(
        "DB_TRUSTED_CONNECTION", "yes"
    )
    DB_TRUST_SERVER_CERTIFICATE = os.getenv(
        "DB_TRUST_SERVER_CERTIFICATE", "yes"
    )
