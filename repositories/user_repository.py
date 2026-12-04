from werkzeug.security import check_password_hash
from core.database_singleton import DatabaseSingleton
from models.User import User
from werkzeug.security import generate_password_hash
import pyodbc


class UserRepository:

    def __init__(self):
        self.database = DatabaseSingleton()

    def get_by_email(self, email):

        conn = None

        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                SELECT UserID, FullName, Email,
                       PasswordHash, IsEmailVerified, CreatedAt
                FROM Users
                WHERE Email = ?
                """,
                (email,)
            )

            row = cursor.fetchone()

            if row is None:
                return None

            return User(
                user_id=row[0],
                full_name=row[1],
                email=row[2],
                password_hash=row[3],
                is_email_verified=row[4],
                created_at=row[5]
            )

        finally:
            if conn:
                conn.close()

    def create(self, user):

        conn = None

        try:
            conn = self.database.get_connection()
            cursor = conn.cursor()

            password_hash = generate_password_hash(
                user.password
            )

            cursor.execute(
                """
                INSERT INTO Users
                (FullName, Email, PasswordHash,
                 IsEmailVerified, CreatedAt)
                VALUES (?, ?, ?, 0, SYSDATETIME())
                """,
                (
                    user.full_name,
                    user.email,
                    password_hash
                )
            )

            conn.commit()

            return True, "Account created successfully!"

        except pyodbc.IntegrityError:
            if conn:
                conn.rollback()

            return False, "Email already exists."

        except Exception as e:
            if conn:
                conn.rollback()

            print("Database Error:", e)
            return False, "Database error occurred."

        finally:
            if conn:
                conn.close()
