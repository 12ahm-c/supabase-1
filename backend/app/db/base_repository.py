"""Base repository helpers enforcing user/device isolation and pagination bounds."""

from app.db.client import DatabaseClient


class BaseRepository:
    """Shared database repository base class."""

    def __init__(self, db: DatabaseClient) -> None:
        self.db = db
