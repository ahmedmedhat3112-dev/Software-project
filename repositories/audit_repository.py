from models.Phase5Models import ActivityEntry
from repositories.base_repository import BaseRepository

GENESIS_HASH = "0" * 64


class AuditRepository(BaseRepository):
    """Append-only access to ActivityLogs (no update / delete methods exist)."""

    def append(self, board_id, actor_id, event_type, entity_type, entity_id,
               old_value, new_value, created_at, hash_fn):
        """Insert one entry chained to the previous entry of the same board.

        hash_fn(prev_hash) -> entry_hash is supplied by the audit service so
        the hashing rule lives in one place.
        """
        with self.cursor(commit=True) as cur:
            cur.execute(
                "SELECT TOP 1 EntryHash FROM ActivityLogs WITH (UPDLOCK, HOLDLOCK) "
                "WHERE BoardID = ? ORDER BY LogID DESC",
                (board_id,),
            )
            row = cur.fetchone()
            prev_hash = row[0] if row else GENESIS_HASH
            entry_hash = hash_fn(prev_hash)
            cur.execute(
                "INSERT INTO ActivityLogs (BoardID, ActorID, EventType, EntityType, "
                "EntityID, OldValue, NewValue, CreatedAt, PrevHash, EntryHash) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (board_id, actor_id, event_type, entity_type, entity_id,
                 old_value, new_value, created_at, prev_hash, entry_hash),
            )
        return entry_hash

    @staticmethod
    def _entry(r):
        return ActivityEntry(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7],
                             r[8], r[9], r[10], r[11])

    _SELECT = (
        "SELECT L.LogID, L.BoardID, L.ActorID, U.FullName, L.EventType, L.EntityType, "
        "L.EntityID, L.OldValue, L.NewValue, L.CreatedAt, L.PrevHash, L.EntryHash "
        "FROM ActivityLogs L LEFT JOIN Users U ON U.UserID = L.ActorID "
    )

    def list_recent(self, board_id, limit=100, offset=0, event_type=None):
        sql = self._SELECT + "WHERE L.BoardID = ? "
        params = [board_id]
        if event_type:
            sql += "AND L.EventType = ? "
            params.append(event_type)
        sql += "ORDER BY L.LogID DESC OFFSET ? ROWS FETCH NEXT ? ROWS ONLY"
        params += [offset, limit]
        with self.cursor() as cur:
            cur.execute(sql, tuple(params))
            return [self._entry(r) for r in cur.fetchall()]

    def list_all_ascending(self, board_id):
        with self.cursor() as cur:
            cur.execute(self._SELECT + "WHERE L.BoardID = ? ORDER BY L.LogID",
                        (board_id,))
            return [self._entry(r) for r in cur.fetchall()]
