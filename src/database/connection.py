from pymongo import MongoClient
from pymongo.database import Database


class MongoConnection:
    """Owns the shared MongoDB client and database handle."""

    def __init__(self, mongo_url: str) -> None:
        """Initialize the client and database handle.

        Args:
            mongo_url: MongoDB connection string.
        """
        self._client = MongoClient(mongo_url)
        self.db: Database = self._client["worker"]

    def ping(self) -> None:
        """Ping MongoDB to verify connectivity."""
        self._client.admin.command("ping")
