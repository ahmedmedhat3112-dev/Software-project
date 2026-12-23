"""Quick check that the app can reach SQL Server: python test.py"""
from core.database_singleton import DatabaseSingleton

try:
    conn = DatabaseSingleton().get_connection()
    print("Database Connected Successfully!")
    conn.close()
except Exception as e:
    print("Connection Failed:")
    print(e)
