import re

from pymongo.database import Database


class PromisesRepository:
    """Encapsulates MongoDB operations for the promises collection."""

    def __init__(self, db: Database) -> None:
        """Store the shared database handle.

        Args:
            db: Shared MongoDB database handle.
        """
        self._db = db

    def list_promises(
        self,
        politician: str | None = None,
        from_year: int | None = None,
        to_year: int | None = None,
    ) -> list[dict]:
        """Return saved promises, optionally filtered by politician and/or year range.

        Args:
            politician: Case-insensitive exact match on the politician field, if given.
            from_year: Lower bound (inclusive) of the year range to filter on, if given.
            to_year: Upper bound (inclusive) of the year range to filter on, if given.
        """
        query: dict = {}
        if politician:
            query["politician"] = {"$regex": f"^{re.escape(politician)}$", "$options": "i"}
        date_filter = {}
        if from_year is not None:
            date_filter["$gte"] = f"{from_year:04d}-01-01"
        if to_year is not None:
            date_filter["$lte"] = f"{to_year:04d}-12-31"
        if date_filter:
            query["date"] = date_filter
        return list(self._db["promises"].find(query, {"_id": 0}))

    def clear_promises(self) -> int:
        """Delete all saved promises and return the number of documents removed."""
        result = self._db["promises"].delete_many({})
        return result.deleted_count
