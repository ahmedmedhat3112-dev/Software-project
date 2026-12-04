
class User:

    def __init__(
        self,
        user_id=None,
        full_name=None,
        email=None,
        password=None,
        password_hash=None,
        is_email_verified=False,
        created_at=None
    ):
        self.user_id = user_id
        self.full_name = full_name
        self.email = email
        self.password = password
        self.password_hash = password_hash
        self.is_email_verified = is_email_verified
        self.created_at = created_at
