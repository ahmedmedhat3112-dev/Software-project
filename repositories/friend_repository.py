"""FR-21..FR-25: friend requests and the community list."""
from repositories.base_repository import BaseRepository


def _escape(text):
    """Treat the user's text literally inside LIKE."""
    for char in ("!", "%", "_", "["):
        text = text.replace(char, "!" + char)
    return text


def _like(text):
    return f"%{_escape(text)}%"


def handle_of(email):
    """The same @handle that comment mentions use: the e-mail's local part."""
    return email.split("@")[0].lower()


class FriendRepository(BaseRepository):

    def search_users(self, user_id, term, limit=20):
        """Match "@handle" exactly, or part of the name, or the exact e-mail.

        The full e-mail is never returned, and a handle only to someone who typed it.
        """
        by_handle = term.startswith("@")
        with self.cursor() as cur:
            if by_handle:
                cur.execute(
                    """
                    SELECT U.UserID, U.FullName, F.Status, F.RequesterID, U.Email
                    FROM Users U
                    LEFT JOIN Friendships F
                        ON (F.RequesterID = U.UserID AND F.AddresseeID = ?)
                        OR (F.AddresseeID = U.UserID AND F.RequesterID = ?)
                    WHERE U.UserID <> ? AND U.Email LIKE ? ESCAPE '!'
                    ORDER BY U.FullName
                    """,
                    (user_id, user_id, user_id, _escape(term[1:]) + "@%"),
                )
            else:
                cur.execute(
                    """
                    SELECT U.UserID, U.FullName, F.Status, F.RequesterID, U.Email
                    FROM Users U
                    LEFT JOIN Friendships F
                        ON (F.RequesterID = U.UserID AND F.AddresseeID = ?)
                        OR (F.AddresseeID = U.UserID AND F.RequesterID = ?)
                    WHERE U.UserID <> ? AND (U.FullName LIKE ? ESCAPE '!' OR U.Email = ?)
                    ORDER BY U.FullName
                    """,
                    (user_id, user_id, user_id, _like(term), term),
                )
            results = []
            for other_id, name, status, requester, email in cur.fetchmany(limit):
                if status == "Accepted":
                    relation = "friend"
                elif status == "Pending":
                    relation = "sent" if requester == user_id else "received"
                else:
                    relation = "none"
                person = {"user_id": other_id, "full_name": name, "relation": relation}
                if by_handle:
                    person["handle"] = handle_of(email)
                results.append(person)
            return results

    def send_request(self, requester_id, addressee_id):
        """False when the user is missing or the two already have a row."""
        if requester_id == addressee_id:
            return False
        with self.cursor(commit=True) as cur:
            cur.execute("SELECT COUNT(*) FROM Users WHERE UserID = ?", (addressee_id,))
            if not cur.fetchone()[0]:
                return False
            cur.execute(
                "SELECT COUNT(*) FROM Friendships WHERE (RequesterID = ? AND AddresseeID = ?) "
                "OR (RequesterID = ? AND AddresseeID = ?)",
                (requester_id, addressee_id, addressee_id, requester_id),
            )
            if cur.fetchone()[0]:
                return False
            cur.execute("INSERT INTO Friendships (RequesterID, AddresseeID) VALUES (?, ?)",
                        (requester_id, addressee_id))
            return True

    def accept(self, user_id, requester_id):
        with self.cursor(commit=True) as cur:
            cur.execute(
                "UPDATE Friendships SET Status = 'Accepted', RespondedAt = SYSUTCDATETIME() "
                "WHERE RequesterID = ? AND AddresseeID = ? AND Status = 'Pending'",
                (requester_id, user_id),
            )
            return cur.rowcount > 0

    def decline(self, user_id, requester_id):
        return self._delete_pending(requester_id, user_id)

    def cancel(self, user_id, addressee_id):
        return self._delete_pending(user_id, addressee_id)

    def _delete_pending(self, requester_id, addressee_id):
        with self.cursor(commit=True) as cur:
            cur.execute(
                "DELETE FROM Friendships WHERE RequesterID = ? AND AddresseeID = ? "
                "AND Status = 'Pending'",
                (requester_id, addressee_id),
            )
            return cur.rowcount > 0

    def remove(self, user_id, friend_id):
        with self.cursor(commit=True) as cur:
            cur.execute(
                "DELETE FROM Friendships WHERE Status = 'Accepted' AND "
                "((RequesterID = ? AND AddresseeID = ?) OR (RequesterID = ? AND AddresseeID = ?))",
                (user_id, friend_id, friend_id, user_id),
            )
            return cur.rowcount > 0

    def friends(self, user_id, term=""):
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT U.UserID, U.FullName, U.Email
                FROM Friendships F
                INNER JOIN Users U ON U.UserID =
                    CASE WHEN F.RequesterID = ? THEN F.AddresseeID ELSE F.RequesterID END
                WHERE F.Status = 'Accepted' AND (F.RequesterID = ? OR F.AddresseeID = ?)
                  AND U.FullName LIKE ? ESCAPE '!'
                ORDER BY U.FullName
                """,
                (user_id, user_id, user_id, _like(term)),
            )
            return [{"user_id": r[0], "full_name": r[1], "handle": handle_of(r[2])}
                    for r in cur.fetchall()]

    def my_handle(self, user_id):
        with self.cursor() as cur:
            cur.execute("SELECT Email FROM Users WHERE UserID = ?", (user_id,))
            row = cur.fetchone()
            return handle_of(row[0]) if row else ""

    def friend_email(self, user_id, friend_id):
        """The friend's e-mail, or None when the two are not friends."""
        with self.cursor() as cur:
            cur.execute(
                "SELECT U.Email FROM Friendships F INNER JOIN Users U ON U.UserID = ? "
                "WHERE F.Status = 'Accepted' AND ((F.RequesterID = ? AND F.AddresseeID = ?) "
                "OR (F.RequesterID = ? AND F.AddresseeID = ?))",
                (friend_id, user_id, friend_id, friend_id, user_id),
            )
            row = cur.fetchone()
            return row[0] if row else None

    def pending(self, user_id):
        """(incoming, outgoing) pending requests."""
        with self.cursor() as cur:
            cur.execute(
                """
                SELECT U.UserID, U.FullName, F.RequesterID
                FROM Friendships F
                INNER JOIN Users U ON U.UserID =
                    CASE WHEN F.RequesterID = ? THEN F.AddresseeID ELSE F.RequesterID END
                WHERE F.Status = 'Pending' AND (F.RequesterID = ? OR F.AddresseeID = ?)
                ORDER BY U.FullName
                """,
                (user_id, user_id, user_id),
            )
            incoming, outgoing = [], []
            for other_id, name, requester in cur.fetchall():
                target = outgoing if requester == user_id else incoming
                target.append({"user_id": other_id, "full_name": name})
            return incoming, outgoing
