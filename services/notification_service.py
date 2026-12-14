"""In-app notifications (FR-08)."""

from core.database_singleton import DatabaseSingleton


def add(cursor, user_id, kind, message, link=None):
    """Insert a notification using the caller's cursor / transaction."""
    cursor.execute(
        """
        INSERT INTO Notifications (UserID, Kind, Message, Link)
        VALUES (?, ?, ?, ?)
        """,
        (user_id, kind, message[:400], link)
    )


def list_for_user(user_id, limit=20):
    conn = None
    try:
        conn = DatabaseSingleton().get_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT COUNT(*) FROM Notifications WHERE UserID = ? AND IsRead = 0",
            (user_id,)
        )
        unread = cursor.fetchone()[0]

        cursor.execute(
            f"""
            SELECT TOP {int(limit)}
                NotificationID, Kind, Message, Link, IsRead, CreatedAt
            FROM Notifications
            WHERE UserID = ?
            ORDER BY NotificationID DESC
            """,
            (user_id,)
        )

        items = [
            {
                "id": row[0],
                "kind": row[1],
                "message": row[2],
                "link": row[3],
                "is_read": bool(row[4]),
                "created_at": row[5].strftime("%Y-%m-%d %H:%M") if row[5] else ""
            }
            for row in cursor.fetchall()
        ]

        return {"unread": unread, "items": items}

    finally:
        if conn:
            conn.close()


def mark_all_read(user_id):
    conn = None
    try:
        conn = DatabaseSingleton().get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE Notifications SET IsRead = 1 WHERE UserID = ? AND IsRead = 0",
            (user_id,)
        )
        conn.commit()
    finally:
        if conn:
            conn.close()
