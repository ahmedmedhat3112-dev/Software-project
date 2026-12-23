from contextlib import contextmanager

from core.database_singleton import DatabaseSingleton


class BaseRepository:
    """Shared connection handling: commit on success, rollback on error."""

    def __init__(self):
        self.database = DatabaseSingleton()

    @contextmanager
    def cursor(self, commit=False):
        conn = self.database.get_connection()
        try:
            cursor = conn.cursor()
            yield cursor
            if commit:
                conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            conn.close()
